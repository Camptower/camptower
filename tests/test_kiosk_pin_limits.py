from datetime import timedelta

import pytest
from django.http import HttpResponse
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, set_kiosk_access_cookie
from billing.models import CampKioskAccess, LoginAttempt, ParticipantFamilyMember
from tests.factories import CampFactory, ParticipantFactory


def _client_with_signed_camp_grant(client, camp_access):
    cookie_response = HttpResponse()
    set_kiosk_access_cookie(cookie_response, camp_access)
    client.cookies[KIOSK_ACCESS_COOKIE_NAME] = cookie_response.cookies[KIOSK_ACCESS_COOKIE_NAME].value


def _create_camp_access(camp):
    access = CampKioskAccess.objects.create(camp=camp)
    access.set_pin("246810")
    access.save()
    return access


@pytest.mark.django_db
def test_same_signed_grant_keeps_three_attempt_target_budget_across_ip_changes(settings):
    assert settings.KIOSK_PERSONAL_PIN_TARGET_MAX_ATTEMPTS == 3
    camp = CampFactory(is_active=True)
    client = Client()
    _client_with_signed_camp_grant(client, _create_camp_access(camp))
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("2468")
    participant.pin.save()
    data = {"participant": f"participant-{participant.pk}", "pin": "0000"}

    responses = [
        client.post(reverse("kiosk-login"), data, REMOTE_ADDR=address)
        for address in ("192.0.2.1", "192.0.2.2", "192.0.2.3")
    ]
    blocked = client.post(reverse("kiosk-login"), data, REMOTE_ADDR="192.0.2.4")

    participant.pin.refresh_from_db()
    assert participant.pin.failed_attempts == 3
    assert all(response.status_code == 200 for response in responses)
    assert b"Zu viele Fehlversuche" in blocked.content


@pytest.mark.django_db
def test_same_signed_grant_has_total_personal_pin_budget_across_targets(settings):
    settings.KIOSK_PERSONAL_PIN_SOURCE_MAX_ATTEMPTS = 2
    camp = CampFactory(is_active=True)
    client = Client()
    _client_with_signed_camp_grant(client, _create_camp_access(camp))
    participants = [ParticipantFactory(camp=camp) for _ in range(3)]
    for participant in participants:
        participant.pin.set_pin("2468")
        participant.pin.save()

    for participant in participants[:2]:
        response = client.post(
            reverse("kiosk-login"),
            {"participant": f"participant-{participant.pk}", "pin": "0000"},
            REMOTE_ADDR="198.51.100.1",
        )
        assert response.status_code == 200
    blocked = client.post(
        reverse("kiosk-login"),
        {"participant": f"participant-{participants[2].pk}", "pin": "0000"},
        REMOTE_ADDR="198.51.100.2",
    )

    assert b"Zu viele Fehlversuche" in blocked.content


@pytest.mark.django_db
def test_distinct_people_behind_shared_nat_can_authenticate(settings):
    settings.KIOSK_PERSONAL_PIN_SOURCE_MAX_ATTEMPTS = 1
    camp = CampFactory(is_active=True)
    access = _create_camp_access(camp)
    participants = [ParticipantFactory(camp=camp) for _ in range(2)]
    for participant in participants:
        participant.pin.set_pin("2468")
        participant.pin.save()

    for participant in participants:
        client = Client()
        _client_with_signed_camp_grant(client, access)
        response = client.post(
            reverse("kiosk-login"),
            {"participant": f"participant-{participant.pk}", "pin": "2468"},
            REMOTE_ADDR="192.0.2.77",
        )
        assert response.status_code == 302
        assert response["Location"] == reverse("kiosk-home")
        assert not LoginAttempt.objects.filter(client_key__startswith="kiosk-pin-").exists()


@pytest.mark.django_db
def test_personal_pin_lock_blocks_valid_pin_from_fresh_grant_and_expires_without_extension(
    monkeypatch,
):
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("2468")
    participant.pin.failed_attempts = 0
    participant.pin.locked_until = timezone.now() + timedelta(minutes=5)
    participant.pin.save()
    client = Client()
    access = _create_camp_access(camp)
    _client_with_signed_camp_grant(client, access)
    original_expiry = participant.pin.locked_until

    blocked = client.post(
        reverse("kiosk-login"),
        {"participant": f"participant-{participant.pk}", "pin": "2468"},
        REMOTE_ADDR="203.0.113.50",
    )
    participant.pin.refresh_from_db()
    assert blocked.status_code == 200
    assert b"Zu viele Fehlversuche" in blocked.content
    assert participant.pin.is_locked
    assert participant.pin.locked_until == original_expiry

    monkeypatch.setattr("billing.models.timezone.now", lambda: original_expiry + timedelta(seconds=1))
    unlocked_client = Client()
    _client_with_signed_camp_grant(unlocked_client, access)
    allowed = unlocked_client.post(
        reverse("kiosk-login"),
        {"participant": f"participant-{participant.pk}", "pin": "2468"},
        REMOTE_ADDR="203.0.113.51",
    )

    assert allowed.status_code == 302
    participant.pin.refresh_from_db()
    assert not participant.pin.is_locked


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "expected_location"),
    [
        ("kiosk-login", "/kiosk/access/?next=%2Fkiosk%2Flogin%2F"),
        ("central-kiosk-login", "/central/kiosk/access/?next=%2Fcentral%2Fkiosk%2Flogin%2F"),
    ],
)
def test_camp_pin_gate_precedes_personal_login_for_private_and_central_kiosk(client, route_name, expected_location):
    response = client.get(reverse(route_name))

    assert response.status_code == 302
    assert response["Location"] == expected_location
    participant = ParticipantFactory()
    participant.pin.set_pin("2468")
    participant.pin.save()
    denied = client.post(reverse(route_name), {"participant": f"participant-{participant.pk}", "pin": "2468"})
    assert denied.status_code == 403
    assert not LoginAttempt.objects.filter(client_key__startswith="kiosk-pin-").exists()


@pytest.mark.django_db
@pytest.mark.parametrize("companion", [False, True])
def test_account_limit_survives_independent_grants_and_sources(companion):
    participant = ParticipantFactory()
    person = participant
    if companion:
        person = ParticipantFamilyMember.objects.create(
            guardian=participant, first_name="Test", last_name="Gast", role=ParticipantFamilyMember.Role.COMPANION
        )
    person.pin.set_pin("2468")
    person.pin.failed_attempts = person.pin.MAX_FAILED_ATTEMPTS - 2
    person.pin.save()
    access = _create_camp_access(participant.camp)
    target = f"family-{person.pk}" if companion else f"participant-{person.pk}"
    for source in ("192.0.2.21", "192.0.2.22"):
        client = Client()
        _client_with_signed_camp_grant(client, access)
        client.post(reverse("kiosk-login"), {"participant": target, "pin": "0000"}, REMOTE_ADDR=source)
    person.pin.refresh_from_db()
    assert person.pin.is_locked
    assert person.pin.failed_attempts == 0  # A new counting window starts after the lock.
    fresh = Client()
    _client_with_signed_camp_grant(fresh, access)
    blocked = fresh.post(
        reverse("central-kiosk-login"), {"participant": target, "pin": "2468"}, REMOTE_ADDR="192.0.2.23"
    )
    assert blocked.status_code == 200
    assert b"Zu viele Fehlversuche" in blocked.content
