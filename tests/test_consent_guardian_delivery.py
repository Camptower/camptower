"""Test explicit, bounded guardian invitation delivery without external mail."""

import importlib
import importlib.util
import re
import smtplib
from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.core.mail import get_connection
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
)
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory, UserFactory


def _service():
    spec = importlib.util.find_spec("billing.consent_guardian_delivery")
    assert spec is not None, "guardian invitation delivery service is not implemented"
    return importlib.import_module("billing.consent_guardian_delivery")


def _ready_invitation_scope():
    now = timezone.now()
    camp = CampFactory(name=f"Guardian delivery {uuid4().hex}")
    camp.starts_on = date(2025, 7, 1)
    camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.update_or_create(
        camp=camp,
        feature_id="consent",
        defaults={"enabled": True},
    )
    participant = ParticipantFactory(
        camp=camp,
        birth_date=date(2010, 4, 5),
        first_name="SynthetischesKind",
        last_name="Beispiel",
    )
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Erwachsene Kontaktperson",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetische administrative Prüfung",
        verified_by=SuperUserFactory(),
        verified_at=now,
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-test",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    admin = SuperUserFactory()
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("test-only-smtp-password")
    configuration.save()
    return now, camp, participant, contact, definition, admin


@pytest.mark.django_db
def test_admin_send_delivers_neutral_link_and_code_without_persisting_plaintext(
    monkeypatch, settings, django_capture_on_commit_callbacks
):
    service = _service()
    now, camp, participant, contact, definition, admin = _ready_invitation_scope()
    settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://trusted.example.test"
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)

    with django_capture_on_commit_callbacks(execute=True):
        result = service.send_guardian_invitation(
            actor=admin,
            camp_id=camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now,
        )

    ticket = ConsentGuardianInvite.objects.get(pk=result.ticket_id)
    assert ticket.delivered_at is not None
    message = mail.outbox[0]
    assert len(mail.outbox) == 1
    assert message.to == [contact.email]
    assert "https://trusted.example.test/guardian/access/" in message.body
    assert "attacker.example.test" not in message.body
    assert participant.full_name not in message.body
    assert camp.name not in message.body
    assert re.search(r"(?<!\d)\d{8}(?!\d)", message.body)
    assert ticket.link_digest not in message.body
    assert ticket.code_digest not in message.body
    assert EmailBatch.objects.count() == 0
    assert EmailDelivery.objects.count() == 0


@pytest.mark.django_db
def test_send_requires_admin_enabled_feature_and_exact_camp_scope(monkeypatch):
    service = _service()
    now, camp, _participant, contact, definition, _admin = _ready_invitation_scope()
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)

    with pytest.raises(PermissionDenied):
        service.send_guardian_invitation(
            actor=UserFactory(),
            camp_id=camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now,
        )
    assert not ConsentGuardianInvite.objects.exists()
    assert not mail.outbox

    other_camp = CampFactory(name=f"Foreign camp {uuid4().hex}")
    with pytest.raises(PermissionDenied):
        service.send_guardian_invitation(
            actor=SuperUserFactory(),
            camp_id=other_camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now,
        )
    assert not ConsentGuardianInvite.objects.exists()
    assert not mail.outbox

    CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").update(enabled=False)
    with pytest.raises(PermissionDenied):
        service.send_guardian_invitation(
            actor=SuperUserFactory(),
            camp_id=camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now,
        )
    assert not ConsentGuardianInvite.objects.exists()
    assert not mail.outbox


@pytest.mark.django_db
def test_renewal_is_throttled_and_revokes_the_previous_ticket(monkeypatch, django_capture_on_commit_callbacks):
    service = _service()
    now, camp, _participant, contact, definition, admin = _ready_invitation_scope()
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    with django_capture_on_commit_callbacks(execute=True):
        first = service.send_guardian_invitation(
            actor=admin,
            camp_id=camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now,
        )

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(service.GuardianInvitationRateLimited):
            service.renew_guardian_invitation(
                actor=admin,
                camp_id=camp.pk,
                contact_id=contact.pk,
                definition_id=definition.pk,
                now=now + timedelta(seconds=1),
            )
    assert len(mail.outbox) == 1
    assert ConsentGuardianInvite.objects.get(pk=first.ticket_id).revoked_at is None

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(service.GuardianInvitationAlreadyActive):
            service.send_guardian_invitation(
                actor=admin,
                camp_id=camp.pk,
                contact_id=contact.pk,
                definition_id=definition.pk,
                now=now + timedelta(minutes=2),
            )
    assert len(mail.outbox) == 1
    assert ConsentGuardianInvite.objects.get(pk=first.ticket_id).revoked_at is None

    with django_capture_on_commit_callbacks(execute=True):
        second = service.renew_guardian_invitation(
            actor=admin,
            camp_id=camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now + timedelta(minutes=2),
        )
    assert second.ticket_id != first.ticket_id
    assert ConsentGuardianInvite.objects.get(pk=first.ticket_id).revoked_at is not None
    assert len(mail.outbox) == 2


@pytest.mark.django_db
def test_smtp_failure_revokes_only_the_created_ticket(monkeypatch, django_capture_on_commit_callbacks):
    service = _service()
    now, camp, _participant, contact, definition, admin = _ready_invitation_scope()

    class FailingConnection:
        def send_messages(self, _messages):
            raise smtplib.SMTPException("synthetic delivery failure")

    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection", lambda _configuration: FailingConnection()
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    with django_capture_on_commit_callbacks(execute=True):
        service.send_guardian_invitation(
            actor=admin,
            camp_id=camp.pk,
            contact_id=contact.pk,
            definition_id=definition.pk,
            now=now,
        )

    ticket = ConsentGuardianInvite.objects.get(contact=contact, definition=definition)
    assert ticket.revoked_at is not None
    assert not mail.outbox
    assert EmailBatch.objects.count() == 0
    assert EmailDelivery.objects.count() == 0


@pytest.mark.django_db
def test_admin_can_revoke_invitation_but_foreign_camp_cannot(monkeypatch, django_capture_on_commit_callbacks):
    service = _service()
    now, camp, _participant, contact, definition, admin = _ready_invitation_scope()
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    with django_capture_on_commit_callbacks(execute=True):
        sent = service.send_guardian_invitation(
            actor=admin, camp_id=camp.pk, contact_id=contact.pk, definition_id=definition.pk, now=now
        )
    other_camp = CampFactory(name=f"Other guardian camp {uuid4().hex}")
    with pytest.raises(PermissionDenied):
        service.revoke_guardian_invitation(actor=admin, camp_id=other_camp.pk, ticket_id=sent.ticket_id)
    assert ConsentGuardianInvite.objects.get(pk=sent.ticket_id).revoked_at is None

    CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").update(enabled=False)
    service.revoke_guardian_invitation(actor=admin, camp_id=camp.pk, ticket_id=sent.ticket_id, now=now)
    assert ConsentGuardianInvite.objects.get(pk=sent.ticket_id).revoked_at is not None
