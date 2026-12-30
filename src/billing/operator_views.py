"""Read and revise allowlisted operator policies with fresh local authentication."""

from typing import Any

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import User
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST

from . import branding
from .models import FirstAdminBootstrapLock, OperatorPolicy, PasskeyCredential
from .operator_policy import (
    fingerprint,
    latest,
    passkey_identity,
    passkey_policy,
    push_binding,
    push_policy,
    secure_origin,
    valid_contact,
)
from .permissions import superuser_required
from .push_endpoints import configured_push_endpoint_policy
from .retention import cleanup_sensitive_records


class PolicyForm(forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=0)
    current_password = forms.CharField(
        label="Aktuelles Passwort",
        strip=False,
        max_length=4096,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, request: HttpRequest | None, section: str, initial: dict[str, Any]):
        super().__init__(
            request.POST if request else None,
            files=request.FILES if request else None,
            initial=initial,
            auto_id=f"id_{section}_%s",
        )
        self.order_fields([name for name in self.fields if name != "current_password"])
        allowed = {*self.fields, "csrfmiddlewaretoken"}
        self.invalid = bool(
            request
            and (
                any(
                    key != "logo" or "logo" not in self.fields or len(request.FILES.getlist(key)) != 1
                    for key in request.FILES
                )
                or any(
                    key not in allowed
                    or len(request.POST.getlist(key)) != 1
                    # Browsers submit an empty multipart part for an unselected file.
                    or (key == "logo" and (request.POST[key] != "" or key in request.FILES))
                    for key in request.POST
                )
            )
        )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if self.invalid:
            raise forms.ValidationError("Unbekannte oder doppelte Felder.")
        return data


SWITCH_CHOICES = [("off", "Aus"), ("on", "Aktiv")]


class BrandingForm(PolicyForm):
    display_name = forms.CharField(
        label="Anzeigename der Installation",
        max_length=40,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "CampTower"}),
    )
    logo = forms.FileField(
        label="Logo", required=False, widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg"})
    )
    reset_brand = forms.ChoiceField(
        choices=[("yes", "Standard wiederherstellen")], required=False, widget=forms.HiddenInput
    )

    def clean_display_name(self) -> str:
        name = self.cleaned_data["display_name"]
        if not name.isprintable():
            raise forms.ValidationError("Gib einen einzeiligen Namen ein.")
        return name

    def clean_logo(self) -> tuple[bytes, bytes, bytes] | None:
        upload = self.cleaned_data["logo"]
        return branding.prepare_logo(upload) if upload else None


class PasskeyForm(PolicyForm):
    enabled = forms.ChoiceField(
        label="Status",
        choices=SWITCH_CHOICES,
        help_text=(
            "Standardwert: Aus. Erlaubt die Anmeldung mit einem registrierten Gerät. Erfordert "
            "HTTPS und eine unveränderte RP-ID."
        ),
    )
    rp_name = forms.CharField(
        label="Anzeigename",
        max_length=64,
        strip=False,
        help_text=(
            "Standardwert: Fliegerlager-Abrechnung. Dieser Name erscheint im Passwortmanager. "
            "Bereits registrierte Passkeys behalten ihre Identität."
        ),
    )

    def clean_rp_name(self) -> str:
        name = str(self.cleaned_data["rp_name"])
        if not name.strip() or not name.isprintable():
            raise forms.ValidationError("Gib einen einzeiligen Namen ein.")
        return name.strip()


class PushForm(PolicyForm):
    enabled = forms.ChoiceField(
        label="Status",
        choices=SWITCH_CHOICES,
        help_text=(
            "Standardwert: Aus. Erlaubt Benachrichtigungen ab dem nächsten Worker-Durchlauf. "
            "HTTPS, ein externes Schlüsselpaar und freigegebene Dienste sind erforderlich."
        ),
    )
    subject = forms.CharField(
        label="VAPID-Kontakt",
        max_length=254,
        strip=False,
        required=False,
        help_text=(
            "Standardwert: keine gültige Adresse. Für den Versand braucht der Push-Dienst einen "
            "öffentlichen Kontakt, etwa mailto:kontakt@example.org."
        ),
    )
    interval = forms.IntegerField(
        label="Prüfintervall (Sekunden)",
        min_value=15,
        max_value=900,
        help_text=(
            "Standardwert: 60 Sekunden. Kürzere Abstände verkürzen die Wartezeit und erhöhen die Last des Push-Workers."
        ),
    )
    provider = forms.ChoiceField(
        label="Push-Dienst",
        required=False,
        help_text=(
            "Standardwert: alle extern freigegebenen Dienste. Bei Einschränkung können andere "
            "Abos beim Versand deaktiviert werden. Betroffene Geräte müssen sich dann erneut "
            "anmelden."
        ),
    )

    def __init__(self, request: HttpRequest | None, section: str, initial: dict[str, Any]):
        super().__init__(request, section, initial)
        allowed = sorted(configured_push_endpoint_policy().allowed_origins)
        self.fields["provider"] = forms.ChoiceField(
            label="Push-Dienst",
            required=False,
            help_text=self.fields["provider"].help_text,
            choices=[
                ("", "Dienst auswählen"),
                ("all", "Alle freigegebenen Dienste"),
                *((origin, origin) for origin in allowed if len(origin) <= 261),
            ],
        )

    def clean_subject(self) -> str:
        value = str(self.cleaned_data["subject"])
        if not value and self.cleaned_data.get("enabled") == "off":
            return ""
        if not valid_contact(value):
            raise forms.ValidationError("Gib genau eine gültige mailto-Adresse ohne Zusatzparameter ein.")
        return value


class RetentionForm(PolicyForm):
    email_days = forms.IntegerField(
        label="E-Mail-Zustellungen (Tage)",
        min_value=7,
        max_value=365,
        help_text=(
            "Standardwert: 90 Tage. Die nächste Bereinigung löscht ältere Zustelldaten. Bei "
            "einer Verkürzung folgt zuerst eine Vorschau."
        ),
    )
    recovery_hours = forms.IntegerField(
        label="Wiederherstellungsanfragen (Stunden)",
        min_value=24,
        max_value=72,
        help_text=(
            "Standardwert: 24 Stunden. Danach kann die Bereinigung ältere Anfragen entfernen. "
            "Die Gültigkeit der Anmeldelinks ändert sich nicht."
        ),
    )
    preview = forms.CharField(widget=forms.HiddenInput, required=False, max_length=512)
    confirm = forms.ChoiceField(choices=[("on", "Bestätigt"), ("", "")], required=False, widget=forms.HiddenInput)


class BackupForm(PolicyForm):
    interval = forms.IntegerField(
        label="Prüfintervall (Sekunden)",
        min_value=60,
        max_value=3600,
        help_text=(
            "Standardwert: 300 Sekunden. Der Worker prüft so oft, ob eine Sicherung fällig ist. "
            "Die Uhrzeit bleibt unter „Updates und Sicherungen“ eingestellt."
        ),
    )


FORMS = {"passkeys": PasskeyForm, "push": PushForm, "retention": RetentionForm, "backup": BackupForm}


def _initial(section: str, row: OperatorPolicy | None) -> dict[str, Any]:
    """Present the source actually in use, without displaying credentials."""
    data: dict[str, Any] = {"revision": row.pk if row else 0}
    if section == "passkeys":
        enabled = row.enabled if row else settings.PASSKEY_ENABLED
        data.update(enabled="on" if enabled else "off", rp_name=row.rp_name if row else settings.PASSKEY_RP_NAME)
    elif section == "push":
        enabled = row.enabled if row else settings.WEB_PUSH_ENABLED
        subject = row.subject if row else settings.WEB_PUSH_VAPID_SUBJECT
        data.update(
            enabled="on" if enabled else "off",
            subject=subject if valid_contact(subject) else "",
            provider=row.provider if row and row.provider else "all",
            interval=row.interval if row else settings.WEB_PUSH_WORKER_INTERVAL_SECONDS,
        )
    elif section == "retention":
        data.update(
            email_days=row.email_days if row else settings.EMAIL_DELIVERY_RETENTION_DAYS,
            recovery_hours=row.recovery_hours if row else settings.ACCOUNT_RECOVERY_REQUEST_TTL_HOURS,
        )
    else:
        data["interval"] = row.interval if row else settings.DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS
    return data


def _overview(
    request: HttpRequest, section: str = "", bound: PolicyForm | None = None, status: int = 200, preview_token: str = ""
) -> HttpResponse:
    context: dict[str, Any] = {
        "active_section": section,
        "preview_token": preview_token,
        "https": settings.HTTPS_ENABLED,
        "sso": settings.AUTHELIA_SSO_ENABLED,
        "passkeys_active": passkey_policy().enabled,
        "push_active": push_policy().enabled,
        "history": OperatorPolicy.objects.all()[:10],
    }
    brand = branding.current()
    context["branding_form"] = (
        bound
        if section == "branding"
        else BrandingForm(None, "branding", {"display_name": brand.display_name, "revision": brand.revision})
    )
    for name, cls in FORMS.items():
        row = latest(name)
        context[name + "_form"] = bound if name == section else cls(None, name, _initial(name, row))
        context[name + "_revision"] = row
    return render(request, "billing/operator_settings.html", context, status=status)


@never_cache
@superuser_required
@require_GET
def operator_settings(request: HttpRequest) -> HttpResponse:
    """Only authenticated operators can see deployment and policy state."""
    return _overview(request)


def _prepare_switch(
    request: HttpRequest, row: OperatorPolicy, previous: OperatorPolicy | None, form: PolicyForm
) -> None:
    data = form.cleaned_data
    row.enabled = data["enabled"] == "on"
    if row.enabled and (not request.is_secure() or secure_origin() != f"https://{request.get_host()}"):
        form.add_error(None, "Öffne den Betreiberbereich über die konfigurierte sichere HTTPS-Adresse.")
        return
    if row.section == "passkeys":
        row.rp_name = data["rp_name"]
        host, origin = passkey_identity()
        binding = fingerprint(host, origin)
        previous_binding = previous.binding if previous else ""
        if not previous and settings.PASSKEY_RP_ID and settings.PASSKEY_ORIGIN:
            previous_binding = fingerprint(settings.PASSKEY_RP_ID, settings.PASSKEY_ORIGIN)
        row.binding = previous_binding
        if row.enabled:
            if (
                not origin
                or (previous_binding and binding != previous_binding)
                or (not previous_binding and not settings.PASSKEY_RP_ID and PasskeyCredential.objects.exists())
            ):
                form.add_error(None, "Prüfe die unveränderte RP-ID und HTTPS-Adresse im Deployment.")
                return
            row.binding = binding
    else:
        row.interval = data["interval"]
        row.subject = data["subject"]
        provider = data["provider"] or (previous.provider if previous else "")
        row.provider = "" if provider == "all" else provider
        if row.enabled and row.provider and row.provider not in configured_push_endpoint_policy().allowed_origins:
            form.add_error("provider", "Wähle einen freigegebenen Dienst aus.")
            return
        if row.enabled:
            row.binding = push_binding()
            if not row.binding:
                form.add_error(None, "Ein passendes externes VAPID-Schlüsselpaar und erlaubte Push-Dienste fehlen.")


def _prepare_retention(row: OperatorPolicy, initial: dict[str, Any], form: PolicyForm) -> str:
    """Bind a short-lived deletion preview to account, revision and candidate cutoffs."""
    data = form.cleaned_data
    row.email_days = data["email_days"]
    row.recovery_hours = data["recovery_hours"]
    if (
        initial["email_days"]
        and initial["recovery_hours"]
        and data["email_days"] >= initial["email_days"]
        and data["recovery_hours"] >= initial["recovery_hours"]
    ):
        return ""
    candidate = [
        row.actor_id,
        data["revision"],
        initial["email_days"],
        initial["recovery_hours"],
        data["email_days"],
        data["recovery_hours"],
    ]
    salt = "billing.retention-preview"
    if data["confirm"] == "on":
        try:
            if signing.loads(data["preview"], salt=salt, max_age=300) == candidate:
                return ""
        except signing.BadSignature:
            pass
    preview = cleanup_sensitive_records(
        email_retention_days=data["email_days"],
        recovery_request_ttl_hours=data["recovery_hours"],
        include_sessions=False,
        dry_run=True,
    )
    form.add_error(
        None,
        f"Bei der nächsten Bereinigung können aktuell {preview.deleted_email_deliveries} E-Mail-Zustellungen und "
        f"{preview.deleted_recovery_requests} Wiederherstellungsanfragen unwiderruflich gelöscht werden. "
        "Bitte bestätige die Verkürzung.",
    )
    return signing.dumps(candidate, salt=salt)


@transaction.atomic
def _apply(request: HttpRequest, section: str, form: PolicyForm) -> tuple[int, str]:
    """Lock role and installation, then check revision and append a typed audit row."""
    if request.user.pk is None:
        raise PermissionDenied
    actor = User.objects.select_for_update().filter(pk=request.user.pk, is_active=True, is_superuser=True).first()
    if actor is None:
        raise PermissionDenied
    if not actor.check_password(form.cleaned_data.pop("current_password")):
        form.add_error("current_password", "Bitte bestätige mit deinem aktuellen lokalen Passwort.")
        return 200, ""
    FirstAdminBootstrapLock.objects.get_or_create(pk=1)
    FirstAdminBootstrapLock.objects.select_for_update().get(pk=1)
    if section == "branding":
        brand = branding.current()
        data = form.cleaned_data
        if brand.revision != data["revision"]:
            form.add_error(None, "Zwischenzeitlich geändert. Bitte lade die Seite neu.")
            return 409, ""
        branding.save_branding(brand, data["display_name"], data["logo"], bool(data["reset_brand"]))
        return 200, ""
    previous = latest(section)
    initial = _initial(section, previous)
    if initial["revision"] != form.cleaned_data["revision"]:
        form.add_error(None, "Zwischenzeitlich geändert. Bitte lade die Seite neu.")
        return 409, ""
    row = OperatorPolicy(section=section, actor_id=actor.pk)
    token = ""
    if section in {"passkeys", "push"}:
        _prepare_switch(request, row, previous, form)
    elif section == "retention":
        token = _prepare_retention(row, initial, form)
    else:
        row.interval = form.cleaned_data["interval"]
    if not form.errors:
        row.save(force_insert=True)
    return 200, token


@never_cache
@superuser_required
@require_POST
@sensitive_post_parameters()
def update_policy(request: HttpRequest, section: str) -> HttpResponse:
    """Apply one known form only. GET and unrelated settings cannot mutate policy."""
    if section != "branding" and section not in FORMS:
        raise Http404
    form = (BrandingForm if section == "branding" else FORMS[section])(request, section, {})
    status, token = 200, ""
    if form.is_valid():
        status, token = _apply(request, section, form)
        if not form.errors:
            messages.success(request, "Betreibereinstellungen gespeichert.")
            return redirect("operator-settings")
    return _overview(request, section, form, status, token)
