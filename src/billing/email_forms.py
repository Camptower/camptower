from typing import Any, cast

from django import forms
from django.http import QueryDict

from .cloudflare_email import CloudflareDeliveryError, cloudflare_address
from .email_credentials import EmailCredentialError
from .email_delivery import has_valid_recipient_email
from .models import CampAnnouncement, EmailConfiguration


class ManualEmailContentForm(forms.Form):
    subject = forms.CharField(label="Betreff", max_length=160)
    body = forms.CharField(
        label="Nachricht",
        max_length=10_000,
        widget=forms.Textarea(attrs={"rows": 10}),
    )

    def clean_subject(self) -> str:
        subject = self.cleaned_data["subject"].strip()
        if "\r" in subject or "\n" in subject:
            raise forms.ValidationError("Der Betreff darf keinen Zeilenumbruch enthalten.")
        return subject

    def restore_draft(self, data: QueryDict, selection: str, action: str) -> None:
        """Restore an unfinished draft without validating or authorizing a dispatch."""
        self.initial = {name: field.widget.value_from_datadict(data, {}, name) for name, field in self.fields.items()}
        if action == "select_all":
            targets = cast(forms.MultipleChoiceField, self.fields[selection])
            self.initial[selection] = [value for value, _ in cast(list[tuple[str, str]], targets.choices)]
        elif action == "clear":
            self.initial[selection] = []


class InformationEmailForm(ManualEmailContentForm):
    CHANNEL_CHOICES = [
        ("email", "Nur E-Mail"),
        ("push", "Nur Push"),
        ("both", "E-Mail & Push"),
    ]

    channels = forms.ChoiceField(
        label="Versandkanal",
        choices=CHANNEL_CHOICES,
        error_messages={"required": "Bitte einen Versandkanal wählen."},
        widget=forms.RadioSelect,
    )
    show_in_kiosk = forms.BooleanField(
        label="Zusätzlich als Ankündigung im Kiosk anzeigen",
        required=False,
        initial=False,
    )
    participants = forms.MultipleChoiceField(
        label="Empfänger",
        error_messages={"required": "Bitte mindestens eine Person auswählen."},
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args: Any, camp: Any, include_email_addresses: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.people = list(camp.participants.filter(archived_at__isnull=True).order_by("last_name", "first_name", "pk"))
        participant_field = cast(forms.MultipleChoiceField, self.fields["participants"])
        participant_field.choices = [
            (
                str(participant.pk),
                (
                    f"{participant.full_name} · {participant.email}"
                    if include_email_addresses
                    else f"{participant.full_name} (E-Mail hinterlegt)"
                )
                if has_valid_recipient_email(participant.email)
                else f"{participant.full_name} (Keine E-Mail)",
            )
            for participant in self.people
        ]


class CampAnnouncementForm(forms.ModelForm):
    class Meta:
        model = CampAnnouncement
        fields = ["title", "body", "is_active"]
        labels = {
            "title": "Titel",
            "body": "Inhalt",
            "is_active": "Im Kiosk anzeigen",
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "body": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class SettlementEmailForm(ManualEmailContentForm):
    settlements = forms.MultipleChoiceField(
        label="Rechnungen",
        error_messages={"required": "Bitte mindestens eine Rechnung auswählen."},
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args: Any, run: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.snapshots = list(run.settlements.select_related("participant").order_by("participant_name", "pk"))
        settlement_field = cast(forms.MultipleChoiceField, self.fields["settlements"])
        settlement_field.choices = [
            (
                str(settlement.pk),
                f"{settlement.participant_name} · {settlement.participant.email}",
            )
            for settlement in self.snapshots
            if has_valid_recipient_email(settlement.participant.email)
        ]


class EmailConfigurationForm(forms.ModelForm):
    """Edit the singleton email provider without exposing stored credentials."""

    CREDENTIAL_BOUND_FIELDS = ("host", "port", "username", "security")

    port = forms.IntegerField(label="SMTP-Port", min_value=1, max_value=65535)
    password = forms.CharField(
        label="SMTP-Passwort",
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Leer lassen, um das gespeicherte Passwort bei unveränderten Verbindungsdaten beizubehalten.",
    )
    timeout = forms.IntegerField(label="Zeitlimit in Sekunden", min_value=1, max_value=60)
    provider = forms.ChoiceField(label="Versanddienst", choices=EmailConfiguration.Provider.choices)
    cloudflare_account_id = forms.CharField(label="Cloudflare Account ID", required=False, max_length=32)
    cloudflare_token = forms.CharField(
        label="Cloudflare API-Token",
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "render_value": False}),
        help_text="Leer lassen, um das gespeicherte Token bei unveränderter Account ID beizubehalten.",
    )
    test_recipient = forms.EmailField(
        label="Empfänger der Test-E-Mail",
        required=False,
        help_text="Wird ausschließlich verwendet, wenn eine Test-E-Mail gesendet wird.",
    )

    class Meta:
        model = EmailConfiguration
        fields = [
            "enabled",
            "provider",
            "host",
            "port",
            "username",
            "password",
            "security",
            "from_name",
            "from_email",
            "reply_to",
            "timeout",
            "cloudflare_account_id",
        ]
        labels = {
            "enabled": "E-Mail-Versand aktivieren",
            "host": "SMTP-Host",
            "username": "SMTP-Benutzername",
            "security": "Transportverschlüsselung",
            "from_name": "Absendername",
            "from_email": "Absenderadresse",
            "reply_to": "Antwortadresse",
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._original_provider = self.instance.provider
        self.fields["provider"].initial = self.instance.provider
        # Older callers and existing SMTP forms omit this newly added selector.
        # Preserve their existing provider while rendering a non-empty selector.
        if self.is_bound and "provider" not in self.data:
            self.data = {**dict(self.data.items()), "provider": self.instance.provider}
        selected_provider = (
            self.data.get("provider", self.instance.provider) if self.is_bound else self.instance.provider
        )
        if selected_provider == EmailConfiguration.Provider.CLOUDFLARE:
            # Native email inputs may rewrite an IDN while parsing the initial
            # HTML, before the provider switcher runs. Keep Django's EmailField.
            for name in ("from_email", "reply_to", "test_recipient"):
                field = self.fields[name]
                field.widget = forms.TextInput(attrs={**field.widget.attrs, "inputmode": "email"})
            for field_name in ("host", "port", "username", "password", "security", "timeout"):
                self.fields[field_name].disabled = True
        else:
            for field_name in ("cloudflare_account_id", "cloudflare_token"):
                self.fields[field_name].disabled = True

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        provider = cleaned_data.get("provider") or self.instance.provider
        cleaned_data["provider"] = provider
        password = cleaned_data.get("password")
        if provider == EmailConfiguration.Provider.CLOUDFLARE:
            for field in ("from_email", "reply_to", "test_recipient"):
                if address := cleaned_data.get(field):
                    try:
                        cloudflare_address(address)
                    except CloudflareDeliveryError:
                        self.add_error(field, "Diese E-Mail-Adresse ist für Cloudflare ungültig.")
            account_id = cleaned_data.get("cloudflare_account_id", "").strip()
            if len(account_id) != 32 or any(character not in "0123456789abcdefABCDEF" for character in account_id):
                self.add_error(
                    "cloudflare_account_id", "Bitte eine gültige Cloudflare Account ID mit 32 Hex-Zeichen eingeben."
                )
            cleaned_data["cloudflare_account_id"] = account_id.lower()
            token = cleaned_data.get("cloudflare_token")
            if token and (
                not token.isascii()
                or any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in token)
            ):
                self.add_error("cloudflare_token", "Das API-Token enthält ungültige Steuerzeichen.")
            account_changed = account_id.lower() != self.instance.cloudflare_account_id.lower()
            if not token:
                if account_changed or not self.instance.cloudflare_token_encrypted:
                    self.add_error("cloudflare_token", "Für diesen Cloudflare-Account ist ein API-Token erforderlich.")
                else:
                    try:
                        self.instance.get_cloudflare_token()
                    except EmailCredentialError:
                        self.add_error(
                            "cloudflare_token",
                            "Das gespeicherte API-Token ist nicht mehr gültig. Bitte ein neues Token eingeben.",
                        )
            if "from_email" not in self.errors and not cleaned_data.get("from_email"):
                self.add_error("from_email", "Für Cloudflare ist eine Absenderadresse erforderlich.")
            return cleaned_data
        if provider != EmailConfiguration.Provider.SMTP:
            self.add_error("provider", "Bitte einen unterstützten Versanddienst auswählen.")
        endpoint_changed = any(
            field_name in cleaned_data and cleaned_data[field_name] != getattr(self.instance, field_name)
            for field_name in self.CREDENTIAL_BOUND_FIELDS
        )
        if not password and self.instance.password_encrypted and endpoint_changed:
            self.add_error(
                "password",
                "Die SMTP-Verbindungsdaten wurden geändert. Bitte ein neues SMTP-Passwort eingeben.",
            )
        provider_changed = provider != self.instance.provider
        if not cleaned_data.get("enabled") and not provider_changed:
            return cleaned_data
        for field_name in ("host", "from_email"):
            if not cleaned_data.get(field_name):
                self.add_error(field_name, "Dieses Feld ist bei aktiviertem Versand erforderlich.")
        if not password:
            if not self.instance.password_encrypted:
                self.add_error("password", "Für den aktivierten Versand ist ein SMTP-Passwort erforderlich.")
            elif not endpoint_changed:
                try:
                    self.instance.get_password()
                except EmailCredentialError:
                    self.add_error(
                        "password",
                        "Das gespeicherte Passwort ist nicht mehr gültig. Bitte ein neues SMTP-Passwort eingeben.",
                    )
        return cleaned_data

    def clean_from_name(self) -> str:
        from_name = self.cleaned_data["from_name"].strip()
        if "\r" in from_name or "\n" in from_name:
            raise forms.ValidationError("Der Absendername darf keinen Zeilenumbruch enthalten.")
        return from_name

    def save(self, commit: bool = True, *, updated_by: Any | None = None) -> EmailConfiguration:
        configuration = super().save(commit=False)
        password = self.cleaned_data.get("password")
        cloudflare_token = self.cleaned_data.get("cloudflare_token")
        if password:
            configuration.set_password(password)
        if cloudflare_token:
            configuration.set_cloudflare_token(cloudflare_token)
        if updated_by is not None:
            configuration.updated_by = updated_by
        if configuration.provider != self._original_provider:
            configuration.last_tested_at = None
            configuration.last_tested_by = None
        if commit:
            configuration.save()
        return configuration
