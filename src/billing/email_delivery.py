import hashlib
import logging
import re
import smtplib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from email.utils import formataddr
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import escape

from . import branding
from .cloudflare_email import CloudflareBackend, CloudflareDeliveryError, cloudflare_address
from .email_credentials import EmailCredentialError
from .exporters import settlement_snapshot_pdf_bytes
from .models import (
    AccountRecoveryToken,
    Camp,
    CampAnnouncement,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
    LoginEmailChangeRequest,
    Participant,
    Settlement,
    SettlementRun,
)
from .notifications import InformationPushTarget, queue_information_push_batch
from .recovery_tokens import (
    RECOVERY_TOKEN_PLACEHOLDER,
    activate_account_recovery_token,
    bind_account_recovery_email_recipient,
)

logger = logging.getLogger(__name__)
EMAIL_RETRY_DELAYS = (60, 300, 1800, 7200, 21600)
PROCESSING_LEASE = timedelta(minutes=15)


def normalize_recipient_email(email: str) -> str:
    """Normalize and validate one recipient address from persisted application data."""
    normalized_email = email.strip().casefold()
    try:
        validate_email(normalized_email)
    except ValidationError as error:
        raise ValueError("Die Empfängerauswahl enthält eine ungültige E-Mail-Adresse.") from error
    return normalized_email


def has_valid_recipient_email(email: str) -> bool:
    """Return whether persisted application data contains a deliverable address."""
    try:
        normalize_recipient_email(email)
    except ValueError:
        return False
    return True


def is_email_configuration_usable(configuration: EmailConfiguration) -> bool:
    """Check the selected transport without contacting a provider."""
    if not configuration.enabled or not has_valid_recipient_email(configuration.from_email):
        return False
    if configuration.provider == EmailConfiguration.Provider.CLOUDFLARE:
        return bool(
            re.fullmatch(r"[a-fA-F0-9]{32}", configuration.cloudflare_account_id)
            and configuration.cloudflare_token_encrypted
        )
    return configuration.provider == EmailConfiguration.Provider.SMTP and bool(configuration.host.strip())


def _information_dedupe_key(email: str) -> str:
    """Return a fixed-length, non-PII key for one normalized information recipient."""
    return f"information:{hashlib.sha256(email.encode()).hexdigest()}"


@dataclass(frozen=True)
class EmailDeliveryResult:
    """Summarize one bounded manual email outbox delivery batch."""

    sent: int = 0
    retried: int = 0
    failed: int = 0


class AccountRecoveryDeliveryError(ValueError):
    """Report that a queued recovery capability is no longer deliverable."""


class LoginEmailChangeDeliveryError(ValueError):
    """Report that a queued login email change confirmation is no longer deliverable."""


class _MissingFrozenAttachmentError(ValueError):
    """Report that a queued settlement delivery is missing its frozen PDF attachment."""


@dataclass(frozen=True)
class InformationRecipient:
    """Describe one normalized recipient and the selected participant names."""

    email: str
    names: list[str]


@dataclass(frozen=True)
class SettlementRecipient:
    """Describe one selected invoice snapshot and its frozen delivery mapping."""

    settlement: Settlement
    email: str
    name: str
    filename: str
    previously_sent: bool
    already_queued: bool


def information_recipient_mapping(recipients: Iterable[InformationRecipient]) -> list[dict[str, object]]:
    """Return the stable recipient mapping included in an information preview."""
    return [{"email": recipient.email, "names": list(recipient.names)} for recipient in recipients]


def settlement_recipient_mapping(recipients: Iterable[SettlementRecipient]) -> list[dict[str, object]]:
    """Return the stable recipient mapping included in an invoice preview."""
    return [
        {
            "settlement_id": recipient.settlement.pk,
            "email": recipient.email,
            "name": recipient.name,
            "filename": recipient.filename,
            "previously_sent": recipient.previously_sent,
            "already_queued": recipient.already_queued,
        }
        for recipient in recipients
    ]


def _validate_message(subject: str, body: str) -> tuple[str, str]:
    clean_subject = subject.strip()
    clean_body = body.strip()
    if not clean_subject or len(clean_subject) > 160 or "\r" in clean_subject or "\n" in clean_subject:
        raise ValueError("Der Betreff ist ungültig.")
    if not clean_body or len(clean_body) > 10_000:
        raise ValueError("Die Nachricht ist ungültig.")
    return clean_subject, clean_body


def _with_sender_footer(body: str, sender: Any) -> str:
    """Append the explicit sender attribution to a manually composed email."""
    sender_name = sender.get_full_name().strip() or sender.get_username()
    return f"{body}\n\n---\nGesendet von: {sender_name}"


def resolve_information_recipients(*, camp: Camp, participant_ids: Iterable[int]) -> list[InformationRecipient]:
    """Resolve an exact participant selection into unique normalized email recipients."""
    requested_ids = {int(participant_id) for participant_id in participant_ids}
    if not requested_ids:
        raise ValueError("Mindestens ein Empfänger muss ausgewählt werden.")
    participants = list(
        Participant.objects.filter(
            camp=camp,
            archived_at__isnull=True,
            pk__in=requested_ids,
        ).order_by("last_name", "first_name", "pk")
    )
    if {participant.pk for participant in participants} != requested_ids:
        raise ValueError("Die Empfängerauswahl enthält ungültige Teilnehmer.")

    recipients: dict[str, list[str]] = defaultdict(list)
    for participant in participants:
        if has_valid_recipient_email(participant.email):
            normalized_email = normalize_recipient_email(participant.email)
            recipients[normalized_email].append(participant.full_name)
    return [InformationRecipient(email=email, names=sorted(names)) for email, names in sorted(recipients.items())]


def _settlement_attachment_filename(settlement: Settlement) -> str:
    """Return the canonical PDF attachment filename for one versioned settlement snapshot."""
    run = settlement.run
    if run is None:
        raise ValueError("Historical settlement PDF requires a versioned run.")
    return f"abrechnung-{settlement.pk}-v{run.version}.pdf"


def resolve_settlement_recipients(
    *,
    run: SettlementRun,
    settlement_ids: Iterable[int],
) -> list[SettlementRecipient]:
    """Resolve an exact settlement selection into recipient and attachment mappings."""
    requested_ids = {int(settlement_id) for settlement_id in settlement_ids}
    if not requested_ids:
        raise ValueError("Mindestens eine Rechnung muss ausgewählt werden.")
    settlements = list(
        Settlement.objects.select_related("participant", "run", "run__camp")
        .filter(run=run, pk__in=requested_ids)
        .order_by("participant_name", "pk")
    )
    if {settlement.pk for settlement in settlements} != requested_ids:
        raise ValueError("Die Auswahl enthält ungültige Abrechnungen.")
    previously_sent_ids = set(
        EmailDelivery.objects.filter(
            settlement_id__in=requested_ids,
            status=EmailDelivery.Status.SENT,
        ).values_list("settlement_id", flat=True)
    )
    already_queued_ids = set(
        EmailDelivery.objects.filter(
            settlement_id__in=requested_ids,
            status__in=[EmailDelivery.Status.PENDING, EmailDelivery.Status.PROCESSING],
        ).values_list("settlement_id", flat=True)
    )
    recipients = []
    for settlement in settlements:
        normalized_email = normalize_recipient_email(settlement.participant.email)
        recipients.append(
            SettlementRecipient(
                settlement=settlement,
                email=normalized_email,
                name=settlement.participant_name,
                filename=_settlement_attachment_filename(settlement),
                previously_sent=(
                    settlement.last_sent_email_delivery_id is not None or settlement.pk in previously_sent_ids
                ),
                already_queued=settlement.pk in already_queued_ids,
            )
        )
    return recipients


@transaction.atomic
def queue_information_email_batch(
    *,
    camp: Camp,
    participant_ids: Iterable[int],
    subject: str,
    body: str,
    created_by: Any,
    expected_recipient_mapping: list[dict[str, object]] | None = None,
) -> EmailBatch:
    """Queue a manually confirmed information email once per normalized address."""
    clean_subject, clean_body = _validate_message(subject, body)
    recipients = resolve_information_recipients(camp=camp, participant_ids=participant_ids)
    if not recipients:
        raise ValueError("Für die ausgewählten Teilnehmer wurde keine gültige E-Mail-Adresse gefunden.")
    if (
        expected_recipient_mapping is not None
        and information_recipient_mapping(recipients) != expected_recipient_mapping
    ):
        raise ValueError("Die Empfängerzuordnung wurde nach der Vorschau geändert.")

    batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject=clean_subject,
        body=clean_body,
        created_by=created_by,
    )
    EmailDelivery.objects.bulk_create(
        [
            EmailDelivery(
                batch=batch,
                recipient_email=recipient.email,
                recipient_names=recipient.names,
                dedupe_key=_information_dedupe_key(recipient.email),
                subject=clean_subject,
                body_text=_with_sender_footer(clean_body, created_by),
            )
            for recipient in recipients
        ]
    )
    return batch


@transaction.atomic
def queue_information_notifications(
    *,
    dispatch_id: str,
    camp: Camp,
    participant_ids: list[int],
    subject: str,
    body: str,
    created_by: Any,
    expected_recipient_mapping: list[dict[str, object]] | None,
    expected_push_targets: list[InformationPushTarget] | None,
    show_in_kiosk: bool,
) -> tuple[EmailBatch | None, int]:
    """Commit the reviewed channels together, including an optional camp-wide announcement."""
    batch = None
    if expected_recipient_mapping is not None:
        batch = queue_information_email_batch(
            camp=camp,
            participant_ids=participant_ids,
            subject=subject,
            body=body,
            created_by=created_by,
            expected_recipient_mapping=expected_recipient_mapping,
        )
    push_count = 0
    if expected_push_targets is not None:
        push_count = queue_information_push_batch(
            camp=camp,
            participant_ids=participant_ids,
            dispatch_id=dispatch_id,
            title=subject,
            body=body,
            expected_targets=expected_push_targets,
        )
        if push_count != len(expected_push_targets):
            raise ValueError("Push konnte nicht vollständig vorgemerkt werden. Bitte die Auswahl erneut prüfen.")
    if show_in_kiosk:
        CampAnnouncement.objects.create(camp=camp, title=subject, body=body, created_by=created_by)
    return batch, push_count


@transaction.atomic
def queue_account_recovery_email(
    *,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body: str,
    account_recovery: AccountRecoveryToken,
    camp: Camp | None = None,
) -> EmailDelivery:
    """Queue one system-generated credential-recovery email."""
    normalized_email = normalize_recipient_email(recipient_email)
    bind_account_recovery_email_recipient(account_recovery, normalized_email)
    clean_subject, clean_body = _validate_message(subject, body)
    batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.ACCOUNT_RECOVERY,
        subject=clean_subject,
        body=clean_body,
        created_by=None,
    )
    return EmailDelivery.objects.create(
        batch=batch,
        recipient_email=normalized_email,
        recipient_names=[recipient_name],
        dedupe_key=f"account-recovery:{hashlib.sha256(clean_body.encode()).hexdigest()}",
        subject=clean_subject,
        body_text=clean_body,
        account_recovery=account_recovery,
    )


@transaction.atomic
def queue_login_email_change_confirmation_email(
    *,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body: str,
    login_email_change: LoginEmailChangeRequest,
) -> EmailDelivery:
    """Queue one system-generated login email change confirmation message."""
    normalized_email = normalize_recipient_email(recipient_email)
    clean_subject, clean_body = _validate_message(subject, body)
    batch = EmailBatch.objects.create(
        camp=None,
        kind=EmailBatch.Kind.EMAIL_CHANGE,
        subject=clean_subject,
        body=clean_body,
        created_by=None,
    )
    return EmailDelivery.objects.create(
        batch=batch,
        recipient_email=normalized_email,
        recipient_names=[recipient_name],
        dedupe_key=f"email-change-confirm:{login_email_change.pk}:{hashlib.sha256(clean_body.encode()).hexdigest()[:16]}",
        subject=clean_subject,
        body_text=clean_body,
        login_email_change=login_email_change,
    )


@transaction.atomic
def queue_login_email_change_notice_email(
    *,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body: str,
) -> EmailDelivery:
    """Queue one security notice email sent to the previous login email address."""
    normalized_email = normalize_recipient_email(recipient_email)
    clean_subject, clean_body = _validate_message(subject, body)
    batch = EmailBatch.objects.create(
        camp=None,
        kind=EmailBatch.Kind.EMAIL_CHANGE,
        subject=clean_subject,
        body=clean_body,
        created_by=None,
    )
    return EmailDelivery.objects.create(
        batch=batch,
        recipient_email=normalized_email,
        recipient_names=[recipient_name],
        dedupe_key=f"email-change-notice:{hashlib.sha256(clean_body.encode()).hexdigest()}",
        subject=clean_subject,
        body_text=clean_body,
    )


@transaction.atomic
def queue_settlement_email_batch(
    *,
    run: SettlementRun,
    settlement_ids: Iterable[int],
    subject: str,
    body: str,
    created_by: Any,
    expected_recipient_mapping: list[dict[str, object]] | None = None,
    confirm_resend: bool = False,
) -> EmailBatch:
    """Queue selected immutable settlement PDFs for their current participant addresses."""
    clean_subject, clean_body = _validate_message(subject, body)
    requested_ids = {int(settlement_id) for settlement_id in settlement_ids}
    locked_ids = set(
        Settlement.objects.select_for_update().filter(run=run, pk__in=requested_ids).values_list("pk", flat=True)
    )
    if not requested_ids or locked_ids != requested_ids:
        raise ValueError("Die Auswahl enthält ungültige Abrechnungen.")
    if EmailDelivery.objects.filter(
        settlement_id__in=requested_ids,
        status__in=[EmailDelivery.Status.PENDING, EmailDelivery.Status.PROCESSING],
    ).exists():
        raise ValueError("Mindestens eine Rechnung ist bereits zum Versand vorgemerkt.")
    recipients = resolve_settlement_recipients(run=run, settlement_ids=requested_ids)
    if not confirm_resend and any(recipient.previously_sent for recipient in recipients):
        raise ValueError("Bereits versendete Rechnungen müssen erneut bestätigt werden.")
    if (
        expected_recipient_mapping is not None
        and settlement_recipient_mapping(recipients) != expected_recipient_mapping
    ):
        raise ValueError("Die Empfängerzuordnung wurde nach der Vorschau geändert.")

    deliveries: list[EmailDelivery] = []
    for recipient in recipients:
        attachment = settlement_snapshot_pdf_bytes(recipient.settlement)
        deliveries.append(
            EmailDelivery(
                recipient_email=recipient.email,
                recipient_names=[recipient.name],
                settlement=recipient.settlement,
                dedupe_key=f"settlement:{recipient.settlement.pk}",
                subject=clean_subject,
                body_text=_with_sender_footer(clean_body, created_by),
                attachment_filename=recipient.filename,
                attachment_content=attachment,
                attachment_sha256=hashlib.sha256(attachment).hexdigest(),
            )
        )

    batch = EmailBatch.objects.create(
        camp=run.camp,
        settlement_run=run,
        kind=EmailBatch.Kind.SETTLEMENT,
        subject=clean_subject,
        body=clean_body,
        created_by=created_by,
    )
    for delivery in deliveries:
        delivery.batch = batch
    EmailDelivery.objects.bulk_create(deliveries)
    return batch


class _RecipientBlocked(OSError):
    """The deployment does not permit this envelope recipient."""


def _formatted_sender(configuration: EmailConfiguration) -> str:
    """Encode the API sender before formataddr enforces its ASCII requirement."""
    address = configuration.from_email
    if configuration.provider == EmailConfiguration.Provider.CLOUDFLARE:
        address = cloudflare_address(address)
    return formataddr((configuration.from_name, address))


def _check_recipient(recipient: str, configuration: EmailConfiguration) -> None:
    allowed = settings.EMAIL_STAGING_ALLOWLIST
    if allowed is not None and configuration.provider == EmailConfiguration.Provider.CLOUDFLARE:
        # Keep the deployment's existing case-insensitive comparison local to
        # this policy. A malformed entry must never authorize a destination.
        try:
            target = cloudflare_address(recipient).casefold()
            if any(cloudflare_address(item).casefold() == target for item in allowed):
                return
        except CloudflareDeliveryError:
            raise _RecipientBlocked("recipient_blocked") from None
        raise _RecipientBlocked("recipient_blocked")
    if allowed is not None and (
        not has_valid_recipient_email(recipient) or recipient.strip().casefold() not in allowed
    ):
        raise _RecipientBlocked("recipient_blocked")


def _smtp_connection(configuration: EmailConfiguration) -> Any:
    """Shared mail factory, retaining the existing SMTP and consent integration point."""
    if settings.LOCAL_TEST_INSTANCE:
        return get_connection(backend="django.core.mail.backends.locmem.EmailBackend")
    if configuration.provider == EmailConfiguration.Provider.CLOUDFLARE:
        return CloudflareBackend(configuration.cloudflare_account_id, configuration.get_cloudflare_token())
    if configuration.provider != EmailConfiguration.Provider.SMTP:
        raise EmailCredentialError("Unbekannter Versanddienst.")
    return get_connection(
        backend="django.core.mail.backends.smtp.EmailBackend",
        host=configuration.host,
        port=configuration.port,
        username=configuration.username,
        password=configuration.get_password(),
        use_tls=configuration.security == EmailConfiguration.Security.STARTTLS,
        use_ssl=configuration.security == EmailConfiguration.Security.SSL,
        timeout=configuration.timeout,
    )


def _html_body(body: str) -> str:
    return f"<p>{escape(body).replace(chr(10), '<br>')}</p>"


def email_brand_name() -> str:
    """Keep header controls and the worker's token placeholder out of the display name."""
    name = str(branding.current())
    return name if name.isprintable() and RECOVERY_TOKEN_PLACEHOLDER not in name else "CampTower"


def send_configuration_test_email(configuration: EmailConfiguration, recipient: str) -> None:
    """Send one explicit test message for the saved configuration."""
    normalized_recipient = (
        cloudflare_address(recipient)
        if configuration.provider == EmailConfiguration.Provider.CLOUDFLARE
        else normalize_recipient_email(recipient)
    )
    _check_recipient(normalized_recipient, configuration)
    body = f"Diese Test-E-Mail bestätigt den Versand über {configuration.get_provider_display()}."
    connection = _smtp_connection(configuration)
    message = EmailMultiAlternatives(
        subject=f"Test der E-Mail-Einstellungen für {email_brand_name()}",
        body=body,
        from_email=_formatted_sender(configuration),
        to=[normalized_recipient],
        reply_to=[configuration.reply_to] if configuration.reply_to else None,
        connection=connection,
    )
    message.attach_alternative(_html_body(body), "text/html")
    message.send(fail_silently=False)


@transaction.atomic
def requeue_failed_email_delivery(delivery: EmailDelivery) -> None:
    """Reset one permanently failed delivery after an explicit administrator action."""
    settlement: Settlement | None = None
    if delivery.settlement_id is not None:
        settlement = Settlement.objects.select_for_update().get(pk=delivery.settlement_id)
    locked_delivery = EmailDelivery.objects.select_for_update().get(pk=delivery.pk)
    if locked_delivery.status != EmailDelivery.Status.FAILED:
        raise ValueError("Nur fehlgeschlagene E-Mails können erneut eingeplant werden.")
    if (
        locked_delivery.settlement_id is not None
        and EmailDelivery.objects.filter(
            settlement_id=locked_delivery.settlement_id,
            status__in=[EmailDelivery.Status.PENDING, EmailDelivery.Status.PROCESSING],
        )
        .exclude(pk=locked_delivery.pk)
        .exists()
    ):
        raise ValueError("Für diese Rechnung ist bereits ein Versand vorgemerkt.")
    if settlement is not None:
        if (settlement.last_sent_email_delivery_id or 0) > locked_delivery.pk or EmailDelivery.objects.filter(
            settlement=settlement,
            status=EmailDelivery.Status.SENT,
            pk__gt=locked_delivery.pk,
        ).exists():
            raise ValueError("Für diese Rechnung wurde bereits ein neuerer Versand abgeschlossen.")
        if not locked_delivery.attachment_content:
            raise ValueError("Die ursprüngliche PDF fehlt. Bitte eine neue Versandvorschau prüfen und bestätigen.")
    locked_delivery.status = EmailDelivery.Status.PENDING
    locked_delivery.attempts = 0
    locked_delivery.next_attempt_at = timezone.now()
    locked_delivery.processing_started_at = None
    locked_delivery.last_error_code = ""
    update_fields = [
        "status",
        "attempts",
        "next_attempt_at",
        "processing_started_at",
        "last_error_code",
        "updated_at",
    ]
    locked_delivery.save(update_fields=update_fields)


def _smtp_status_code(error: smtplib.SMTPException | OSError) -> int | None:
    smtp_code = getattr(error, "smtp_code", None)
    if isinstance(smtp_code, int):
        return smtp_code
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        for refusal in error.recipients.values():
            code = refusal[0]
            if isinstance(code, int):
                return code
    return None


def _is_permanent_smtp_failure(error: smtplib.SMTPException | OSError, smtp_code: int | None) -> bool:
    """Return whether an SMTP failure cannot recover after a configuration update."""
    if isinstance(
        error,
        (
            smtplib.SMTPAuthenticationError,
            smtplib.SMTPSenderRefused,
            smtplib.SMTPHeloError,
        ),
    ):
        return False
    return isinstance(smtp_code, int) and 500 <= smtp_code < 600


def _send_delivery(
    delivery: EmailDelivery,
    *,
    configuration: EmailConfiguration,
    connection: Any,
) -> str:
    _check_recipient(delivery.recipient_email, configuration)
    body_text = delivery.body_text
    if delivery.account_recovery_id is not None:
        raw_token = activate_account_recovery_token(
            delivery.account_recovery_id,
            recipient_email=delivery.recipient_email,
        )
        if raw_token is None or RECOVERY_TOKEN_PLACEHOLDER not in body_text:
            raise AccountRecoveryDeliveryError("Account recovery is no longer deliverable")
        body_text = body_text.replace(RECOVERY_TOKEN_PLACEHOLDER, raw_token)
    if delivery.login_email_change_id is not None:
        from .login_email_change import (
            LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER,
            activate_login_email_change_token,
        )

        raw_token = activate_login_email_change_token(
            delivery.login_email_change_id,
            recipient_email=delivery.recipient_email,
        )
        if raw_token is None or LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER not in body_text:
            raise LoginEmailChangeDeliveryError("Login email change confirmation is no longer deliverable")
        body_text = body_text.replace(LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER, raw_token)
    message = EmailMultiAlternatives(
        subject=delivery.subject,
        body=body_text,
        from_email=_formatted_sender(configuration),
        to=[delivery.recipient_email],
        reply_to=[configuration.reply_to] if configuration.reply_to else None,
        connection=connection,
    )
    html: str
    if delivery.batch.kind == EmailBatch.Kind.INFORMATION:
        html = render_to_string(
            "billing/information_email.html",
            {"subject": delivery.subject, "body": body_text},
        )
    else:
        html = _html_body(body_text)
    message.attach_alternative(html, "text/html")
    attachment_sha256 = delivery.attachment_sha256
    if delivery.settlement_id is not None:
        attachment = bytes(delivery.attachment_content or b"")
        if not attachment or not delivery.attachment_filename or not attachment_sha256:
            raise _MissingFrozenAttachmentError("Invoice email requires a frozen attachment.")
        message.attach(delivery.attachment_filename, attachment, "application/pdf")
    message.send(fail_silently=False)
    return attachment_sha256


def send_due_email_deliveries(*, batch_size: int = 25, connection: Any | None = None) -> EmailDeliveryResult:
    """Deliver manually confirmed email outbox entries without selecting recipients."""
    configuration = EmailConfiguration.load()
    if not configuration.enabled:
        return EmailDeliveryResult()
    now = timezone.now()
    EmailDelivery.objects.filter(
        status=EmailDelivery.Status.PROCESSING,
        processing_started_at__lt=now - PROCESSING_LEASE,
    ).update(
        status=EmailDelivery.Status.PENDING,
        processing_started_at=None,
        next_attempt_at=now,
    )
    delivery_ids = list(
        EmailDelivery.objects.filter(
            status=EmailDelivery.Status.PENDING,
            next_attempt_at__lte=now,
        )
        .order_by("next_attempt_at", "pk")
        .values_list("pk", flat=True)[:batch_size]
    )
    if not delivery_ids:
        return EmailDeliveryResult()
    owns_connection = connection is None
    mail_connection = connection or _smtp_connection(configuration)
    connection_error: smtplib.SMTPException | OSError | None = None
    connection_opened = False
    if owns_connection:
        try:
            mail_connection.open()
        except (smtplib.SMTPException, OSError) as error:
            connection_error = error
        else:
            connection_opened = True
    sent = retried = failed = 0
    try:
        for delivery_id in delivery_ids:
            claim_time = timezone.now()
            claimed = EmailDelivery.objects.filter(
                pk=delivery_id,
                status=EmailDelivery.Status.PENDING,
                next_attempt_at__lte=now,
            ).update(
                status=EmailDelivery.Status.PROCESSING,
                processing_started_at=claim_time,
            )
            if not claimed:
                continue
            delivery = EmailDelivery.objects.select_related(
                "batch",
                "account_recovery",
                "login_email_change",
                "settlement",
                "settlement__run",
                "settlement__run__camp",
            ).get(pk=delivery_id)
            try:
                if connection_error is not None:
                    raise connection_error
                attachment_sha256 = _send_delivery(
                    delivery,
                    configuration=configuration,
                    connection=mail_connection,
                )
            except AccountRecoveryDeliveryError:
                delivery.attempts += 1
                delivery.status = EmailDelivery.Status.FAILED
                delivery.processing_started_at = None
                delivery.last_error_code = "recovery_unavailable"
                delivery.attachment_content = None
                delivery.save(
                    update_fields=[
                        "attempts",
                        "status",
                        "processing_started_at",
                        "last_error_code",
                        "attachment_content",
                        "updated_at",
                    ]
                )
                failed += 1
                continue
            except LoginEmailChangeDeliveryError:
                delivery.attempts += 1
                delivery.status = EmailDelivery.Status.FAILED
                delivery.processing_started_at = None
                delivery.last_error_code = "email_change_unavailable"
                delivery.attachment_content = None
                delivery.save(
                    update_fields=[
                        "attempts",
                        "status",
                        "processing_started_at",
                        "last_error_code",
                        "attachment_content",
                        "updated_at",
                    ]
                )
                if delivery.login_email_change_id is not None:
                    from .login_email_change import invalidate_login_email_change_request

                    invalidate_login_email_change_request(delivery.login_email_change_id)
                failed += 1
                continue
            except _MissingFrozenAttachmentError:
                delivery.attempts += 1
                delivery.status = EmailDelivery.Status.FAILED
                delivery.processing_started_at = None
                delivery.last_error_code = "missing_attachment"
                delivery.attachment_content = None
                delivery.save(
                    update_fields=[
                        "attempts",
                        "status",
                        "processing_started_at",
                        "last_error_code",
                        "attachment_content",
                        "updated_at",
                    ]
                )
                failed += 1
                logger.warning(
                    "Settlement email delivery missing frozen attachment",
                    extra={
                        "email_delivery_id": delivery.pk,
                        "attempt": delivery.attempts,
                    },
                )
                continue
            except (smtplib.SMTPException, OSError) as error:
                delivery.attempts += 1
                smtp_code = _smtp_status_code(error)
                ambiguous = smtp_code is None
                error_code = str(smtp_code or "delivery_error")
                if isinstance(error, CloudflareDeliveryError):
                    # A later retry could use SMTP after a provider change. Never
                    # automatically resubmit an API request that may have succeeded.
                    permanent = error.permanent or error.ambiguous
                    ambiguous = error.ambiguous
                    error_code = error.code
                elif isinstance(error, _RecipientBlocked):
                    permanent, ambiguous, error_code = True, False, "recipient_blocked"
                else:
                    permanent = _is_permanent_smtp_failure(error, smtp_code)
                ambiguous_recovery_delivery = bool(
                    delivery.account_recovery_id
                    and ambiguous
                    and AccountRecoveryToken.objects.filter(
                        pk=delivery.account_recovery_id,
                        token_digest__isnull=False,
                    ).exists()
                )
                ambiguous_email_change_delivery = bool(
                    delivery.login_email_change_id
                    and ambiguous
                    and LoginEmailChangeRequest.objects.filter(
                        pk=delivery.login_email_change_id,
                        token_digest__isnull=False,
                    ).exists()
                )
                if (
                    ambiguous_recovery_delivery
                    or ambiguous_email_change_delivery
                    or permanent
                    or delivery.attempts > len(EMAIL_RETRY_DELAYS)
                ):
                    delivery.status = EmailDelivery.Status.FAILED
                    failed += 1
                    if delivery.login_email_change_id and not ambiguous_email_change_delivery:
                        from .login_email_change import invalidate_login_email_change_request

                        invalidate_login_email_change_request(delivery.login_email_change_id)
                else:
                    delivery.status = EmailDelivery.Status.PENDING
                    delivery.next_attempt_at = now + timedelta(
                        seconds=EMAIL_RETRY_DELAYS[delivery.attempts - 1],
                    )
                    retried += 1
                delivery.processing_started_at = None
                delivery.last_error_code = error_code[:40]
                update_fields = [
                    "attempts",
                    "status",
                    "next_attempt_at",
                    "processing_started_at",
                    "last_error_code",
                    "updated_at",
                ]
                if delivery.status == EmailDelivery.Status.FAILED:
                    delivery.attachment_content = None
                    update_fields.append("attachment_content")
                delivery.save(update_fields=update_fields)
                logger.warning(
                    "Email delivery failed",
                    extra={
                        "email_delivery_id": delivery.pk,
                        "status_code": smtp_code,
                        "attempt": delivery.attempts,
                    },
                )
                continue

            delivery.status = EmailDelivery.Status.SENT
            delivery.sent_at = now
            delivery.attempts += 1
            delivery.processing_started_at = None
            delivery.last_error_code = ""
            delivery.attachment_sha256 = attachment_sha256
            delivery.attachment_content = None
            with transaction.atomic():
                # Update the settlement first, in the same lock order as queueing and manual retries.
                if delivery.settlement_id is not None:
                    Settlement.objects.filter(pk=delivery.settlement_id).filter(
                        Q(last_sent_email_delivery_id__isnull=True) | Q(last_sent_email_delivery_id__lt=delivery.pk)
                    ).update(last_sent_email_delivery_id=delivery.pk)
                delivery.save(
                    update_fields=[
                        "status",
                        "sent_at",
                        "attempts",
                        "processing_started_at",
                        "last_error_code",
                        "attachment_sha256",
                        "attachment_content",
                        "updated_at",
                    ]
                )
            sent += 1
    finally:
        if owns_connection and connection_opened:
            mail_connection.close()
    return EmailDeliveryResult(sent=sent, retried=retried, failed=failed)
