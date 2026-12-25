"""One-off, operator-triggered reminders for verified guardian requirements."""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.core.mail import EmailMultiAlternatives
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.html import escape

from .consent_email_binding import consent_recipient_matches
from .consent_requirements import get_consent_requirements_for_subjects
from .email_delivery import _check_recipient, _smtp_connection, is_email_configuration_usable, normalize_recipient_email
from .feature_controls import feature_enabled
from .models import Camp, ConsentGuardianInvite, ConsentReminderDelivery, EmailConfiguration

logger = logging.getLogger(__name__)
REMINDER_SUBJECT = "Erinnerung zu einer angeforderten Erklärung"
REMINDER_BODY = (
    "Für eine angeforderte Erklärung liegt noch keine Einreichung vor. "
    "Bitte nutze die bereits erhaltene Einladung oder wende dich an die Lagerleitung."
)
MAX_CANDIDATES = 500


@dataclass(frozen=True)
class ConsentReminderResult:
    """Safe aggregate results for one explicit camp run."""

    sent: int = 0
    skipped: int = 0
    failed: int = 0
    next_cursor: UUID | None = None


def _pending_scopes(invites: list[ConsentGuardianInvite]) -> set[tuple[int, int]]:
    pairs = []
    for item in invites:
        profile = item.contact.profile
        subject = profile.participant or profile.family_member
        if subject is not None:
            pairs.append((profile.pk, subject))
    subjects = [subject for _profile_id, subject in pairs]
    requirements = get_consent_requirements_for_subjects(subjects)
    pending: set[tuple[int, int]] = set()
    for (profile_id, _subject), current in zip(pairs, requirements, strict=True):
        pending.update(
            (profile_id, requirement.definition.pk)
            for requirement in current
            if requirement.role == "guardian" and requirement.status == "pending"
        )
    return pending


def _currently_eligible(ticket_id, expected_digest: str, now: datetime) -> tuple[str, int, int] | None:
    ticket = (
        ConsentGuardianInvite.objects.select_related(
            "contact__profile__participant", "contact__profile__family_member__guardian", "definition__camp"
        )
        .defer(
            "link_digest",
            "code_digest",
            "contact__name",
            "contact__profile__participant__first_name",
            "contact__profile__participant__last_name",
            "contact__profile__family_member__first_name",
            "contact__profile__family_member__last_name",
            "definition__title",
            "definition__text",
            "definition__form_schema",
            "definition__pdf_data",
        )
        .filter(
            pk=ticket_id,
            consumed_at__isnull=True,
            revoked_at__isnull=True,
            invalidated_at__isnull=True,
            delivered_at__isnull=False,
            expires_at__gt=now,
        )
        .filter(
            Q(contact__profile__participant__archived_at__isnull=True)
            | Q(contact__profile__family_member__is_active=True)
        )
        .first()
    )
    if ticket is None:
        return None
    contact = ticket.contact
    definition = ticket.definition
    if (
        contact.status != "verified"
        or contact.verified_at is None
        or contact.verified_by_id is None
        or not contact.verification_basis.strip()
        or ticket.recipient_digest != expected_digest
        or not consent_recipient_matches(contact.email, expected_digest)
        or definition.status != "published"
        or not definition.required
        or definition.declarant_role != "guardian"
        or definition.kind != "declaration"
        or not feature_enabled(definition.camp, "consent")
    ):
        return None
    profile = contact.profile
    subject = profile.participant or profile.family_member
    if subject is None:
        return None
    requirements = get_consent_requirements_for_subjects([subject])[0]
    if not any(
        item.definition.pk == definition.pk and item.role == "guardian" and item.status == "pending"
        for item in requirements
    ):
        return None
    try:
        email = normalize_recipient_email(contact.email)
    except ValueError:
        return None
    return email, profile.pk, definition.pk


def send_missing_consent_reminders(
    *, camp_id: int, after_invite_id: UUID | None = None, now: datetime | None = None
) -> ConsentReminderResult:
    """Send at most one neutral reminder per profile/current definition in one camp.

    A camp ID is mandatory. Only active, unexpired guardian invitations with a
    verified address snapshot are eligible. The address and requirement are
    rechecked immediately before SMTP; links and credentials are never included.
    """
    current = now or timezone.now()
    if not timezone.is_aware(current):
        raise ValueError("Reminder timestamps must be timezone-aware.")
    if after_invite_id is not None and not isinstance(after_invite_id, UUID):
        raise ValueError("Invitation cursor must be a UUID.")
    camp = Camp.objects.filter(pk=camp_id).first()
    if camp is None:
        raise ValueError("Camp not found.")
    if not feature_enabled(camp, "consent"):
        return ConsentReminderResult()
    invites = list(
        ConsentGuardianInvite.objects.filter(
            definition__camp_id=camp_id,
            **({"pk__gt": after_invite_id} if after_invite_id is not None else {}),
            definition__status="published",
            definition__kind="declaration",
            definition__required=True,
            definition__declarant_role="guardian",
            contact__status="verified",
            contact__verified_at__isnull=False,
            contact__verified_by__isnull=False,
            contact__verification_basis__gt="",
            consumed_at__isnull=True,
            revoked_at__isnull=True,
            invalidated_at__isnull=True,
            delivered_at__isnull=False,
            expires_at__gt=current,
        )
        .filter(
            Q(contact__profile__participant__camp_id=camp_id, contact__profile__participant__archived_at__isnull=True)
            | Q(
                contact__profile__family_member__guardian__camp_id=camp_id,
                contact__profile__family_member__is_active=True,
            )
        )
        .exclude(recipient_digest__isnull=True)
        .select_related("contact__profile__participant", "contact__profile__family_member__guardian", "definition")
        .defer(
            "link_digest",
            "code_digest",
            "contact__name",
            "contact__profile__participant__first_name",
            "contact__profile__participant__last_name",
            "contact__profile__family_member__first_name",
            "contact__profile__family_member__last_name",
            "definition__title",
            "definition__text",
            "definition__form_schema",
            "definition__pdf_data",
        )
        .order_by("pk")[: MAX_CANDIDATES + 1]
    )
    next_cursor = invites[MAX_CANDIDATES - 1].pk if len(invites) > MAX_CANDIDATES else None
    invites = invites[:MAX_CANDIDATES]
    pending = _pending_scopes(invites)
    eligible = [
        item
        for item in invites
        if (item.contact.profile_id, item.definition_id) in pending
        and item.recipient_digest is not None
        and consent_recipient_matches(item.contact.email, item.recipient_digest)
    ]
    sent = skipped = failed = 0
    configuration = EmailConfiguration.load()
    if eligible and not is_email_configuration_usable(configuration):
        return ConsentReminderResult(skipped=len(eligible))
    connection = _smtp_connection(configuration) if eligible else None
    try:
        for ticket in eligible:
            recipient_digest = ticket.recipient_digest
            if recipient_digest is None:
                skipped += 1
                continue
            try:
                with transaction.atomic():
                    Camp.objects.select_for_update().get(pk=camp_id)
                    delivery, created = ConsentReminderDelivery.objects.get_or_create(
                        camp_id=camp_id,
                        definition_id=ticket.definition_id,
                        profile_id=ticket.contact.profile_id,
                        defaults={
                            "recipient_digest": recipient_digest,
                            "status": "sending",
                        },
                    )
            except IntegrityError:
                skipped += 1
                continue
            if not created:
                skipped += 1
                continue
            checked = _currently_eligible(ticket.pk, recipient_digest, timezone.now())
            if checked is None or checked[1:] != (delivery.profile_id, delivery.definition_id):
                ConsentReminderDelivery.objects.filter(pk=delivery.pk).update(status="skipped")
                skipped += 1
                continue
            message = EmailMultiAlternatives(
                subject=REMINDER_SUBJECT,
                body=REMINDER_BODY,
                from_email=configuration.from_email,
                to=[checked[0]],
                reply_to=[configuration.reply_to] if configuration.reply_to else None,
                connection=connection,
            )
            message.attach_alternative(f"<p>{escape(REMINDER_BODY)}</p>", "text/html")
            try:
                _check_recipient(checked[0], configuration)
                if message.send(fail_silently=False) == 1:
                    ConsentReminderDelivery.objects.filter(pk=delivery.pk).update(status="sent")
                    sent += 1
                else:
                    ConsentReminderDelivery.objects.filter(pk=delivery.pk).update(status="failed")
                    failed += 1
            except (smtplib.SMTPException, OSError) as error:
                ConsentReminderDelivery.objects.filter(pk=delivery.pk).update(status="failed")
                logger.warning("Consent reminder delivery failed (%s).", type(error).__name__)
                failed += 1
    finally:
        close = getattr(connection, "close", None)
        if close is not None:
            close()
    return ConsentReminderResult(sent=sent, skipped=skipped, failed=failed, next_cursor=next_cursor)
