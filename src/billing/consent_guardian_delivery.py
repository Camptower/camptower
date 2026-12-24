"""Send and revoke administrator-triggered guardian access invitations.

Credentials are handed directly to an on-commit email callback. They are never
written to the general-purpose outbox, which persists message bodies in plaintext.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import formataddr
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import connection, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .consent_guardian_access import (
    IssuedGuardianAccess,
    _validate_scope,
    issue_guardian_access,
    revoke_guardian_access,
)
from .email_delivery import (
    _check_recipient,
    _html_body,
    _smtp_connection,
    is_email_configuration_usable,
    normalize_recipient_email,
)
from .feature_controls import feature_enabled
from .models import (
    Camp,
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    EmailConfiguration,
)
from .permissions import is_admin

logger = logging.getLogger(__name__)

DEFAULT_MAX_INVITATIONS_PER_WINDOW = 3
DEFAULT_INVITATION_WINDOW_SECONDS = 15 * 60
DEFAULT_RESEND_COOLDOWN_SECONDS = 60
DEFAULT_INVITATION_TTL_SECONDS = 60 * 60


class GuardianInvitationRateLimited(ValueError):
    """The contact has reached the configured invitation limit or cooldown."""


class GuardianInvitationAlreadyActive(ValueError):
    """An unexpired invitation already exists for the selected declaration."""


class GuardianInvitationDeliveryError(ValueError):
    """Email setup or SMTP delivery failed; a newly issued ticket was revoked."""


@dataclass
class GuardianInvitationResult:
    """Safe result metadata; no bearer credential is returned to the caller."""

    ticket_id: UUID
    recipient_email: str
    delivery_status: str = "scheduled"
    delivery_error: str = ""


def _require_admin(actor) -> None:
    if not getattr(actor, "is_active", False) or not is_admin(actor):
        raise PermissionDenied


def _assert_commit_boundary() -> None:
    if connection.in_atomic_block:
        raise RuntimeError("Guardian invitation delivery must start outside an enclosing database transaction.")


def _trusted_origin() -> str:
    origin = str(getattr(settings, "ACCOUNT_RECOVERY_PUBLIC_ORIGIN", "")).strip().rstrip("/")
    parts = urlsplit(origin)
    if (
        not origin
        or parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.path
        or parts.query
        or parts.fragment
    ):
        raise GuardianInvitationDeliveryError("Die vertrauenswürdige öffentliche Adresse ist nicht konfiguriert.")
    if parts.scheme != "https" and parts.hostname != "localhost":
        raise GuardianInvitationDeliveryError(
            "Die vertrauenswürdige öffentliche Adresse ist nicht sicher konfiguriert."
        )
    try:
        port = parts.port
    except ValueError as error:
        raise GuardianInvitationDeliveryError("Die vertrauenswürdige öffentliche Adresse ist ungültig.") from error
    if port is not None and not 1 <= port <= 65535:
        raise GuardianInvitationDeliveryError("Die vertrauenswürdige öffentliche Adresse ist ungültig.")
    return origin


def _load_admin_scope(*, actor, camp_id: int, contact_id: int, definition_id: int):
    _require_admin(actor)
    try:
        camp = Camp.objects.select_for_update().get(pk=camp_id)
    except Camp.DoesNotExist as error:
        raise PermissionDenied from error
    contact = (
        ConsentGuardianContact.objects.select_for_update(of=("self",))
        .select_related("profile__participant", "profile__family_member__guardian")
        .filter(pk=contact_id)
        .filter(Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp))
        .first()
    )
    if contact is None:
        raise PermissionDenied
    try:
        definition = CampConsentDefinitionVersion.objects.select_for_update().get(pk=definition_id, camp=camp)
    except CampConsentDefinitionVersion.DoesNotExist as error:
        raise PermissionDenied from error
    if not feature_enabled(camp, "consent"):
        raise PermissionDenied
    return camp, contact, definition


def _cooldown_policy() -> tuple[int, int, int]:
    maximum = max(
        1,
        int(getattr(settings, "CONSENT_GUARDIAN_MAX_INVITATIONS_PER_WINDOW", DEFAULT_MAX_INVITATIONS_PER_WINDOW)),
    )
    window = max(
        1,
        int(getattr(settings, "CONSENT_GUARDIAN_INVITATION_WINDOW_SECONDS", DEFAULT_INVITATION_WINDOW_SECONDS)),
    )
    cooldown = max(
        1,
        int(getattr(settings, "CONSENT_GUARDIAN_RESEND_COOLDOWN_SECONDS", DEFAULT_RESEND_COOLDOWN_SECONDS)),
    )
    return maximum, window, cooldown


def _check_throttle(contact: ConsentGuardianContact, definition: CampConsentDefinitionVersion, now: datetime) -> None:
    maximum, window_seconds, cooldown_seconds = _cooldown_policy()
    candidates = ConsentGuardianInvite.objects.filter(
        contact=contact,
        definition__camp_id=definition.camp_id,
        definition__key=definition.key,
        created_at__gte=now - timedelta(seconds=window_seconds),
    ).order_by("-created_at", "-pk")
    latest = candidates.first()
    if candidates.count() >= maximum or (
        latest is not None and latest.created_at > now - timedelta(seconds=cooldown_seconds)
    ):
        raise GuardianInvitationRateLimited("Für diesen Kontakt wurde kürzlich bereits eine Einladung ausgelöst.")


def _message_body(*, origin: str, issued: IssuedGuardianAccess) -> str:
    link_path = reverse(
        "consent-guardian-link",
        kwargs={"ticket_id": issued.ticket_id, "token": issued.link_token},
    )
    code_path = reverse("consent-guardian-code")
    link_url = f"{origin}{link_path}"
    code_url = f"{origin}{code_path}"
    return (
        "Du erhältst Zugang zu einer angeforderten Erklärung.\n\n"
        f"Einmal-Link: {link_url}\n\n"
        f"Alternativ kannst du {code_url} öffnen.\n"
        f"Einladungskennung: {issued.ticket_id}\n"
        f"Einmalcode: {issued.email_code}\n\n"
        "Der Zugang gilt nur für diese Erklärung und läuft zeitlich begrenzt ab."
    )


def _ticket_is_deliverable(ticket_id: UUID, recipient_email: str) -> bool:
    ticket = (
        ConsentGuardianInvite.objects.select_related(
            "contact__profile__participant",
            "contact__profile__family_member__guardian",
            "definition__camp",
        )
        .filter(
            pk=ticket_id,
            consumed_at__isnull=True,
            revoked_at__isnull=True,
            invalidated_at__isnull=True,
        )
        .first()
    )
    if ticket is None or ticket.expires_at <= timezone.now():
        return False
    contact = ticket.contact
    definition = ticket.definition
    try:
        camp_id = _validate_scope(contact, definition, definition.camp)
    except ValidationError:
        return False
    return (
        contact.email.strip().casefold() == recipient_email
        and feature_enabled(definition.camp, "consent")
        and camp_id == definition.camp_id
    )


def _log_redacted_delivery_error(ticket_id: UUID, error: Exception) -> None:
    """Log the stack location and error type without transport text or credentials."""
    safe_error = GuardianInvitationDeliveryError("Guardian invitation email delivery failed")
    logger.error(
        "Guardian invitation email delivery failed",
        extra={"guardian_invite_id": str(ticket_id), "error_type": type(error).__name__},
        exc_info=(type(safe_error), safe_error, error.__traceback__),
    )


def _send_invitation(
    *,
    actor,
    camp_id: int,
    contact_id: int,
    definition_id: int,
    now: datetime | None,
    allow_active: bool,
) -> GuardianInvitationResult:
    _require_admin(actor)
    _assert_commit_boundary()
    current = now or timezone.now()
    if not timezone.is_aware(current):
        raise ValueError("Guardian invitation timestamps must be timezone-aware.")
    origin = _trusted_origin()
    configuration = EmailConfiguration.load()
    if not is_email_configuration_usable(configuration):
        raise GuardianInvitationDeliveryError("Der E-Mail-Versand ist nicht verfügbar.")

    with transaction.atomic():
        camp, contact, definition = _load_admin_scope(
            actor=actor,
            camp_id=camp_id,
            contact_id=contact_id,
            definition_id=definition_id,
        )
        if contact.status != ConsentGuardianContact.Status.VERIFIED:
            raise PermissionDenied
        try:
            recipient_email = normalize_recipient_email(contact.email)
        except ValueError as error:
            raise GuardianInvitationDeliveryError(
                "Für diesen Kontakt ist keine gültige E-Mail-Adresse hinterlegt."
            ) from error
        _validate_scope(contact, definition, camp)
        _check_throttle(contact, definition, current)
        active = ConsentGuardianInvite.objects.filter(
            contact=contact,
            definition__camp_id=camp.pk,
            definition__key=definition.key,
            consumed_at__isnull=True,
            revoked_at__isnull=True,
            invalidated_at__isnull=True,
            expires_at__gt=current,
        ).exists()
        if active and not allow_active:
            raise GuardianInvitationAlreadyActive("Für diese Erklärung gibt es bereits eine aktive Einladung.")

        ttl_seconds = max(
            1,
            int(
                getattr(
                    settings,
                    "CONSENT_GUARDIAN_ACCESS_TIMEOUT_SECONDS",
                    settings.ACCOUNT_RECOVERY_TIMEOUT_SECONDS,
                )
            ),
        )
        issued = issue_guardian_access(
            contact,
            definition,
            expires_at=current + timedelta(seconds=ttl_seconds),
            now=current,
        )
        body = _message_body(origin=origin, issued=issued)
        result = GuardianInvitationResult(ticket_id=issued.ticket_id, recipient_email=recipient_email)

        def deliver_after_commit() -> None:
            try:
                if not _ticket_is_deliverable(issued.ticket_id, recipient_email):
                    raise GuardianInvitationDeliveryError("Die Einladung ist nicht mehr aktuell.")
                fresh_configuration = EmailConfiguration.load()
                if not is_email_configuration_usable(fresh_configuration):
                    raise GuardianInvitationDeliveryError("Der E-Mail-Versand ist nicht verfügbar.")
                message = EmailMultiAlternatives(
                    subject="Zugang zu einer angeforderten Erklärung",
                    body=body,
                    from_email=formataddr((fresh_configuration.from_name, fresh_configuration.from_email)),
                    to=[recipient_email],
                    reply_to=[fresh_configuration.reply_to] if fresh_configuration.reply_to else None,
                    connection=_smtp_connection(fresh_configuration),
                )
                message.attach_alternative(_html_body(body), "text/html")
                _check_recipient(recipient_email)
                if message.send(fail_silently=False) != 1:
                    raise GuardianInvitationDeliveryError("Der E-Mail-Dienst hat die Nachricht nicht angenommen.")
                ConsentGuardianInvite.objects.filter(pk=issued.ticket_id).update(delivered_at=timezone.now())
            except Exception as error:
                revoke_guardian_access(issued.ticket_id)
                _log_redacted_delivery_error(issued.ticket_id, error)
                result.delivery_status = "failed"
                result.delivery_error = "Die E-Mail konnte nicht zugestellt werden; der neue Zugang wurde widerrufen."
            else:
                result.delivery_status = "sent"

        transaction.on_commit(deliver_after_commit)

    if result.delivery_status == "failed":
        raise GuardianInvitationDeliveryError("Die Einladung wurde nicht versendet; ihr Zugang wurde widerrufen.")
    return result


def send_guardian_invitation(
    *, actor, camp_id: int, contact_id: int, definition_id: int, now: datetime | None = None
) -> GuardianInvitationResult:
    """Send a first invitation only when no unexpired ticket is active."""
    return _send_invitation(
        actor=actor,
        camp_id=camp_id,
        contact_id=contact_id,
        definition_id=definition_id,
        now=now,
        allow_active=False,
    )


def renew_guardian_invitation(
    *, actor, camp_id: int, contact_id: int, definition_id: int, now: datetime | None = None
) -> GuardianInvitationResult:
    """Reissue a ticket after cooldown, invalidating any earlier unused version."""
    return _send_invitation(
        actor=actor,
        camp_id=camp_id,
        contact_id=contact_id,
        definition_id=definition_id,
        now=now,
        allow_active=True,
    )


def revoke_guardian_invitation(*, actor, camp_id: int, ticket_id: UUID, now: datetime | None = None) -> bool:
    """Invalidate an unused or consumed ticket grant; available if the feature is off."""
    _require_admin(actor)
    current = now or timezone.now()
    with transaction.atomic():
        try:
            camp = Camp.objects.select_for_update().get(pk=camp_id)
        except Camp.DoesNotExist as error:
            raise PermissionDenied from error
        camp_scope = Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp)
        initial = (
            ConsentGuardianInvite.objects.filter(pk=ticket_id)
            .filter(
                Q(contact__profile__participant__camp=camp) | Q(contact__profile__family_member__guardian__camp=camp)
            )
            .values("contact_id")
            .first()
        )
        if initial is None:
            raise PermissionDenied
        contact = (
            ConsentGuardianContact.objects.select_for_update(of=("self",))
            .filter(pk=initial["contact_id"])
            .filter(camp_scope)
            .first()
        )
        if contact is None:
            raise PermissionDenied
        ticket = (
            ConsentGuardianInvite.objects.select_for_update(of=("self",)).filter(pk=ticket_id, contact=contact).first()
        )
        if ticket is None:
            raise PermissionDenied
        active = ticket.invalidated_at is None
        if active:
            ticket.invalidated_at = current
            update_fields = ["invalidated_at"]
            if ticket.consumed_at is None and ticket.revoked_at is None:
                ticket.revoked_at = current
                update_fields.append("revoked_at")
            ticket.save(update_fields=update_fields)
    return active
