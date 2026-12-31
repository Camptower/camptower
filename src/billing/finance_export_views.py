"""Private, read-only finance downloads for a single camp and period."""

from typing import Any

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .datev_export import DatevExportError, serialize_datev_buchungsstapel
from .datev_profiles import ProfileState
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
    state = None
    status = 400 if form.is_bound else 200
    if form.is_valid():
        datev = form.cleaned_data["format"] == "datev"
        if datev and not admin:
            raise PermissionDenied
        start, end = form.cleaned_data["start"], form.cleaned_data["end"]
        try:
            config = None
            if datev:
                state = ProfileState.load(camp)
                # Old forms without a stamp are safe only while this camp has never switched profiles.
                stamps = request.POST.getlist("datev_stamp")
                if (state.revision or stamps) and stamps != [state.stamp()]:
                    status = 409
                    raise ValueError("Das DATEV-Profil hat sich geändert. Bitte prüfe den aktuellen Stand.")
                config = state.export_config()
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
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            response = HttpResponse(payload, content_type=content_type)
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response
    if admin and state is None:
        state = ProfileState.load(camp)
    return render(
        request,
        "billing/finance_export.html",
        {
            "camp": camp,
            "form": form,
            "admin": admin,
            "datev_state": state,
            "datev_stamp": state.stamp() if state else "",
        },
        status=status,
    )
