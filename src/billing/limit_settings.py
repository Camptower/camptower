"""Forms shared by first enrollment and operator-only resource limits."""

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
    LIMIT_FIELDS,
    MAX_BYTE_VALUE,
    MAX_COUNT_VALUE,
    StaleLimits,
    current_limits,
    environment_limits,
    save_limits,
)


class LimitsForm(forms.Form):
    """Allow only the five integer budgets, plus the enclosing form's known fields."""

    consent_bytes = forms.IntegerField(
        label="Einwilligungsanhänge je Lager (Byte)", min_value=1, max_value=MAX_BYTE_VALUE
    )
    camp_bytes = forms.IntegerField(label="Belege je Lager (Byte)", min_value=1, max_value=MAX_BYTE_VALUE)
    person_bytes = forms.IntegerField(label="Belege je Person (Byte)", min_value=1, max_value=MAX_BYTE_VALUE)
    receipt_count = forms.IntegerField(label="Beleganzahl je Person", min_value=1, max_value=MAX_COUNT_VALUE)
    pending_count = forms.IntegerField(label="Offene Anträge je Person", min_value=1, max_value=MAX_COUNT_VALUE)

    def __init__(self, request: HttpRequest, *, enrollment: forms.Form | None = None, **kwargs: Any) -> None:
        super().__init__(request.POST if request.method == "POST" else None, **kwargs)
        allowed = {*self.fields, "csrfmiddlewaretoken"}
        self.enrolling = enrollment is not None
        if enrollment is not None:
            allowed.update(enrollment.fields)
            for field in self.fields.values():
                field.required = False
                field.widget.attrs["placeholder"] = "Betriebswert"
        self.invalid_payload = bool(request.FILES) or any(
            key not in allowed or len(request.POST.getlist(key)) != 1 for key in request.POST
        )

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        if self.invalid_payload:
            raise forms.ValidationError("Das Formular enthält unbekannte oder doppelte Felder.")
        if self.enrolling:
            for name, default in environment_limits().items():
                if name in cleaned and cleaned[name] is None:
                    try:
                        cleaned[name] = self.fields[name].clean(default)
                    except forms.ValidationError:
                        self.add_error(
                            name, "Der Betriebswert liegt außerhalb des gültigen Bereichs. Gib einen Wert ein."
                        )
        return cleaned

    def limits(self) -> dict[str, int]:
        """Return the validated numeric snapshot without any credentials."""
        return {name: self.cleaned_data[name] for name in LIMIT_FIELDS}


class OperatorLimitsForm(LimitsForm):
    """Bind edits to the exact version displayed when opening the form."""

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
    initial = {name: getattr(limits, name) for name in LIMIT_FIELDS}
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
