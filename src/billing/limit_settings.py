"""Operator-only overview and resource limits."""

import re
from decimal import Decimal
from typing import Any

from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from .models import RuntimeLimits
from .permissions import superuser_required
from .runtime_limits import (
    BYTE_FIELDS,
    LIMIT_FIELDS,
    MAX_BYTE_VALUE,
    MAX_COUNT_VALUE,
    StaleLimits,
    current_limits,
    mib_text,
    save_limits,
)


class MiBField(forms.CharField):
    """Accept exact MiB amounts and return an integral number of bytes."""

    def __init__(self, label: str) -> None:
        super().__init__(label=label, max_length=34, widget=forms.TextInput(attrs={"inputmode": "decimal"}))

    def clean(self, value: Any) -> int:
        text = super().clean(value)
        if not re.fullmatch(r"[0-9]{1,13}(?:[.,][0-9]{1,20})?", text):
            raise forms.ValidationError("Gib eine Größe in MiB ohne Tausendertrennzeichen ein.")
        numerator, denominator = Decimal(text.replace(",", ".")).as_integer_ratio()
        size, remainder = divmod(numerator * 1048576, denominator)
        if remainder or not 1 <= size <= MAX_BYTE_VALUE:
            raise forms.ValidationError("Die Größe muss einer gültigen Anzahl ganzer Byte ab 1 entsprechen.")
        return size


class OperatorLimitsForm(forms.Form):
    """Bind edits to the exact version displayed when opening the form."""

    consent_mib = MiBField("Einwilligungsanhänge je Lager (MiB)")
    camp_mib = MiBField("Belege je Lager (MiB)")
    person_mib = MiBField("Belege je Person (MiB)")
    receipt_count = forms.IntegerField(label="Beleganzahl je Person", min_value=1, max_value=MAX_COUNT_VALUE)
    pending_count = forms.IntegerField(label="Offene Anträge je Person", min_value=1, max_value=MAX_COUNT_VALUE)

    def __init__(self, request: HttpRequest, **kwargs: Any) -> None:
        super().__init__(request.POST if request.method == "POST" else None, **kwargs)
        self.fields[
            "consent_mib"
        ].help_text = (
            "Standardwert: 512 MiB. Begrenzt Anhänge für Einwilligungen pro Lager. Vorhandene Dateien bleiben erhalten."
        )
        self.fields[
            "camp_mib"
        ].help_text = "Standardwert: 512 MiB. Neue Belege dürfen das Gesamtvolumen eines Lagers nicht überschreiten."
        self.fields[
            "person_mib"
        ].help_text = "Standardwert: 64 MiB. Begrenzt alle Belege einer Person zusätzlich zur Lagergrenze."
        self.fields[
            "receipt_count"
        ].help_text = (
            "Standardwert: 100. Diese Anzahl an Belegen darf eine Person auch bei kleinen Dateien nicht überschreiten."
        )
        self.fields["pending_count"].help_text = (
            "Standardwert: 25. Bei Erreichen der Grenze kann die Person erst nach Bearbeitung "
            "wieder Anträge im Kiosk einreichen."
        )
        allowed = {*self.fields, "csrfmiddlewaretoken"}
        self.invalid_payload = bool(request.FILES) or any(
            key not in allowed or len(request.POST.getlist(key)) != 1 for key in request.POST
        )

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        if self.invalid_payload:
            raise forms.ValidationError("Das Formular enthält unbekannte oder doppelte Felder.")
        return cleaned

    def limits(self) -> dict[str, int]:
        """Return the validated numeric snapshot without any credentials."""
        return {name: self.cleaned_data[name.replace("_bytes", "_mib")] for name in LIMIT_FIELDS}

    revision = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    current_password = forms.CharField(
        label="Aktuelles Passwort",
        strip=False,
        max_length=4096,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


@transaction.atomic
def _apply_change(actor_id: int | None, form: OperatorLimitsForm) -> None:
    """Recheck the current account and its local password before appending a revision."""
    if actor_id is None:
        raise PermissionDenied
    actor = User.objects.select_for_update().filter(pk=actor_id, is_active=True, is_superuser=True).first()
    if actor is None:
        raise PermissionDenied
    if not actor.check_password(form.cleaned_data.pop("current_password")):
        form.add_error("current_password", "Bitte bestätige die Änderung mit deinem aktuellen lokalen Passwort.")
        return
    save_limits(
        values=form.limits(), actor_id=actor.pk, source="admin", expected_revision=form.cleaned_data["revision"]
    )


@never_cache
@superuser_required
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters()
def limit_settings(request: HttpRequest) -> HttpResponse:
    """Display effective limits and require fresh local authentication for every write."""
    limits = current_limits()
    initial = {
        name.replace("_bytes", "_mib"): mib_text(getattr(limits, name))
        if name in BYTE_FIELDS
        else getattr(limits, name)
        for name in LIMIT_FIELDS
    }
    form = OperatorLimitsForm(request, initial={**initial, "revision": limits.pk or 0})
    status = 200
    if form.is_valid():
        try:
            _apply_change(request.user.pk, form)
        except StaleLimits:
            form.add_error(None, "Die Werte wurden zwischenzeitlich geändert. Lade die Seite neu.")
            status = 409
        if not form.errors:
            messages.success(request, "Die Grenzen für Speicher und Kiosk wurden gespeichert.")
            return redirect("limit-settings")
    return render(
        request,
        "billing/limit_settings.html",
        {"form": form, "limits": limits, "history": RuntimeLimits.objects.order_by("-pk")[:5]},
        status=status,
    )
