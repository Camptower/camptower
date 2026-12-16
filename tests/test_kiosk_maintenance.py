import pytest
from django.test import Client
from django.urls import reverse

from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, KIOSK_PARTICIPANT_SESSION_KEY
from billing.models import AccountRecoveryToken, CampConsentDefinitionVersion, CampFeatureOverride, CampKioskAccess
from billing.permissions import EDITOR_GROUP
from billing.recovery_tokens import (
    activate_account_recovery_token,
    bind_account_recovery_email_recipient,
    create_account_recovery_token,
)
from tests.factories import CampFactory, GroupFactory, ParticipantFactory, SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db


def setup_camp():
    camp = CampFactory(is_active=True)
    access = CampKioskAccess(camp=camp)
    access.set_pin("246810")
    access.save()
    return camp


def enable_maintenance(admin, camp, message="Synthetische Wartung"):
    return admin.post(
        reverse("camp-kiosk-maintenance", args=[camp.pk]),
        {"action": "enable", "maintenance_message": message, "maintenance_until": "2020-12-31T12:00"},
    )


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_wartung_replaces_login_and_blocks_existing_access_until_disabled(client, prefix):
    camp = setup_camp()
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("173926")
    participant.pin.save()
    admin = Client()
    admin.force_login(SuperUserFactory())
    assert client.post(reverse(f"{prefix}-access"), {"pin": "246810"}).status_code == 302
    assert KIOSK_ACCESS_COOKIE_NAME in client.cookies
    login = client.post(reverse(f"{prefix}-login"), {"participant": f"participant-{participant.pk}", "pin": "173926"})
    assert login.status_code == 302
    assert client.session[KIOSK_PARTICIPANT_SESSION_KEY] == participant.pk
    assert enable_maintenance(admin, camp, "Wartung <b>Test</b>").status_code == 302

    for name in ("access", "login", "home"):
        path = reverse(f"{prefix}-{name}")
        for response in (client.get(path), client.post(path, {"action": "quick"})):
            assert response.status_code == 503
            assert b"Wartung &lt;b&gt;Test&lt;/b&gt;" in response.content
            assert b'input type="password"' not in response.content
            assert "no-store" in response["Cache-Control"]

    guest = Client()
    guest_response = guest.get(reverse(f"{prefix}-login"))
    assert guest_response.status_code == 503
    assert b"Wartung &lt;b&gt;Test&lt;/b&gt;" in guest_response.content
    assert camp.name.encode() not in guest_response.content
    assert admin.get(reverse("camp-kiosk-access-settings", args=[camp.pk])).status_code == 200
    assert admin.post(reverse("camp-kiosk-maintenance", args=[camp.pk]), {"action": "disable"}).status_code == 302
    assert client.get(reverse(f"{prefix}-home")).status_code == 200
    assert guest.get(reverse(f"{prefix}-access")).status_code == 200


def test_maintenance_permission_and_camp_scope(client):
    active = setup_camp()
    inactive = CampFactory(name="Anderes Testlager", is_active=False)
    editor = UserFactory()
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    assert enable_maintenance(client, active).status_code == 302
    active.refresh_from_db()
    assert active.kiosk_maintenance_enabled is False

    client.force_login(SuperUserFactory())
    assert enable_maintenance(client, inactive).status_code == 302
    assert client.get(reverse("central-kiosk-access")).status_code == 200

    assert enable_maintenance(client, active, "x" * 501).status_code == 400
    active.refresh_from_db()
    assert active.kiosk_maintenance_enabled is False


@pytest.mark.parametrize(
    ("mode", "route_name"),
    [("private", "account-recovery-confirm"), ("central", "central-kiosk-pin-recovery-confirm")],
)
def test_valid_kiosk_recovery_link_does_not_change_pin_during_maintenance(client, mode, route_name):
    camp = setup_camp()
    participant = ParticipantFactory(camp=camp, email="synthetic@example.test")
    participant.pin.set_pin("173926")
    participant.pin.save()
    recovery = create_account_recovery_token(
        kind=AccountRecoveryToken.Kind.PARTICIPANT_PIN,
        owner=participant,
        kiosk_mode=mode,
    )
    bind_account_recovery_email_recipient(recovery, participant.email)
    token = activate_account_recovery_token(recovery.pk, recipient_email=participant.email)
    assert token is not None
    path = reverse(route_name, args=[token])
    admin = Client()
    admin.force_login(SuperUserFactory())
    assert enable_maintenance(admin, camp).status_code == 302
    assert client.get(path).status_code == 503
    response = client.post(path, {"pin": "864297", "pin_repeat": "864297"})
    assert response.status_code == 503
    assert "no-store" in response["Cache-Control"]
    recovery.refresh_from_db()
    participant.pin.refresh_from_db()
    assert recovery.used_at is None
    assert participant.pin.check_pin("173926")


@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_maintenance_overrides_pending_consent_in_both_kiosk_modes(client, prefix):
    camp = setup_camp()
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("173926")
    participant.pin.save()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    rule = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="required",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title="Synthetische Lagerregel",
        text="Synthetischer Regeltext",
        required=True,
    )
    rule.publish()
    home = reverse(f"{prefix}-home")
    consent = reverse(f"{prefix}-consent")
    settings = reverse(f"{prefix}-consent-settings")
    login = reverse(f"{prefix}-login")
    assert client.post(reverse(f"{prefix}-access"), {"pin": "246810"}).status_code == 302
    assert client.post(login, {"participant": f"participant-{participant.pk}", "pin": "173926"}).status_code == 302
    assert client.session[KIOSK_PARTICIPANT_SESSION_KEY] == participant.pk
    assert client.get(home)["Location"] == consent
    assert b"Synthetischer Regeltext" in client.get(consent).content
    assert client.get(settings).status_code == 200

    admin = Client()
    admin.force_login(SuperUserFactory())
    assert enable_maintenance(admin, camp).status_code == 302
    for route in (home, consent, settings, reverse(f"{prefix}-consent-pdf", args=[rule.pk])):
        assert client.get(route).status_code == 503
    assert client.post(consent, {"version": str(rule.pk), "previous": "0", "accept": "yes"}).status_code == 503

    assert admin.post(reverse("camp-kiosk-maintenance", args=[camp.pk]), {"action": "disable"}).status_code == 302
    assert client.get(home)["Location"] == consent
    assert b"Synthetischer Regeltext" in client.get(consent).content
