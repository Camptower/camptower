from datetime import date

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from tests.factories import ParticipantFactory, SuperUserFactory


@pytest.mark.django_db
def test_admin_can_open_guardian_assignment_page_for_camp_identity():
    participant = ParticipantFactory()
    client = Client()
    client.force_login(SuperUserFactory())

    response = client.get(f"/camps/{participant.camp_id}/consent/guardians/")

    assert response.status_code == 200
    assert "Elternkontakte zuordnen" in response.content.decode()


@pytest.mark.django_db
def test_admin_can_create_contact_and_must_explicitly_verify_with_basis(client):
    from billing.models import ConsentGuardianContact, ConsentProfile

    participant = ParticipantFactory()
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"
    response = client.post(
        url,
        {
            "action": "create",
            "subject_type": "participant",
            "subject_id": participant.pk,
            "name": "Sabine Beispiel",
            "email": "SABINE@example.test",
        },
    )
    assert response.status_code == 302
    contact = ConsentGuardianContact.objects.get()
    assert contact.profile == ConsentProfile.objects.get(participant=participant)
    assert contact.email == "sabine@example.test"
    assert contact.status == ConsentGuardianContact.Status.PENDING
    assert contact.verified_at is None

    response = client.post(
        url,
        {
            "action": "verify",
            "contact_id": contact.pk,
            "verification_basis": "Unterlagen geprüft",
        },
    )
    contact.refresh_from_db()
    assert response.status_code == 302
    assert contact.status == ConsentGuardianContact.Status.VERIFIED
    assert contact.verification_basis == "Unterlagen geprüft"
    assert contact.verified_by_id == int(client.session.get("_auth_user_id"))
    assert contact.verified_at is not None


@pytest.mark.django_db
def test_offline_guardian_contact_can_be_verified_without_enabling_access_or_email(client):
    from datetime import timedelta

    from django.core.exceptions import ValidationError

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import CampConsentDefinitionVersion, ConsentGuardianContact

    participant = ParticipantFactory()
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        key="offline",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic offline declaration",
        text="Synthetic content",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"
    created = client.post(
        url,
        {
            "action": "create",
            "subject_type": "participant",
            "subject_id": participant.pk,
            "name": "Synthetic guardian without email",
            "email": "",
        },
    )
    assert created.status_code == 302
    contact = ConsentGuardianContact.objects.get(profile__participant=participant)
    assert contact.email == ""
    verified = client.post(
        url,
        {"action": "verify", "contact_id": contact.pk, "verification_basis": "Paper proof checked offline"},
    )
    assert verified.status_code == 302
    contact.refresh_from_db()
    assert contact.status == ConsentGuardianContact.Status.VERIFIED
    with pytest.raises(ValidationError, match="E-Mail"):
        issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(minutes=5))


@pytest.mark.django_db
def test_admin_can_revoke_contact_and_foreign_camp_contacts_are_hidden(client):
    from billing.models import ConsentGuardianContact, ConsentProfile
    from tests.factories import CampFactory

    participant = ParticipantFactory()
    other_camp = CampFactory(name="Other camp", year=2026)
    other_participant = ParticipantFactory(camp=other_camp)
    profile = ConsentProfile.objects.create(participant=other_participant)
    contact = ConsentGuardianContact.objects.create(profile=profile, name="Katrin Beispiel", email="k@example.test")
    client.force_login(SuperUserFactory())
    url = f"/camps/{participant.camp_id}/consent/guardians/"

    assert (
        client.post(url, {"action": "verify", "contact_id": contact.pk, "verification_basis": "Basis"}).status_code
        == 404
    )
    assert client.post(url, {"action": "revoke", "contact_id": contact.pk}).status_code == 404


@pytest.mark.django_db
def test_repeated_case_variant_contact_does_not_duplicate_or_reset_status(client):
    from billing.models import ConsentGuardianContact, ConsentProfile

    participant = ParticipantFactory()
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Kontakt",
        email="parent@example.test",
        status="verified",
        verification_basis="Geprüft",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    client.force_login(SuperUserFactory())
    response = client.post(
        f"/camps/{participant.camp_id}/consent/guardians/",
        {
            "action": "create",
            "subject_type": "participant",
            "subject_id": participant.pk,
            "name": "Andere Eingabe",
            "email": "PARENT@example.test",
        },
    )

    assert response.status_code == 302
    assert ConsentGuardianContact.objects.filter(profile=profile, email="parent@example.test").count() == 1
    contact.refresh_from_db()
    assert contact.status == "verified"
    assert contact.verification_basis == "Geprüft"


@pytest.mark.django_db
def test_admin_can_send_invitation_from_verified_contact_row(
    client, monkeypatch, settings, django_capture_on_commit_callbacks
):
    from datetime import date

    from django.core import mail
    from django.core.mail import get_connection
    from django.utils import timezone

    from billing.models import (
        CampConsentDefinitionVersion,
        CampFeatureOverride,
        ConsentGuardianContact,
        ConsentProfile,
        EmailConfiguration,
    )

    participant = ParticipantFactory(birth_date=date(2010, 4, 5))
    participant.camp.starts_on = date(2025, 7, 1)
    participant.camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.update_or_create(
        camp=participant.camp, feature_id="consent", defaults={"enabled": True}
    )
    profile = ConsentProfile.objects.create(participant=participant)
    now = timezone.now()
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetische Kontaktperson",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetische Testgrundlage",
        verified_by=SuperUserFactory(),
        verified_at=now,
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=participant.camp,
        key="guardian-test",
        version=1,
        kind="declaration",
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group="minors",
        declarant_role="guardian",
    )
    definition.publish()
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "lager@example.test"
    config.set_password("test-only-smtp-password")
    config.save()
    settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://trusted.example.test"
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    client.force_login(SuperUserFactory())

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            f"/camps/{participant.camp_id}/consent/guardians/",
            {
                "action": "send_invitation",
                "contact_id": str(contact.pk),
                "definition_id": str(definition.pk),
            },
        )

    assert response.status_code == 302
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_admin_can_renew_and_revoke_invitation_from_contact_row(
    client, monkeypatch, settings, django_capture_on_commit_callbacks
):
    from datetime import timedelta

    from django.core import mail
    from django.core.mail import get_connection

    from billing.consent_guardian_access import issue_guardian_access
    from billing.models import ConsentGuardianInvite, EmailConfiguration
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    now, camp, _participant, contact, definition, admin = _ready_invitation_scope()
    config = EmailConfiguration.load()
    config.enabled = True
    config.host = "smtp.example.test"
    config.from_email = "lager@example.test"
    config.set_password("test-only-smtp-password")
    config.save()
    settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://trusted.example.test"
    settings.CONSENT_GUARDIAN_RESEND_COOLDOWN_SECONDS = 30
    monkeypatch.setattr(
        "billing.consent_guardian_delivery._smtp_connection",
        lambda _configuration: get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )
    monkeypatch.setattr("billing.consent_guardian_delivery._assert_commit_boundary", lambda: None)
    issued = issue_guardian_access(
        contact,
        definition,
        expires_at=now + timedelta(hours=1),
        now=now - timedelta(minutes=2),
    )
    previous = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    ConsentGuardianInvite.objects.filter(pk=previous.pk).update(created_at=now - timedelta(minutes=2))
    client.force_login(admin)
    url = f"/camps/{camp.pk}/consent/guardians/"

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            url,
            {
                "action": "renew_invitation",
                "contact_id": str(contact.pk),
                "definition_id": str(definition.pk),
            },
        )
    assert response.status_code == 302
    previous.refresh_from_db()
    assert previous.revoked_at is not None
    assert ConsentGuardianInvite.objects.filter(contact=contact, definition=definition).count() == 2
    assert len(mail.outbox) == 1

    current = ConsentGuardianInvite.objects.filter(contact=contact, definition=definition).first()
    assert current is not None and current.revoked_at is None
    response = client.post(url, {"action": "revoke_invitation", "ticket_id": str(current.pk)})
    current.refresh_from_db()
    assert response.status_code == 302
    assert current.revoked_at is not None


@pytest.mark.django_db
def test_contact_page_offers_only_latest_current_guardian_definition(client):
    from tests.test_consent_guardian_delivery import _ready_invitation_scope

    _now, camp, _participant, contact, first, admin = _ready_invitation_scope()
    newer = type(first).objects.create(
        camp=camp,
        key=first.key,
        version=first.version + 1,
        kind=first.kind,
        title="Aktuelle synthetische Erklärung",
        text="Nur Testinhalt.",
        target_group=first.target_group,
        declarant_role=first.declarant_role,
    )
    newer.publish()
    client.force_login(admin)

    response = client.get(f"/camps/{camp.pk}/consent/guardians/")
    html = response.content.decode()

    assert response.status_code == 200
    assert "Aktuelle synthetische Erklärung · Version 2" in html
    assert "Synthetische Vertretungserklärung · Version 1" not in html
    assert f'name="definition_id" value="{newer.pk}"' in html
    assert f'name="definition_id" value="{first.pk}"' not in html
    assert contact.email in html


@pytest.mark.django_db
def test_contact_page_requirement_and_invite_queries_do_not_scale_per_contact(client):
    from billing.models import CampConsentDefinitionVersion, ConsentGuardianContact, ConsentProfile
    from tests.factories import CampFactory

    camp = CampFactory(starts_on=date(2026, 8, 1))
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian-permission",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group=CampConsentDefinitionVersion.TargetGroup.MINORS,
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    for index in range(4):
        participant = ParticipantFactory(camp=camp, birth_date=date(2010, 1, index + 1))
        profile = ConsentProfile.objects.create(participant=participant)
        ConsentGuardianContact.objects.create(
            profile=profile,
            name=f"Kontakt {index}",
            email=f"guardian{index}@example.test",
            status="verified",
            verification_basis="Synthetische Grundlage",
            verified_by=SuperUserFactory(),
            verified_at=timezone.now(),
        )
    client.force_login(SuperUserFactory())

    with CaptureQueriesContext(connection) as queries:
        response = client.get(f"/camps/{camp.pk}/consent/guardians/")

    assert response.status_code == 200
    assert len(response.context["contacts"]) == 4
    assert all(contact.guardian_actions[0]["status"] == "pending" for contact in response.context["contacts"])
    sql = [query["sql"].lower() for query in queries]
    assert sum('"billing_campconsentdefinitionversion"' in query for query in sql) <= 2
    assert sum('"billing_consentsubmission"' in query for query in sql) <= 2
    assert sum('"billing_consentguardianinvite"' in query for query in sql) <= 2
