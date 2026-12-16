"""Contract tests for the private guardian-access lifecycle service."""

import importlib
import importlib.util
import re
from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
)
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory


def _service():
    service_spec = importlib.util.find_spec("billing.consent_guardian_access")
    assert service_spec is not None, "guardian one-time ticket lifecycle service is not implemented"
    return importlib.import_module("billing.consent_guardian_access")


def _verified_guardian_scope(*, target_group=CampConsentDefinitionVersion.TargetGroup.ALL, birth_date=None):
    now = timezone.now()
    participant = ParticipantFactory(camp=CampFactory(name=f"Guardian access {uuid4().hex}"))
    participant.birth_date = birth_date
    participant.camp.starts_on = date(2025, 7, 1)
    participant.camp.save(update_fields=["starts_on"])
    participant.save(update_fields=["birth_date"])
    profile = ConsentProfile.objects.create(participant=participant)
    admin = SuperUserFactory()
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Alex Beispiel",
        email="alex@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Prüfung im Test",
        verified_by=admin,
        verified_at=now,
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        key="guardian-permission",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Erklärung der Vertretung",
        text="Synthetische Testdefinition.",
        target_group=target_group,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    return now, participant, contact, definition


@pytest.mark.django_db
def test_issue_stores_only_scoped_digests_and_link_or_code_consumes_same_ticket():
    service = _service()
    now, _participant, contact, definition = _verified_guardian_scope()

    issued = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)

    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", issued.link_token)
    assert issued.email_code.isascii() and issued.email_code.isdecimal() and len(issued.email_code) == 8
    assert ticket.link_digest != issued.link_token
    assert ticket.code_digest != issued.email_code
    assert issued.link_token not in repr(ticket)
    grant = service.consume_guardian_access(ticket.pk, "link", issued.link_token, now=now + timedelta(seconds=1))
    assert grant.contact_id == contact.pk
    assert grant.definition_id == definition.pk
    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(ticket.pk, "code", issued.email_code, now=now + timedelta(seconds=2))
    ticket.refresh_from_db()
    assert ticket.consumed_at is not None


@pytest.mark.django_db
def test_invalid_code_attempts_are_bounded_and_lock_ticket():
    service = _service()
    now, _participant, contact, definition = _verified_guardian_scope()
    issued = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)

    wrong_code = "00000000" if issued.email_code != "00000000" else "00000001"
    for attempt in range(ConsentGuardianInvite.MAX_FAILED_ATTEMPTS):
        with pytest.raises(service.InvalidGuardianAccess):
            service.consume_guardian_access(issued.ticket_id, "code", wrong_code, now=now + timedelta(seconds=attempt))

    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    assert ticket.failed_attempts == ConsentGuardianInvite.MAX_FAILED_ATTEMPTS
    assert ticket.revoked_at is not None
    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(issued.ticket_id, "code", issued.email_code, now=now + timedelta(seconds=10))


@pytest.mark.django_db
def test_expired_ticket_cannot_be_consumed():
    service = _service()
    now, _participant, contact, definition = _verified_guardian_scope()
    issued = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(seconds=1), now=now)

    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(issued.ticket_id, "code", issued.email_code, now=now + timedelta(seconds=2))
    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    assert ticket.consumed_at is None
    assert ticket.revoked_at is not None


@pytest.mark.django_db
def test_reissue_revokes_prior_ticket_and_new_published_version_invalidates_old_ticket():
    service = _service()
    now, participant, contact, definition = _verified_guardian_scope()
    first = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)
    second = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)
    old = ConsentGuardianInvite.objects.get(pk=first.ticket_id)
    assert old.revoked_at is not None

    newer_definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        key=definition.key,
        version=2,
        kind=definition.kind,
        title="Erklärung der Vertretung, neue Fassung",
        text="Neue synthetische Fassung.",
        declarant_role=definition.DeclarantRole.GUARDIAN,
    )
    newer_definition.publish()
    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(second.ticket_id, "link", second.link_token, now=now + timedelta(seconds=1))
    ticket = ConsentGuardianInvite.objects.get(pk=second.ticket_id)
    assert ticket.revoked_at is not None


@pytest.mark.django_db
def test_unverified_contact_cannot_receive_a_ticket():
    service = _service()
    now, participant, contact, definition = _verified_guardian_scope()
    contact.status = ConsentGuardianContact.Status.PENDING
    contact.verification_basis = ""
    contact.verified_at = None
    contact.verified_by = None
    contact.save()

    with pytest.raises(ValidationError):
        service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)
    assert ConsentGuardianInvite.objects.count() == 0


@pytest.mark.django_db
def test_minor_target_requires_known_minor_age_at_camp_start_and_rechecks_before_consume():
    service = _service()
    now, participant, contact, definition = _verified_guardian_scope(
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        birth_date=date(2010, 7, 2),
    )
    issued = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)

    participant.birth_date = date(2000, 1, 1)
    participant.save(update_fields=["birth_date"])
    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(issued.ticket_id, "link", issued.link_token, now=now + timedelta(seconds=1))
    assert ConsentGuardianInvite.objects.get(pk=issued.ticket_id).revoked_at is not None

    adult_now, _adult, adult_contact, adult_definition = _verified_guardian_scope(
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        birth_date=date(2000, 1, 1),
    )
    with pytest.raises(ValidationError):
        service.issue_guardian_access(
            adult_contact,
            adult_definition,
            expires_at=adult_now + timedelta(minutes=10),
            now=adult_now,
        )

    unknown_now, _unknown, unknown_contact, unknown_definition = _verified_guardian_scope(
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
    )
    with pytest.raises(ValidationError):
        service.issue_guardian_access(
            unknown_contact,
            unknown_definition,
            expires_at=unknown_now + timedelta(minutes=10),
            now=unknown_now,
        )


@pytest.mark.django_db
def test_ticket_can_be_revoked_before_use():
    service = _service()
    now, _participant, contact, definition = _verified_guardian_scope()
    issued = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)

    service.revoke_guardian_access(issued.ticket_id, now=now + timedelta(seconds=1))

    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    assert ticket.revoked_at is not None
    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(issued.ticket_id, "link", issued.link_token, now=now + timedelta(seconds=2))


@pytest.mark.django_db
def test_oversized_secret_is_rejected_before_digest(monkeypatch):
    service = _service()
    now, _participant, contact, definition = _verified_guardian_scope()
    issued = service.issue_guardian_access(contact, definition, expires_at=now + timedelta(minutes=10), now=now)
    digest_calls = []

    def record_digest(*args):
        digest_calls.append(args)
        return "0" * 64

    monkeypatch.setattr(service, "_digest", record_digest)
    with pytest.raises(service.InvalidGuardianAccess):
        service.consume_guardian_access(issued.ticket_id, "link", "x" * 1_000_000, now=now + timedelta(seconds=1))

    assert digest_calls == []
    assert ConsentGuardianInvite.objects.get(pk=issued.ticket_id).failed_attempts == 1
