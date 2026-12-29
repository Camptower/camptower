"""Private, read-only finance downloads for a single camp and period."""

import json
from datetime import date
from typing import Any

from django import forms
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .datev_export import (
    DatevExportConfig,
    DatevExportError,
    DatevHeader,
    DatevPostingRule,
    serialize_datev_buchungsstapel,
)
from .finance_export import build_finance_export_data, finance_workbook_bytes
from .models import Camp
from .permissions import editor_required, is_admin


class FinanceExportForm(forms.Form):
    """Both downloads use the same inclusive local dates."""

    start = forms.DateField(label="Von", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    end = forms.DateField(label="Bis", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    format = forms.ChoiceField(choices=(("xlsx", "Excel"), ("datev", "DATEV")))

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        if cleaned.get("start") and cleaned.get("end") and cleaned["start"] > cleaned["end"]:
            raise forms.ValidationError("Das Startdatum muss vor oder auf dem Enddatum liegen.")
        return cleaned


def _unique_keys(items: list[tuple[str, Any]]) -> dict[str, Any]:
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("Doppelter Schlüssel in der DATEV-Konfiguration.")
    return values


def _datev_config(camp: Camp) -> DatevExportConfig:
    """Load only the selected camp's operator configuration, never browser-supplied accounts."""
    profiles = json.loads(settings.DATEV_EXPORT_CONFIG or "{}", object_pairs_hook=_unique_keys)
    if not isinstance(profiles, dict) or str(camp.pk) not in profiles:
        raise ValueError("Für dieses Lager fehlt die DATEV-Konfiguration.")
    profile = profiles[str(camp.pk)]
    try:
        if not isinstance(profile, dict) or set(profile) != {"header", "rules"}:
            raise TypeError
        header = profile["header"]
        rules = profile["rules"]
        if not isinstance(header, dict) or not isinstance(rules, list):
            raise TypeError
        if type(header.get("account_length")) is not int or any(
            not isinstance(value, str) for key, value in header.items() if key != "account_length"
        ):
            raise TypeError
        header["fiscal_year_start"] = date.fromisoformat(header["fiscal_year_start"])
        if any(not isinstance(rule, dict) or not all(isinstance(v, str) for v in rule.values()) for rule in rules):
            raise TypeError
        return DatevExportConfig(
            header=DatevHeader(**header, created_at=timezone.localtime()),
            rules=tuple(DatevPostingRule(**rule) for rule in rules),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("DATEV-Konfiguration prüfen. Kopfzeile oder Kontierungsregeln sind ungültig.") from exc


@never_cache
@editor_required
@require_http_methods(["GET", "POST"])
def camp_finance_export(request: HttpRequest, camp_id: int) -> HttpResponse:
    """Offer the current extract as Excel, and configured DATEV files to administrators."""
    camp = get_object_or_404(Camp, pk=camp_id)
    admin = is_admin(request.user)
    form = FinanceExportForm(
        request.POST if request.method == "POST" else None,
        initial={"start": f"{camp.year:04d}-01-01", "end": f"{camp.year:04d}-12-31"},
    )
    if form.is_valid():
        datev = form.cleaned_data["format"] == "datev"
        if datev and not admin:
            raise PermissionDenied
        start, end = form.cleaned_data["start"], form.cleaned_data["end"]
        try:
            config = _datev_config(camp) if datev else None
            data = build_finance_export_data(camp=camp, period_start=start, period_end=end)
            if config:
                payload = serialize_datev_buchungsstapel(data, config)
                filename = f"EXTF_CampTower_{camp.pk}_{start}_{end}.csv"
                content_type = "text/csv; charset=windows-1252"
            else:
                payload = finance_workbook_bytes(data)
                filename = f"Finanzen_{camp.pk}_{start}_{end}.xlsx"
                content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        except DatevExportError as exc:
            for error in exc.errors:
                form.add_error(None, error)
        except (json.JSONDecodeError, RecursionError):
            form.add_error(None, "Die DATEV-Konfiguration ist kein gültiges JSON.")
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            response = HttpResponse(payload, content_type=content_type)
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response
    return render(
        request,
        "billing/finance_export.html",
        {"camp": camp, "form": form, "admin": admin},
        status=400 if form.is_bound else 200,
    )
