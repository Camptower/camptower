"""Tests for explicitly requested, metadata-only missing-consent reminders."""

import importlib
import importlib.util
from datetime import date
from io import StringIO
from uuid import uuid4

import pytest
from django.core import mail
from django.core.mail import get_connection
from django.core.management import call_command
from django.utils import timezone

from billing.consent_guardian_access import issue_guardian_access
from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    ConsentReminderDelivery,
    ConsentSubmission,
    EmailConfiguration,
)
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory


def _service():
    spec = importlib.util.find_spec("billing.consent_reminders")
    assert spec is not None, "consent reminder service is not implemented"
    return importlib.import_module("billing.consent_reminders")


def _reminder_fixture(*, now):
    camp = CampFactory(starts_on=date(2026, 8, 1))
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    participant = ParticipantFactory(camp=camp, birth_date=date(2010, 4, 5))
    profile = ConsentProfile.objects.create(participant=participant)
    admin = SuperUserFactory()
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic guardian",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetic review",
        verified_by=admin,
        verified_at=now,
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-required",
        version=1,
        kind="declaration",
        title="Synthetic declaration",
        text="Synthetic only",
        target_group="minors",
        declarant_role="guardian",
        required=True,
    )
    definition.publish()
    invite = issue_guardian_access(contact, definition, expires_at=now.replace(year=now.year + 1), now=now)
    return camp, profile, contact, definition, invite


@pytest.mark.django_db
def test_manual_camp_reminder_targets_missing_first_submission(monkeypatch, settings):
    service = _service()
    assert hasattr(service, "send_missing_consent_reminders")
    now = timezone.now()
    camp = CampFactory(name=f"Reminder {uuid4().hex}")
    camp.starts_on = date(2026, 8, 1)
    camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    participant = ParticipantFactory(camp=camp, birth_date=date(2010, 4, 5))
    profile = ConsentProfile.objects.create(participant=participant)
    admin = SuperUserFactory()
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic guardian",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetic review",
        verified_by=admin,
        verified_at=now,
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-required",
        version=1,
        kind="declaration",
        title="Synthetic declaration",
        text="Synthetic only",
        target_group="minors",
        declarant_role="guardian",
        required=True,
    )
    definition.publish()
    invite = issue_guardian_access(contact, definition, expires_at=now.replace(year=now.year + 1), now=now)
    ConsentGuardianInvite.objects.filter(pk=invite.ticket_id).update(delivered_at=now)
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "camp@example.test"
    configuration.set_password("test-only-password")
    configuration.save()
    monkeypatch.setattr(
        "billing.consent_reminders._smtp_connection",
        lambda _cfg: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    output = StringIO()
    call_command("send_consent_reminders", "--camp-id", str(camp.pk), stdout=output)

    assert "sent=1, skipped=0, failed=0" in output.getvalue()
    assert len(mail.outbox) == 1

    assert mail.outbox[0].to == [contact.email]
    assert "guardian/access" not in mail.outbox[0].body
    assert participant.full_name not in mail.outbox[0].body
    assert camp.name not in mail.outbox[0].body
    assert not ConsentGuardianInvite.objects.get(pk=invite.ticket_id).consumed_at
    assert service.send_missing_consent_reminders(camp_id=camp.pk, now=now).sent == 0

    changed_participant = ParticipantFactory(camp=camp, birth_date=date(2011, 4, 5))
    changed_profile = ConsentProfile.objects.create(participant=changed_participant)
    changed_contact = ConsentGuardianContact.objects.create(
        profile=changed_profile,
        name="Synthetic second guardian",
        email="old-address@example.test",
        status="verified",
        verification_basis="Synthetic review",
        verified_by=admin,
        verified_at=now,
    )
    changed_invite = issue_guardian_access(
        changed_contact, definition, expires_at=now.replace(year=now.year + 1), now=now
    )
    ConsentGuardianInvite.objects.filter(pk=changed_invite.ticket_id).update(delivered_at=now)
    changed_contact.email = "new-address@example.test"
    changed_contact.save(update_fields=["email"])

    monkeypatch.setattr(service, "MAX_CANDIDATES", 1)
    first_page = service.send_missing_consent_reminders(camp_id=camp.pk, now=now)
    assert first_page.next_cursor is not None
    result = service.send_missing_consent_reminders(camp_id=camp.pk, after_invite_id=first_page.next_cursor, now=now)

    assert result.sent == 0
    assert result.next_cursor is None
    assert len(mail.outbox) == 1
    assert "old-address@example.test" not in mail.outbox[0].body
    assert "new-address@example.test" not in mail.outbox[0].body
    assert ConsentGuardianInvite.objects.get(pk=changed_invite.ticket_id).recipient_digest

    monkeypatch.setattr(service, "MAX_CANDIDATES", 500)
    duplicate_participant = ParticipantFactory(camp=camp, birth_date=date(2012, 4, 5))
    duplicate_profile = ConsentProfile.objects.create(participant=duplicate_participant)
    duplicate_contact = ConsentGuardianContact.objects.create(
        profile=duplicate_profile,
        name="Synthetic duplicate guardian",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetic review",
        verified_by=admin,
        verified_at=now,
    )
    duplicate_invite = issue_guardian_access(
        duplicate_contact, definition, expires_at=now.replace(year=now.year + 1), now=now
    )
    ConsentGuardianInvite.objects.filter(pk=duplicate_invite.ticket_id).update(delivered_at=now)

    result = service.send_missing_consent_reminders(camp_id=camp.pk, now=now)

    assert result.sent == 0
    assert len(mail.outbox) == 1


@pytest.mark.django_db
@pytest.mark.parametrize("terminal_state", ["revoked", "undelivered"])
def test_revoked_or_undelivered_invite_is_not_claimed(terminal_state):
    service = _service()
    now = timezone.now()
    camp, _profile, _contact, _definition, invite = _reminder_fixture(now=now)
    updates = {"revoked_at": now} if terminal_state == "revoked" else {}
    if terminal_state != "undelivered":
        updates["delivered_at"] = now
    if updates:
        ConsentGuardianInvite.objects.filter(pk=invite.ticket_id).update(**updates)

    result = service.send_missing_consent_reminders(camp_id=camp.pk, now=now)

    assert result.sent == 0
    assert not ConsentReminderDelivery.objects.exists()
    assert not mail.outbox


@pytest.mark.django_db
@pytest.mark.parametrize("submission_status", ["submitted", "approved"])
def test_current_guardian_submission_means_no_reminder_claim(submission_status):
    service = _service()
    now = timezone.now()
    camp, profile, contact, definition, invite = _reminder_fixture(now=now)
    ConsentGuardianInvite.objects.filter(pk=invite.ticket_id).update(delivered_at=now)
    ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        guardian_contact=contact,
        status=submission_status,
        reviewed_at=now if submission_status == "approved" else None,
    )

    result = service.send_missing_consent_reminders(camp_id=camp.pk, now=now)

    assert result.sent == 0
    assert not ConsentReminderDelivery.objects.exists()
    assert not mail.outbox


@pytest.mark.django_db
def test_reminder_run_for_another_camp_does_not_claim_invite():
    service = _service()
    now = timezone.now()
    _camp, _profile, _contact, _definition, invite = _reminder_fixture(now=now)

    other_camp = CampFactory(name=f"Other {uuid4().hex}")
    result = service.send_missing_consent_reminders(camp_id=other_camp.pk, now=now)

    assert result.sent == 0
    assert not ConsentReminderDelivery.objects.exists()
    assert not mail.outbox
    assert ConsentGuardianInvite.objects.get(pk=invite.ticket_id).delivered_at is None
