"""Issue and consume tightly scoped guardian access credentials.

This module deliberately has no URL, mail-delivery, or Django-login integration.
It supplies the database lifecycle needed by a later parent portal.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .consent_email_binding import consent_recipient_digest
from .models import Camp, CampConsentDefinitionVersion, ConsentGuardianContact, ConsentGuardianInvite

CredentialKind = Literal["link", "code"]


class InvalidGuardianAccess(Exception):
    """The invitation cannot be used; details are intentionally not disclosed."""


@dataclass(frozen=True)
class IssuedGuardianAccess:
    """One-time plaintext credentials returned once to a future delivery boundary."""

    ticket_id: UUID
    link_token: str = field(repr=False)
    email_code: str = field(repr=False)


@dataclass(frozen=True)
class GuardianAccessGrant:
    """The exact child, camp, contact, and definition authorized by a ticket."""

    camp_id: int
    profile_id: int
    contact_id: int
    definition_id: int
    definition_key: str
    definition_version: int


def _profile_camp_id(contact: ConsentGuardianContact) -> int:
    profile = contact.profile
    if profile.participant_id is not None:
        participant = profile.participant
        if participant is not None:
            return participant.camp_id
    if profile.family_member_id is not None:
        family_member = profile.family_member
        if family_member is not None and family_member.guardian_id:
            return family_member.guardian.camp_id
    raise ValidationError("Für die Vertretung ist keine Teilnehmendenidentität hinterlegt.")


def _validate_scope(
    contact: ConsentGuardianContact,
    definition: CampConsentDefinitionVersion,
    camp: Camp | None = None,
) -> int:
    if (
        contact.status != ConsentGuardianContact.Status.VERIFIED
        or contact.verified_at is None
        or contact.verified_by_id is None
        or not contact.verification_basis.strip()
    ):
        raise ValidationError({"contact": "Nur ausdrücklich geprüfte Vertretungen dürfen eingeladen werden."})
    if (
        definition.kind != CampConsentDefinitionVersion.Kind.DECLARATION
        or definition.declarant_role != CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        or definition.status != CampConsentDefinitionVersion.Status.PUBLISHED
    ):
        raise ValidationError({"definition": "Es ist eine veröffentlichte Vertretungserklärung erforderlich."})
    camp_id = _profile_camp_id(contact)
    if camp_id != definition.camp_id:
        raise ValidationError({"definition": "Kontakt und Erklärung müssen zum selben Camp gehören."})
    camp_record = camp or Camp.objects.get(pk=camp_id)
    if definition.target_group == CampConsentDefinitionVersion.TargetGroup.MINORS:
        profile = contact.profile
        try:
            if camp_record.starts_on is None:
                age = None
            elif profile.participant_id is not None:
                participant = profile.participant
                age = participant.age_on(camp_record.starts_on) if participant is not None else None
            elif profile.family_member_id is not None:
                family_member = profile.family_member
                age = family_member.age_on(camp_record.starts_on) if family_member is not None else None
            else:
                age = None
        except ValidationError:
            age = None
        if age is None or age >= 18:
            raise ValidationError(
                {"definition": "Das Alter ist ungeklärt oder die Person fällt nicht in diese Fassung."}
            )
    latest_id = (
        CampConsentDefinitionVersion.objects.filter(
            camp_id=camp_id,
            key=definition.key,
            status=CampConsentDefinitionVersion.Status.PUBLISHED,
        )
        .order_by("-version")
        .values_list("pk", flat=True)
        .first()
    )
    if latest_id != definition.pk:
        raise ValidationError({"definition": "Nur die aktuell veröffentlichte Fassung kann angefordert werden."})
    return camp_id


def _scope_value(ticket: ConsentGuardianInvite, camp_id: int, profile_id: int, kind: CredentialKind) -> str:
    return ":".join(
        (
            "v1",
            str(ticket.pk),
            str(camp_id),
            str(profile_id),
            str(ticket.contact_id),
            str(ticket.definition_id),
            kind,
        )
    )


def _digest(ticket: ConsentGuardianInvite, camp_id: int, profile_id: int, kind: CredentialKind, secret: str) -> str:
    value = f"{_scope_value(ticket, camp_id, profile_id, kind)}:{secret}"
    return salted_hmac(f"billing.guardian-access.{kind}.v1", value, algorithm="sha256").hexdigest()


def _secret_has_expected_format(kind: str, secret: object) -> bool:
    if not isinstance(secret, str):
        return False
    if kind == "link":
        return (
            len(secret) == 43
            and secret.isascii()
            and all(character.isalnum() or character in "_-" for character in secret)
        )
    if kind == "code":
        return len(secret) == 8 and secret.isascii() and secret.isdigit()
    return False


def _aware_now(now: datetime | None) -> datetime:
    current = now or timezone.now()
    if not timezone.is_aware(current):
        raise ValueError("Guardian ticket timestamps must be timezone-aware.")
    return current


def guardian_link_is_valid(ticket_id: UUID, token: object, *, now: datetime | None = None) -> bool:
    """Return whether a link credential currently identifies a usable guardian ticket."""
    if not isinstance(token, str) or not _secret_has_expected_format("link", token):
        return False
    current = _aware_now(now)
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
            expires_at__gt=current,
            failed_attempts__lt=ConsentGuardianInvite.MAX_FAILED_ATTEMPTS,
        )
        .first()
    )
    if ticket is None:
        return False
    try:
        camp_id = _validate_scope(ticket.contact, ticket.definition, ticket.definition.camp)
    except ValidationError:
        return False
    candidate = _digest(ticket, camp_id, ticket.contact.profile_id, "link", token)
    return secrets.compare_digest(candidate, ticket.link_digest)


def issue_guardian_access(
    contact: ConsentGuardianContact,
    definition: CampConsentDefinitionVersion,
    *,
    expires_at: datetime,
    now: datetime | None = None,
) -> IssuedGuardianAccess:
    """Create a fresh link/code pair for one verified contact and published definition.

    The caller chooses the expiry according to operator policy. Previous unused
    invitations for the same contact and definition key are invalidated atomically.
    The caller receives the secrets once; only keyed, purpose-bound digests persist.
    """
    current = _aware_now(now)
    if not timezone.is_aware(expires_at) or expires_at <= current:
        raise ValidationError({"expires_at": "Der Zugang muss ein Ablaufdatum in der Zukunft haben."})

    try:
        initial = ConsentGuardianContact.objects.select_related(
            "profile__participant", "profile__family_member__guardian"
        ).get(pk=contact.pk)
        initial_camp_id = _profile_camp_id(initial)
    except (ConsentGuardianContact.DoesNotExist, ValidationError) as exc:
        raise ValidationError({"contact": "Die Vertretungszuordnung ist nicht verfügbar."}) from exc

    with transaction.atomic():
        camp = Camp.objects.select_for_update().get(pk=initial_camp_id)
        locked_contact = (
            ConsentGuardianContact.objects.select_for_update(of=("self",))
            .select_related("profile__participant", "profile__family_member__guardian")
            .get(pk=contact.pk)
        )
        locked_definition = CampConsentDefinitionVersion.objects.select_for_update().get(pk=definition.pk)
        camp_id = _validate_scope(locked_contact, locked_definition, camp)
        if not locked_contact.email.strip():
            raise ValidationError(
                {"contact": "Für einen Einmalzugang ist eine bestätigte E-Mail-Adresse erforderlich."}
            )

        ConsentGuardianInvite.objects.select_for_update().filter(
            contact=locked_contact,
            definition__camp_id=camp_id,
            definition__key=locked_definition.key,
            consumed_at__isnull=True,
            revoked_at__isnull=True,
            invalidated_at__isnull=True,
        ).update(revoked_at=current)

        ticket = ConsentGuardianInvite(contact=locked_contact, definition=locked_definition, expires_at=expires_at)
        link_token = secrets.token_urlsafe(32)
        email_code = f"{secrets.randbelow(100_000_000):08d}"
        profile_id = locked_contact.profile_id
        ticket.link_digest = _digest(ticket, camp_id, profile_id, "link", link_token)
        ticket.code_digest = _digest(ticket, camp_id, profile_id, "code", email_code)
        ticket.recipient_digest = consent_recipient_digest(locked_contact.email)
        ticket.full_clean()
        ticket.save(force_insert=True)

    return IssuedGuardianAccess(ticket_id=ticket.pk, link_token=link_token, email_code=email_code)


def _load_locked_ticket(
    ticket_id: UUID,
) -> tuple[Camp, ConsentGuardianContact, CampConsentDefinitionVersion, ConsentGuardianInvite]:
    try:
        initial = ConsentGuardianInvite.objects.select_related(
            "contact__profile__participant", "contact__profile__family_member__guardian", "definition"
        ).get(pk=ticket_id)
        camp_id = _profile_camp_id(initial.contact)
        if camp_id != initial.definition.camp_id:
            raise InvalidGuardianAccess
        camp = Camp.objects.select_for_update().get(pk=camp_id)
        contact = ConsentGuardianContact.objects.select_for_update().get(pk=initial.contact_id)
        definition = CampConsentDefinitionVersion.objects.select_for_update().get(pk=initial.definition_id)
        ticket = ConsentGuardianInvite.objects.select_for_update().get(pk=ticket_id)
    except (
        ConsentGuardianInvite.DoesNotExist,
        ConsentGuardianContact.DoesNotExist,
        CampConsentDefinitionVersion.DoesNotExist,
        Camp.DoesNotExist,
        ValidationError,
        ValueError,
        TypeError,
    ) as exc:
        raise InvalidGuardianAccess from exc
    return camp, contact, definition, ticket


def consume_guardian_access(
    ticket_id: UUID,
    credential_kind: str,
    secret: str,
    *,
    now: datetime | None = None,
) -> GuardianAccessGrant:
    """Atomically exchange either credential for the same single-use scoped grant.

    Invalid credentials increment a bounded attempt counter. The error is raised
    only after the transaction commits that counter, so failed attempts persist.
    """
    current = _aware_now(now)
    failure = False
    grant: GuardianAccessGrant | None = None
    try:
        with transaction.atomic():
            camp, contact, definition, ticket = _load_locked_ticket(ticket_id)
            if ticket.consumed_at is not None or ticket.revoked_at is not None or ticket.invalidated_at is not None:
                failure = True
            elif ticket.failed_attempts >= ConsentGuardianInvite.MAX_FAILED_ATTEMPTS:
                ticket.revoked_at = current
                ticket.save(update_fields=["revoked_at"])
                failure = True
            elif ticket.expires_at <= current:
                ticket.revoked_at = current
                ticket.save(update_fields=["revoked_at"])
                failure = True
            else:
                try:
                    camp_id = _validate_scope(contact, definition, camp)
                except ValidationError:
                    ticket.revoked_at = current
                    ticket.save(update_fields=["revoked_at"])
                    failure = True
                else:
                    valid_kind = credential_kind in {"link", "code"}
                    kind: CredentialKind = "link" if credential_kind == "link" else "code"
                    secret_format_valid = valid_kind and _secret_has_expected_format(kind, secret)
                    matches = False
                    if secret_format_valid:
                        candidate = _digest(ticket, camp_id, contact.profile_id, kind, secret)
                        expected = ticket.link_digest if kind == "link" else ticket.code_digest
                        matches = secrets.compare_digest(candidate, expected)
                    if not matches:
                        ticket.failed_attempts += 1
                        if ticket.failed_attempts >= ConsentGuardianInvite.MAX_FAILED_ATTEMPTS:
                            ticket.revoked_at = current
                        ticket.save(update_fields=["failed_attempts", "revoked_at"])
                        failure = True
                    else:
                        ticket.consumed_at = current
                        ticket.save(update_fields=["consumed_at"])
                        grant = GuardianAccessGrant(
                            camp_id=camp_id,
                            profile_id=contact.profile_id,
                            contact_id=contact.pk,
                            definition_id=definition.pk,
                            definition_key=definition.key,
                            definition_version=definition.version,
                        )
    except InvalidGuardianAccess:
        failure = True
    if failure or grant is None:
        raise InvalidGuardianAccess("Der Zugang ist ungültig oder nicht mehr verfügbar.")
    return grant


def revoke_guardian_access(ticket_id: UUID, *, now: datetime | None = None) -> None:
    """Invalidate a ticket and any portal grant, including already consumed grants."""
    current = _aware_now(now)
    try:
        with transaction.atomic():
            _camp, _contact, _definition, ticket = _load_locked_ticket(ticket_id)
            if ticket.invalidated_at is None:
                ticket.invalidated_at = current
                update_fields = ["invalidated_at"]
                if ticket.consumed_at is None and ticket.revoked_at is None:
                    ticket.revoked_at = current
                    update_fields.append("revoked_at")
                ticket.save(update_fields=update_fields)
    except InvalidGuardianAccess:
        return
