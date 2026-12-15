import pytest
from django.test import Client
from django.utils import timezone

from tests.factories import ParticipantFactory, SuperUserFactory


@pytest.mark.django_db
def test_admin_can_open_guardian_assignment_page_for_camp_identity():
    participant = ParticipantFactory()
    client = Client()
    client.force_login(SuperUserFactory())

    response = client.get(f"/camps/{participant.camp_id}/consent/guardians/")

    assert response.status_code == 200
    assert "Vertretungszuordnungen" in response.content.decode()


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
        profile=profile, name="Kontakt", email="parent@example.test", status="verified",
        verification_basis="Geprüft", verified_by=SuperUserFactory(), verified_at=timezone.now(),
    )
    client.force_login(SuperUserFactory())
    response = client.post(f"/camps/{participant.camp_id}/consent/guardians/", {
        "action": "create", "subject_type": "participant", "subject_id": participant.pk,
        "name": "Andere Eingabe", "email": "PARENT@example.test",
    })

    assert response.status_code == 302
    assert ConsentGuardianContact.objects.filter(profile=profile, email="parent@example.test").count() == 1
    contact.refresh_from_db()
    assert contact.status == "verified"
    assert contact.verification_basis == "Geprüft"
