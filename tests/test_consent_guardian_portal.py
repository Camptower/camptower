from datetime import timedelta
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone

from billing.consent_guardian_access import issue_guardian_access
from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentGuardianInvite,
    ConsentProfile,
    Participant,
)
from tests.factories import CampFactory, SuperUserFactory


def _issue_guardian_link():
    camp = CampFactory()
    camp.starts_on = timezone.localdate() + timedelta(days=14)
    camp.save(update_fields=["starts_on"])
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    participant = Participant.objects.create(camp=camp, first_name="Mira", last_name="Synthetic")
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Guardian Synthetic",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian_consent",
        version=1,
        kind="declaration",
        title="Private title synthetic",
        text="Private text synthetic",
        declarant_role="guardian",
    )
    definition.publish()
    return issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))


@pytest.mark.django_db
def test_guardian_link_get_is_neutral_and_does_not_consume_ticket():
    issued = _issue_guardian_link()
    url = f"/guardian/access/{issued.ticket_id}/link/{issued.link_token}/"

    client = Client()
    response = client.get(url)
    assert response.status_code == 303
    assert response["Location"] == "/guardian/access/confirm/"
    assert issued.link_token not in response["Location"]
    assert ConsentGuardianInvite.objects.get(pk=issued.ticket_id).consumed_at is None
    confirmation = client.get(response["Location"])
    assert confirmation.status_code == 200
    assert confirmation["Referrer-Policy"] == "strict-origin"
    assert "private" in confirmation["Cache-Control"] and "no-store" in confirmation["Cache-Control"]
    body = confirmation.content.decode()
    assert "Zugang fortsetzen" in body
    assert issued.link_token not in body
    assert str(issued.ticket_id) not in body
    assert "Private title synthetic" not in body
    assert "Private text synthetic" not in body
    old_session = confirmation.wsgi_request.session.session_key

    redeemed = client.post("/guardian/access/confirm/")
    assert redeemed.status_code == 303
    assert redeemed["Location"] == "/guardian/portal/"
    assert redeemed.wsgi_request.session.session_key != old_session
    assert "private" in redeemed["Cache-Control"] and "no-store" in redeemed["Cache-Control"]
    assert redeemed["Referrer-Policy"] == "no-referrer"
    assert client.session.get("consent_guardian_grant")
    portal_response = client.get("/guardian/portal/")
    assert portal_response.status_code == 200
    assert portal_response["Referrer-Policy"] == "strict-origin"
    assert "Private title synthetic" in portal_response.content.decode()
    assert "Private text synthetic" in portal_response.content.decode()
    assert ConsentGuardianInvite.objects.get(pk=issued.ticket_id).consumed_at is not None


@pytest.mark.django_db
def test_invalid_guardian_links_do_not_allocate_sessions():
    issued = _issue_guardian_link()
    wrong_token = "A" * 43 if issued.link_token != "A" * 43 else "B" * 43
    invalid_urls = [
        f"/guardian/access/{issued.ticket_id}/link/short/",
        f"/guardian/access/{uuid4()}/link/{issued.link_token}/",
        f"/guardian/access/{issued.ticket_id}/link/{wrong_token}/",
    ]
    initial_session_count = Session.objects.count()

    for url in invalid_urls:
        response = Client().get(url)

        assert response.status_code == 302
        assert response["Location"] == "/guardian/access/code/"
        assert settings.SESSION_COOKIE_NAME not in response.cookies
        assert Session.objects.count() == initial_session_count

    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    ticket.expires_at = timezone.now() - timedelta(minutes=1)
    ticket.save(update_fields=["expires_at"])
    response = Client().get(f"/guardian/access/{issued.ticket_id}/link/{issued.link_token}/")

    assert response.status_code == 302
    assert response["Location"] == "/guardian/access/code/"
    assert settings.SESSION_COOKIE_NAME not in response.cookies
    assert Session.objects.count() == initial_session_count
    ticket.refresh_from_db()
    assert ticket.failed_attempts == 0
    assert ticket.revoked_at is None


@pytest.mark.django_db
def test_email_code_opens_same_scoped_portal_without_secret_in_redirect():
    camp = CampFactory()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    camp.starts_on = timezone.localdate() + timedelta(days=14)
    camp.save(update_fields=["starts_on"])
    participant = Participant.objects.create(camp=camp, first_name="Mira", last_name="Synthetic")
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Guardian Synthetic",
        email="guardian@example.test",
        status="verified",
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian_consent",
        version=1,
        kind="declaration",
        title="Authorized title only",
        text="Authorized declaration only",
        declarant_role="guardian",
    )
    definition.publish()
    issued = issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))
    client = Client()
    code_form = client.get("/guardian/access/code/")
    assert code_form["Referrer-Policy"] == "strict-origin"
    widget = code_form.context["form"]["code"]
    assert widget.field.widget.input_type == "text"
    assert widget.field.widget.attrs["autocomplete"] == "one-time-code"
    assert widget.field.widget.attrs["inputmode"] == "numeric"
    response = client.post(
        "/guardian/access/code/",
        {"ticket_id": str(issued.ticket_id), "code": issued.email_code},
    )
    assert response.status_code == 303
    assert response["Location"] == "/guardian/portal/"
    assert issued.email_code not in response["Location"]
    portal = client.get(response["Location"])
    assert portal.status_code == 200
    assert "Authorized title only" in portal.content.decode()


@pytest.mark.django_db
def test_revoking_contact_invalidates_existing_parent_session():
    camp = CampFactory()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    camp.starts_on = timezone.localdate() + timedelta(days=14)
    camp.save(update_fields=["starts_on"])
    participant = Participant.objects.create(camp=camp, first_name="Mira", last_name="Synthetic")
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Guardian",
        email="guardian@example.test",
        status="verified",
        verification_basis="Reviewed",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian",
        version=1,
        kind="declaration",
        title="Authorized",
        text="Text",
        declarant_role="guardian",
    )
    definition.publish()
    issued = issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))
    client = Client()
    client.get(f"/guardian/access/{issued.ticket_id}/link/{issued.link_token}/")
    redeemed = client.post("/guardian/access/confirm/")
    assert redeemed.status_code == 303
    contact.status = ConsentGuardianContact.Status.REVOKED
    contact.verification_basis = "Revoked by admin"
    contact.save(update_fields=["status", "verification_basis"])
    portal = client.get("/guardian/portal/")
    assert portal.status_code == 302
    assert "Authorized" not in portal.content.decode()
    assert "consent_guardian_grant" not in client.session


@pytest.mark.django_db
def test_expiring_ticket_invalidates_existing_parent_session():
    camp = CampFactory()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    camp.starts_on = timezone.localdate() + timedelta(days=14)
    camp.save(update_fields=["starts_on"])
    participant = Participant.objects.create(camp=camp, first_name="Mira", last_name="Synthetic")
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Guardian",
        email="guardian@example.test",
        status="verified",
        verification_basis="Reviewed",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="guardian_expiring",
        version=1,
        kind="declaration",
        title="Time-limited version",
        text="Synthetic only",
        declarant_role="guardian",
    )
    definition.publish()
    issued = issue_guardian_access(contact, definition, expires_at=timezone.now() + timedelta(hours=1))
    client = Client()
    client.get(f"/guardian/access/{issued.ticket_id}/link/{issued.link_token}/")
    redeemed = client.post("/guardian/access/confirm/")
    assert redeemed.status_code == 303
    ticket = ConsentGuardianInvite.objects.get(pk=issued.ticket_id)
    ticket.expires_at = timezone.now() - timedelta(minutes=1)
    ticket.save(update_fields=["expires_at"])
    portal = client.get("/guardian/portal/")
    assert portal.status_code == 302
    assert "consent_guardian_grant" not in client.session


@pytest.mark.django_db
@pytest.mark.parametrize("invalid", ["", "0123456", "012345678", "00xx3456", " 01234567 ", "000 0000"])
def test_code_format_errors_are_actionable_without_echoing_code(client, invalid):
    result = client.post("/guardian/access/code/", {"ticket_id": "keine-kennung", "code": invalid})
    text = result.content.decode()
    assert result.status_code == 200
    assert "Einladungskennung" in text and "8-4-4-4-12" in text
    assert "acht Ziffern" in text and "E-Mail" in text
    assert 'autocomplete="one-time-code"' in text and 'inputmode="numeric"' in text
    assert 'id="id_code_error"' in text and 'id="id_ticket_id_error"' in text
    assert text.count('aria-invalid="true"') == 2
    if invalid:
        assert f'value="{invalid}"' not in text
    assert "consent_guardian_grant" not in client.session
    assert "no-store" in result["Cache-Control"]


@pytest.mark.django_db
def test_leading_zero_code_redeems_once_and_replay_keeps_the_denial_neutral(client):
    from unittest.mock import patch

    with patch("billing.consent_guardian_access.secrets.randbelow", return_value=123456):
        issued = _issue_guardian_link()
    assert issued.email_code == "00123456"
    data = {"ticket_id": str(issued.ticket_id), "code": issued.email_code}
    response = client.post("/guardian/access/code/", data)
    assert response.status_code == 303 and response["Location"] == "/guardian/portal/"
    assert "Private title synthetic" in client.get(response["Location"]).content.decode()
    replay = Client()
    denied = replay.post("/guardian/access/code/", data, follow=True)
    assert denied.redirect_chain == [("/guardian/access/code/", 302)]
    body = denied.content.decode()
    assert body.count("Der Zugang ist ungültig oder nicht mehr verfügbar.") == 1
    assert all(value not in body for value in (*data.values(), "Private title synthetic", "Mira Synthetic"))
    assert "consent_guardian_grant" not in replay.session
