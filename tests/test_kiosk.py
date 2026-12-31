import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse
from django.utils import timezone
from reportlab.pdfgen.canvas import Canvas

from billing.finance_export import build_finance_export_data
from billing.kiosk_access import (
    KIOSK_ACCESS_COOKIE_NAME,
    KIOSK_FAMILY_MEMBER_SESSION_KEY,
    KIOSK_MODE_SESSION_KEY,
    KIOSK_PARTICIPANT_SESSION_KEY,
    KIOSK_PIN_SETUP_FAMILY_MEMBER_SESSION_KEY,
    KIOSK_PIN_SETUP_SESSION_KEY,
)
from billing.kiosk_security import KIOSK_PIN_FINGERPRINT_SESSION_KEY
from billing.models import (
    CampFeatureOverride,
    CampKioskAccess,
    Charge,
    ConsentProfile,
    Expense,
    KioskActionAuditLog,
    MealBookingOverride,
    MealOrder,
    MealPlanEntry,
    MealSignup,
    Participant,
    ParticipantBookingLink,
    ParticipantFamilyMember,
    Payment,
    PriceRule,
    Shift,
    ShiftAssignment,
    UserProfile,
)
from billing.services import create_settlement_run
from tests.factories import CampFactory, ExpenseFactory, ParticipantFactory, PriceRuleFactory, UserFactory
from tests.kiosk_helpers import authenticate_kiosk_session


def _freeze_meal_lock_time(monkeypatch, fixed_now):
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    monkeypatch.setattr("billing.models.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())


@pytest.fixture
def kiosk_registration_today(monkeypatch):
    """Freeze the kiosk registration date at the camp's final day."""
    fixed_today = date(2026, 8, 20)
    monkeypatch.setattr("billing.models.timezone.localdate", lambda value=None, timezone=None: fixed_today)
    return fixed_today


def _checkin_state_tokens(kiosk_client):
    response = kiosk_client.get(reverse("kiosk-home"))
    return {target["token"]: target["state_token"] for target in response.context["checkin_participants"]}


def _rendered_quick_booking_token(kiosk_client):
    response = kiosk_client.get(reverse("kiosk-home"))
    return re.search(rb'name="quick-booking-token" value="([^"]+)"', response.content).group(1).decode()


def _synthetic_receipt_pdf() -> bytes:
    output = BytesIO()
    pdf = Canvas(output)
    pdf.drawString(40, 100, "Synthetic receipt")
    pdf.save()
    return output.getvalue()


@pytest.mark.django_db
def test_kiosk_user_guide_points_menu_only_sections_to_menu(kiosk_client):
    response = kiosk_client.get(reverse("user-guide"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Menü → Letzte Schnellbuchungen" in content
    assert "Abendessen (Kalender)" in content
    assert "Menü → Familie" in content
    assert "Menü → Partner &amp; Aktivitäten" in content
    assert "gegenseitige Partner-Vollmacht" in content
    assert "Abrechnung und PDF" in content
    assert "Anreise und Abreise" in content
    assert "aktive Begleitpersonen beider Hauptkonten" in content
    assert "mit ihrer eigenen PIN ausüben" in content
    assert "Menü → Eigene PIN ändern" in content
    assert "strikt getrennt" not in content
    assert "scrolle auf der Startseite" not in content
    for animation in ("login", "drinks", "meals", "family", "shifts"):
        assert f"/static/billing/docs/kiosk_{animation}.gif?v=2" in content


@pytest.mark.django_db
def test_kiosk_login_rejects_empty_participant_placeholder(kiosk_client):
    response = kiosk_client.post(reverse("kiosk-login"), {"participant": "", "pin": "1234"})

    assert response.status_code == 200
    assert "participant" in response.context["form"].errors
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session
    assert KIOSK_PIN_SETUP_SESSION_KEY not in kiosk_client.session


@pytest.mark.django_db
def test_kiosk_login_rejects_participant_without_preconfigured_pin(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")

    response = kiosk_client.post(
        reverse("kiosk-login"), {"participant": f"participant-{participant.pk}", "pin": "1234"}
    )

    assert response.status_code == 200
    assert b"Die PIN muss zuerst von der Lagerleitung gesetzt werden." in response.content
    assert KIOSK_PIN_SETUP_SESSION_KEY not in kiosk_client.session
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "head"])
@pytest.mark.parametrize(
    ("mode", "route_name"),
    [("private", "kiosk-logout"), ("central", "central-kiosk-logout")],
)
def test_kiosk_logout_rejects_safe_methods_without_clearing_identity(kiosk_client, method, mode, route_name):
    identity_state = {
        KIOSK_PARTICIPANT_SESSION_KEY: 101,
        KIOSK_FAMILY_MEMBER_SESSION_KEY: 202,
        KIOSK_PIN_SETUP_SESSION_KEY: 303,
        KIOSK_PIN_SETUP_FAMILY_MEMBER_SESSION_KEY: 404,
        KIOSK_PIN_FINGERPRINT_SESSION_KEY: "synthetic-fingerprint",
    }
    session = kiosk_client.session
    session.update(identity_state)
    session[KIOSK_MODE_SESSION_KEY] = mode
    session.save()

    response = getattr(kiosk_client, method)(reverse(route_name))

    assert response.status_code == 405
    assert {key: kiosk_client.session[key] for key in identity_state} == identity_state
    assert kiosk_client.session[KIOSK_MODE_SESSION_KEY] == mode


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("mode", "route_name"),
    [("private", "kiosk-logout"), ("central", "central-kiosk-logout")],
)
def test_kiosk_logout_rejects_post_without_csrf(kiosk_client, mode, route_name):
    csrf_client = type(kiosk_client)(enforce_csrf_checks=True)
    session = csrf_client.session
    session[KIOSK_PARTICIPANT_SESSION_KEY] = 101
    session[KIOSK_MODE_SESSION_KEY] = mode
    session.save()

    response = csrf_client.post(reverse(route_name))

    assert response.status_code == 403
    assert csrf_client.session[KIOSK_PARTICIPANT_SESSION_KEY] == 101
    assert csrf_client.session[KIOSK_MODE_SESSION_KEY] == mode


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("mode", "home_route", "logout_route", "login_route"),
    [
        ("private", "kiosk-home", "kiosk-logout", "kiosk-login"),
        ("central", "central-kiosk-home", "central-kiosk-logout", "central-kiosk-login"),
    ],
)
def test_kiosk_logout_form_posts_with_csrf_and_preserves_device_state(
    kiosk_client, mode, home_route, logout_route, login_route
):
    csrf_client = type(kiosk_client)(enforce_csrf_checks=True)
    participant = ParticipantFactory()
    session = csrf_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = mode
    session["unrelated-session-state"] = "preserved"
    session.save()

    page = csrf_client.get(reverse(home_route))

    assert page.status_code == 200
    logout_url = reverse(logout_route)
    logout_form_start = f'<form id="kiosk-logout-form" method="post" action="{logout_url}" hidden>'.encode()
    assert logout_form_start in page.content
    assert b'type="submit" form="kiosk-logout-form"' in page.content
    logout_form = page.content.split(logout_form_start, 1)[1].split(b"</form>", 1)[0]
    csrf_token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', logout_form)
    assert csrf_token is not None

    session = csrf_client.session
    session[KIOSK_FAMILY_MEMBER_SESSION_KEY] = 202
    session[KIOSK_PIN_SETUP_SESSION_KEY] = 303
    session[KIOSK_PIN_SETUP_FAMILY_MEMBER_SESSION_KEY] = 404
    session.save()
    response = csrf_client.post(
        logout_url,
        {"csrfmiddlewaretoken": csrf_token.group(1).decode()},
    )

    assert response.status_code == 302
    assert response["Location"] == reverse(login_route)
    for key in (
        KIOSK_PARTICIPANT_SESSION_KEY,
        KIOSK_FAMILY_MEMBER_SESSION_KEY,
        KIOSK_PIN_SETUP_SESSION_KEY,
        KIOSK_PIN_SETUP_FAMILY_MEMBER_SESSION_KEY,
        KIOSK_PIN_FINGERPRINT_SESSION_KEY,
    ):
        assert key not in csrf_client.session
    assert csrf_client.session[KIOSK_MODE_SESSION_KEY] == mode
    assert csrf_client.session["unrelated-session-state"] == "preserved"
    assert KIOSK_ACCESS_COOKIE_NAME in csrf_client.cookies
    assert KIOSK_ACCESS_COOKIE_NAME not in response.cookies
    assert "Du wurdest vom Kiosk abgemeldet." in csrf_client.session["_messages"]


@pytest.mark.django_db
@pytest.mark.parametrize(("mode", "prefix"), [("private", "kiosk"), ("central", "central-kiosk")])
def test_stale_central_denial_cannot_log_out_a_new_kiosk_identity(kiosk_client, mode, prefix):
    browser = type(kiosk_client)(enforce_csrf_checks=True)
    first = ParticipantFactory()
    second = ParticipantFactory(camp=first.camp)
    second.pin.set_pin("9753")
    second.pin.save()
    CampFeatureOverride.objects.create(camp=first.camp, feature_id="shifts", enabled=False)
    session = browser.session
    authenticate_kiosk_session(session, first)
    session[KIOSK_MODE_SESSION_KEY] = "central"
    session.save()

    denial = browser.get(reverse("central-kiosk-shifts"))
    assert denial.status_code == 403
    assert denial.context["kiosk_autologout"] is True
    token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', denial.content)
    assert token is not None
    logout = reverse("central-kiosk-logout")
    old_form = {"csrfmiddlewaretoken": token.group(1).decode()}
    if mode == "central":
        signed_out = browser.post(logout, old_form)
        assert signed_out.status_code == 302 and signed_out.url == reverse("central-kiosk-login")
    login = browser.get(reverse(f"{prefix}-login"))
    result = browser.post(
        reverse(f"{prefix}-login"),
        {"csrfmiddlewaretoken": login.context["csrf_token"], "participant": f"participant-{second.pk}", "pin": "9753"},
    )
    home = reverse(f"{prefix}-home")
    assert result.status_code == 302 and result.url == home
    expired = browser.post(logout, old_form)
    assert expired.status_code == 403
    assert expired.context["kiosk_autologout"] is False
    assert b"kiosk-header-actions" not in expired.content
    assert b"data-kiosk-countdown-root" not in expired.content
    assert b"kiosk-logout-form" not in expired.content
    assert b"csrfmiddlewaretoken" not in expired.content
    assert b"hideSignedInContent" not in expired.content
    assert "no-store" in expired["Cache-Control"]
    assert expired["Referrer-Policy"] == "strict-origin"
    back = home if mode == "central" else reverse("central-kiosk-login")
    assert f'href="{back}"'.encode() in expired.content
    assert browser.session[KIOSK_MODE_SESSION_KEY] == mode
    assert browser.session[KIOSK_PARTICIPANT_SESSION_KEY] == second.pk
    assert browser.get(home).status_code == 200


def _csp_nonce_scripts(response) -> list[str]:
    """Return inline script bodies whose nonce matches the response CSP header."""
    csp_match = re.search(r"script-src\s+'self'\s+'nonce-([^']+)'", response["Content-Security-Policy"])
    assert csp_match is not None
    nonce = re.escape(csp_match.group(1))
    html = response.content.decode("utf-8")
    return re.findall(rf'<script\s+nonce="{nonce}">(.*?)</script>', html, flags=re.DOTALL)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("mode", "route_name"),
    [
        ("private", "kiosk-home"),
        ("central", "central-kiosk-home"),
        ("private", "kiosk-shifts"),
        ("central", "central-kiosk-shifts"),
    ],
)
def test_authenticated_kiosk_pages_include_csp_bfcache_guard(kiosk_client, mode, route_name):
    participant = ParticipantFactory()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session[KIOSK_MODE_SESSION_KEY] = mode
    session.save()

    response = kiosk_client.get(reverse(route_name))

    assert response.status_code == 200
    cache_control = response["Cache-Control"].lower()
    assert "private" in cache_control
    assert "no-store" in cache_control
    vary_headers = {value.strip().lower() for value in response["Vary"].split(",")}
    assert "cookie" in vary_headers
    scripts = _csp_nonce_scripts(response)
    assert any(
        all(
            token in script
            for token in (
                "pagehide",
                "pageshow",
                "event.persisted",
                "document.body.hidden = true",
                "window.location.reload()",
            )
        )
        for script in scripts
    )


@pytest.mark.django_db
@pytest.mark.parametrize("route_name", ["kiosk-login", "central-kiosk-login", "kiosk-access"])
def test_unauthenticated_kiosk_pages_omit_signed_in_bfcache_guard(client, kiosk_client, route_name):
    if route_name == "kiosk-access":
        camp = CampFactory(is_active=True)
        access = CampKioskAccess(camp=camp)
        access.set_pin("246810")
        access.save()
        active_client = client
    else:
        active_client = kiosk_client

    response = active_client.get(reverse(route_name))

    assert response.status_code == 200
    html = response.content.decode("utf-8")
    assert "document.body.hidden = true" not in html
    assert "window.location.reload()" not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("mode", "route_name"),
    [("private", "kiosk-login"), ("central", "central-kiosk-login")],
)
def test_kiosk_login_form_has_explicit_action_and_canonical_path_sync(kiosk_client, mode, route_name):
    login_url = reverse(route_name)

    response = kiosk_client.get(login_url)

    assert response.status_code == 200
    assert response.context["kiosk_mode"] == mode
    html = response.content.decode("utf-8")
    assert f'<form method="post" action="{login_url}"' in html
    scripts = _csp_nonce_scripts(response)
    assert any(
        login_url in script and "window.location.pathname" in script and "window.history.replaceState" in script
        for script in scripts
    )


@pytest.mark.django_db
def test_kiosk_self_register_error_omits_login_path_replace_state(kiosk_client):
    CampFactory(is_active=True)
    login_url = reverse("kiosk-login")

    response = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Lukas",
            "last_name": "Neumann",
            "pin": "246813",
            "pin_repeat": "864297",
        },
    )

    assert response.status_code == 400
    html = response.content.decode("utf-8")
    assert f'<form method="post" action="{login_url}"' in html
    assert "window.history.replaceState" not in html


def test_kiosk_pin_setup_routes_are_not_exposed():
    assert resolve("/kiosk/pin/").url_name == "page-not-found"
    assert resolve("/central/kiosk/pin/").url_name == "page-not-found"


@pytest.mark.django_db
def test_kiosk_login_rejects_companion_without_preconfigured_pin(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )

    response = kiosk_client.post(reverse("kiosk-login"), {"participant": f"family-{companion.pk}", "pin": "1234"})

    assert response.status_code == 200
    assert b"Die PIN muss zuerst durch den zugeh\xc3\xb6rigen Teilnehmer gesetzt werden." in response.content
    assert KIOSK_PIN_SETUP_SESSION_KEY not in kiosk_client.session
    assert KIOSK_PIN_SETUP_FAMILY_MEMBER_SESSION_KEY not in kiosk_client.session
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session


@pytest.mark.django_db
def test_guardian_sets_pin_when_creating_companion(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_create",
            "family-first_name": "Grace",
            "family-last_name": "Hopper",
            "family-role": ParticipantFamilyMember.Role.COMPANION,
            "family-pin": "246813",
            "family-pin_repeat": "246813",
        },
    )

    assert response.status_code == 302
    companion = ParticipantFamilyMember.objects.get(guardian=participant, first_name="Grace")
    assert companion.pin.check_pin("246813") is True


@pytest.mark.django_db
def test_guardian_cannot_create_companion_without_pin(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_create",
            "family-first_name": "Grace",
            "family-last_name": "Hopper",
            "family-role": ParticipantFamilyMember.Role.COMPANION,
        },
    )

    assert response.status_code == 200
    assert b"Begleitpersonen ben\xc3\xb6tigen eine PIN." in response.content
    assert not ParticipantFamilyMember.objects.filter(guardian=participant, first_name="Grace").exists()


@pytest.mark.django_db
def test_kiosk_family_member_form_does_not_render_subsidy_controls(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    content = response.content.decode()
    assert response.status_code == 200
    assert 'name="family-is_youth_group"' not in content
    assert 'name="family-confirm_settlement_change"' not in content


@pytest.mark.django_db
@pytest.mark.parametrize("role", [ParticipantFamilyMember.Role.CHILD, ParticipantFamilyMember.Role.COMPANION])
def test_kiosk_family_member_creation_ignores_forged_subsidy_fields(kiosk_client, role):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    pin_data = {"family-pin": "246813", "family-pin_repeat": "246813"} if role == "companion" else {}

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_create",
            "family-first_name": "Grace",
            "family-last_name": "Hopper",
            "family-role": role,
            "family-is_youth_group": "on",
            "family-confirm_settlement_change": "on",
            **pin_data,
        },
    )

    assert response.status_code == 302
    member = ParticipantFamilyMember.objects.get(guardian=participant, first_name="Grace")
    assert member.role == role
    assert member.is_youth_group is False
    if role == ParticipantFamilyMember.Role.COMPANION:
        assert member.pin.check_pin("246813") is True


@pytest.mark.django_db
def test_guardian_can_set_pin_for_existing_companion(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_pin_set",
            "family_member_id": companion.pk,
            "family-pin": "864297",
            "family-pin_repeat": "864297",
        },
    )

    assert response.status_code == 302
    companion.pin.refresh_from_db()
    assert companion.pin.check_pin("864297") is True


@pytest.mark.django_db
def test_guardian_cannot_set_pin_for_another_participants_companion(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    other_participant = ParticipantFactory(camp=participant.camp, first_name="Alan", last_name="Turing")
    companion = ParticipantFamilyMember.objects.create(
        guardian=other_participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_pin_set",
            "family_member_id": companion.pk,
            "family-pin": "864297",
            "family-pin_repeat": "864297",
        },
    )

    assert response.status_code == 200
    assert b"Begleitperson wurde nicht gefunden." in response.content
    companion.pin.refresh_from_db()
    assert companion.pin.pin_hash == ""


@pytest.mark.django_db
def test_companion_cannot_set_pin_for_another_companion_of_same_guardian(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    authenticated_companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    target_companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Katherine",
        last_name="Johnson",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    target_companion.pin.set_pin("1357")
    target_companion.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    authenticate_kiosk_session(session, participant, family_member=authenticated_companion)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_pin_set",
            "family_member_id": target_companion.pk,
            "family-pin": "864297",
            "family-pin_repeat": "864297",
        },
    )

    assert response.status_code == 403
    target_companion.pin.refresh_from_db()
    assert target_companion.pin.check_pin("1357") is True
    assert target_companion.pin.check_pin("864297") is False


@pytest.mark.django_db
def test_companion_cannot_create_another_companion_for_guardian(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    authenticated_companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    authenticate_kiosk_session(session, participant, family_member=authenticated_companion)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_create",
            "family-first_name": "Katherine",
            "family-last_name": "Johnson",
            "family-role": ParticipantFamilyMember.Role.COMPANION,
            "family-pin": "864297",
            "family-pin_repeat": "864297",
        },
    )

    assert response.status_code == 403
    assert not ParticipantFamilyMember.objects.filter(
        guardian=participant,
        first_name="Katherine",
        last_name="Johnson",
    ).exists()


@pytest.mark.django_db
def test_kiosk_participant_can_change_own_pin_and_must_log_in_again(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "2468",
            "pin-pin": "864297",
            "pin-pin_repeat": "864297",
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("kiosk-login")
    participant.pin.refresh_from_db()
    assert participant.pin.check_pin("864297") is True
    assert participant.pin.check_pin("246813") is False
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session
    assert KIOSK_FAMILY_MEMBER_SESSION_KEY not in kiosk_client.session


@pytest.mark.django_db
def test_kiosk_companion_can_change_only_own_pin(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("9753")
    participant.pin.save()
    companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    companion.pin.set_pin("2468")
    companion.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    authenticate_kiosk_session(session, participant, family_member=companion)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "2468",
            "pin-pin": "864297",
            "pin-pin_repeat": "864297",
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("kiosk-login")
    companion.pin.refresh_from_db()
    participant.pin.refresh_from_db()
    assert companion.pin.check_pin("864297") is True
    assert participant.pin.check_pin("9753") is True


@pytest.mark.django_db
def test_kiosk_pin_change_rejects_wrong_current_pin_and_counts_attempt(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "9999",
            "pin-pin": "864297",
            "pin-pin_repeat": "864297",
        },
    )

    assert response.status_code == 200
    assert "Die aktuelle PIN ist nicht korrekt." in response.content.decode("utf-8")
    dialog = re.search(rb'<dialog\b(?=[^>]*\sid="pin-change-dialog")[^>]*>', response.content)
    assert dialog is not None
    assert re.search(rb"\sdata-auto-open-dialog(?=[\s=>])", dialog.group())
    participant.pin.refresh_from_db()
    assert participant.pin.failed_attempts == 1
    assert participant.pin.check_pin("2468") is True
    assert KIOSK_PARTICIPANT_SESSION_KEY in kiosk_client.session


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("new_pin", "pin_repeat", "error_text"),
    [
        ("123456", "123456", "sicherere PIN"),
        ("abcd", "abcd", "6 bis 10 Ziffern"),
        ("123", "123", "6 bis 10 Ziffern"),
        ("12345678901", "12345678901", "6 bis 10 Ziffern"),
        ("246813", "246813", "von der aktuellen PIN unterscheiden"),
        ("864297", "975319", "PINs stimmen nicht überein"),
    ],
)
def test_kiosk_pin_change_rejects_invalid_new_pin(kiosk_client, new_pin, pin_repeat, error_text):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("246813")
    participant.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "246813",
            "pin-pin": new_pin,
            "pin-pin_repeat": pin_repeat,
        },
    )

    assert response.status_code == 200
    assert error_text in response.content.decode("utf-8")
    participant.pin.refresh_from_db()
    assert participant.pin.check_pin("246813") is True
    assert KIOSK_PARTICIPANT_SESSION_KEY in kiosk_client.session


@pytest.mark.django_db
def test_kiosk_pin_change_is_available_after_camp(kiosk_client):
    camp = CampFactory(
        is_active=True,
        starts_on=timezone.localdate() - timedelta(days=2),
        ends_on=timezone.localdate() - timedelta(days=1),
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "2468",
            "pin-pin": "864297",
            "pin-pin_repeat": "864297",
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("kiosk-login")
    participant.pin.refresh_from_db()
    assert participant.pin.check_pin("864297") is True


@pytest.mark.django_db
def test_kiosk_home_renders_own_pin_change_dialog(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"Eigene PIN \xc3\xa4ndern" in response.content
    assert b'id="pin-change-dialog"' in response.content
    assert b'name="pin-current_pin"' in response.content


@pytest.mark.django_db
def test_kiosk_pin_change_rejects_when_locked_out(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.failed_attempts = participant.pin.MAX_FAILED_ATTEMPTS
    participant.pin.locked_until = timezone.now() + timedelta(minutes=5)
    participant.pin.save()

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "2468",
            "pin-pin": "864297",
            "pin-pin_repeat": "864297",
        },
    )

    assert response.status_code == 200
    assert "Zu viele Fehlversuche" in response.content.decode("utf-8")
    participant.pin.refresh_from_db()
    assert participant.pin.check_pin("864297") is False


@pytest.mark.django_db
def test_kiosk_pin_change_causes_lockout(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.save()

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    for _ in range(participant.pin.MAX_FAILED_ATTEMPTS):
        kiosk_client.post(
            reverse("kiosk-home"),
            {
                "action": "pin_change",
                "pin-current_pin": "9999",
                "pin-pin": "864297",
                "pin-pin_repeat": "864297",
            },
        )

    participant.pin.refresh_from_db()
    assert participant.pin.is_locked is True

    # Submitting with correct current_pin now still fails
    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "pin_change",
            "pin-current_pin": "2468",
            "pin-pin": "864297",
            "pin-pin_repeat": "864297",
        },
    )
    assert response.status_code == 200
    assert "Zu viele Fehlversuche" in response.content.decode("utf-8")


@pytest.mark.django_db
def test_companion_cannot_deactivate_guardians_family_member(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    authenticated_companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    target_family_member = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Katherine",
        last_name="Johnson",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    authenticate_kiosk_session(session, participant, family_member=authenticated_companion)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_deactivate",
            "family_member_id": target_family_member.pk,
        },
    )

    assert response.status_code == 403
    target_family_member.refresh_from_db()
    assert target_family_member.is_active is True


@pytest.mark.django_db
def test_companion_does_not_see_family_management(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    authenticated_companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Katherine",
        last_name="Johnson",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    authenticate_kiosk_session(session, participant, family_member=authenticated_companion)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b'name="action" value="family_member_pin_set"' not in response.content
    assert b'name="action" value="family_member_create"' not in response.content
    assert b'name="action" value="family_member_deactivate"' not in response.content
    assert b'data-dialog-target="family-management-dialog"' not in response.content


@pytest.mark.django_db
def test_kiosk_login_accepts_companion_pin_and_uses_guardian_session(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    companion.pin.set_pin("1234")
    companion.pin.save()

    response = kiosk_client.post(reverse("kiosk-login"), {"participant": f"family-{companion.pk}", "pin": "1234"})

    assert response.status_code == 302
    assert response["Location"] == reverse("kiosk-home")
    assert kiosk_client.session[KIOSK_PARTICIPANT_SESSION_KEY] == participant.pk
    assert kiosk_client.session[KIOSK_FAMILY_MEMBER_SESSION_KEY] == companion.pk


@pytest.mark.django_db
def test_kiosk_login_rejects_invalid_pin_for_existing_pin(kiosk_client):
    participant = ParticipantFactory(first_name="Grace", last_name="Hopper")
    participant.pin.set_pin("1234")
    participant.pin.save()

    response = kiosk_client.post(
        reverse("kiosk-login"), {"participant": f"participant-{participant.pk}", "pin": "9999"}
    )

    assert response.status_code == 200
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session
    assert KIOSK_PIN_SETUP_SESSION_KEY not in kiosk_client.session
    assert b"Teilnehmer oder PIN ist ung\xc3\xbcltig." in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("companion", [False, True])
def test_pin_budget_is_separate_for_each_source(kiosk_client, settings, companion):
    from django.test import RequestFactory

    from billing.kiosk_security import kiosk_client_key, reserve_kiosk_personal_pin_attempt

    participant = ParticipantFactory()
    person = participant
    if companion:
        person = ParticipantFamilyMember.objects.create(
            guardian=participant,
            first_name="Test",
            last_name="Gast",
            role=ParticipantFamilyMember.Role.COMPANION,
        )
    person.pin.set_pin("2468")
    person.pin.save()
    target = f"family-{person.pk}" if companion else f"participant-{person.pk}"
    key = kiosk_client_key(RequestFactory().get("/"))
    assert settings.KIOSK_PERSONAL_PIN_TARGET_MAX_ATTEMPTS < person.pin.MAX_FAILED_ATTEMPTS
    for _ in range(settings.KIOSK_PERSONAL_PIN_TARGET_MAX_ATTEMPTS):
        assert reserve_kiosk_personal_pin_attempt(key, target) is not None
    data = {"participant": target, "pin": "2468"}
    blocked = kiosk_client.post(reverse("kiosk-login"), data)
    assert blocked.status_code == 200
    assert b"Zu viele Fehlversuche" in blocked.content
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session
    person.pin.refresh_from_db()
    assert person.pin.failed_attempts == 0
    assert not person.pin.is_locked
    allowed = kiosk_client.post(reverse("kiosk-login"), data, REMOTE_ADDR="192.0.2.21")
    assert allowed.status_code == 302
    assert kiosk_client.session[KIOSK_PARTICIPANT_SESSION_KEY] == participant.pk
    if companion:
        assert kiosk_client.session[KIOSK_FAMILY_MEMBER_SESSION_KEY] == person.pk


@pytest.mark.django_db
def test_pin_source_budget_is_shared_and_expires(settings, monkeypatch):
    from billing.kiosk_security import release_kiosk_personal_pin_attempt, reserve_kiosk_personal_pin_attempt

    settings.KIOSK_PERSONAL_PIN_SOURCE_MAX_ATTEMPTS = 1
    marker = reserve_kiosk_personal_pin_attempt("source-a", "participant-1")
    assert marker is not None
    assert reserve_kiosk_personal_pin_attempt("source-a", "family-2") is None
    release_kiosk_personal_pin_attempt("source-a", "participant-1", marker)
    assert reserve_kiosk_personal_pin_attempt("source-a", "family-2") is not None
    later = timezone.now() + timedelta(seconds=settings.KIOSK_PERSONAL_PIN_ATTEMPT_WINDOW + 1)
    monkeypatch.setattr("billing.kiosk_security.timezone.now", lambda: later)
    assert reserve_kiosk_personal_pin_attempt("source-a", "family-2") is not None


@pytest.mark.django_db
def test_kiosk_login_locks_pin_after_repeated_failures(kiosk_client, settings):
    participant = ParticipantFactory(first_name="Grace", last_name="Hopper")
    participant.pin.set_pin("1234")
    participant.pin.save()

    # Prior failures count towards the global limit even when a client has capacity.
    remaining = settings.KIOSK_PERSONAL_PIN_TARGET_MAX_ATTEMPTS
    participant.pin.failed_attempts = participant.pin.MAX_FAILED_ATTEMPTS - remaining
    participant.pin.save()
    for _ in range(remaining):
        kiosk_client.post(reverse("kiosk-login"), {"participant": f"participant-{participant.pk}", "pin": "9999"})

    participant.pin.refresh_from_db()
    response = kiosk_client.post(
        reverse("kiosk-login"), {"participant": f"participant-{participant.pk}", "pin": "1234"}
    )

    assert participant.pin.is_locked is True
    assert response.status_code == 200
    assert b"Zu viele Fehlversuche" in response.content
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session


@pytest.mark.django_db
def test_kiosk_login_limits_one_source_across_multiple_targets(kiosk_client, settings):
    settings.KIOSK_PERSONAL_PIN_SOURCE_MAX_ATTEMPTS = 3
    camp = CampFactory(is_active=True)
    participants = [ParticipantFactory(camp=camp) for _ in range(4)]
    for participant in participants:
        participant.pin.set_pin("2468")
        participant.pin.save()
    attacker_client = kiosk_client.__class__(REMOTE_ADDR="192.0.2.10")

    for participant in participants[:3]:
        response = attacker_client.post(
            reverse("kiosk-login"), {"participant": f"participant-{participant.pk}", "pin": "9999"}
        )
        assert response.status_code == 200

    blocked_response = attacker_client.post(
        reverse("kiosk-login"), {"participant": f"participant-{participants[3].pk}", "pin": "2468"}
    )
    legitimate_response = kiosk_client.post(
        reverse("kiosk-login"), {"participant": f"participant-{participants[3].pk}", "pin": "2468"}
    )

    assert blocked_response.status_code == 200
    assert b"Zu viele Fehlversuche" in blocked_response.content
    assert KIOSK_PARTICIPANT_SESSION_KEY not in attacker_client.session
    assert legitimate_response.status_code == 302
    assert kiosk_client.session[KIOSK_PARTICIPANT_SESSION_KEY] == participants[3].pk


@pytest.mark.django_db
def test_kiosk_login_links_to_admin_interface(kiosk_client):
    response = kiosk_client.get(reverse("kiosk-login"))

    assert response.status_code == 200
    assert reverse("login").encode() in response.content
    assert b"Admin-Interface" in response.content
    content = response.content.decode()
    assert content.index("Teilnehmer auswählen") < content.index("Neu hier?")


@pytest.mark.django_db
def test_kiosk_home_hides_normal_admin_header_and_renders_drink_dialog_controls(kiosk_client, monkeypatch):
    user = UserFactory(username="admin", email="admin@example.test")
    kiosk_client.force_login(user)

    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    own_shift = Shift.objects.create(camp=camp, name="Eigener Dienst", date=date(2026, 7, 5), required_slots=2)
    ShiftAssignment.objects.create(shift=own_shift, participant=participant)
    open_shift = Shift.objects.create(camp=camp, name="Freier Dienst", date=date(2026, 7, 6))
    for _ in range(2):
        Charge.objects.create(
            participant=participant,
            kind=Charge.Kind.DRINK,
            description="Apfelschorle",
            quantity=Decimal("1.00"),
            unit_price=Decimal("2.50"),
            occurred_on=date(2026, 7, 28),
        )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Getränk",
        unit_price=Decimal("2.50"),
        is_default=True,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert response.context["next_open_shift"] == open_shift
    assert response.context["today_dinner"]["date"] == date(2026, 7, 5)
    assert f"?date=2026-07-06#shift-{open_shift.pk}".encode() in response.content
    assert b"admin@example.test" not in response.content
    assert b'action="/logout/"' not in response.content
    assert b'class="drink-card"' in response.content
    assert b'data-rule-id="' in response.content
    assert b'id="quick-dialog"' in response.content
    assert b'data-timeout-ms="120000"' not in response.content
    assert reverse("kiosk-logout").encode() in response.content
    assert "Förderung anwenden".encode() not in response.content
    assert b"Abrechnung ansehen" not in response.content
    assert "Details öffnen".encode() in response.content
    assert b'id="checkin-dialog"' in response.content
    assert b"data-open-checkin-dialog" in response.content
    assert b"data-open-kiosk-menu" in response.content
    assert b'id="kiosk-menu-dialog"' in response.content
    assert b"Brutto:" not in response.content
    assert b"Soll:" not in response.content
    assert b"28.07.2026" in response.content
    assert response.content.count(b"B#") >= 2


@pytest.mark.django_db
def test_pre_camp_kiosk_shows_only_identity_countdown_and_available_menu_areas(kiosk_client):
    camp = CampFactory(
        name="Leibertingen",
        year=2099,
        starts_on=date(2099, 7, 31),
        ends_on=date(2099, 8, 14),
    )
    inviter = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    ParticipantBookingLink.objects.create(
        inviter=inviter,
        invitee=participant,
        status=ParticipantBookingLink.Status.PENDING,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "data-pre-camp-overview" in content
    assert "Ada Lovelace" in content
    assert "bis Lagerbeginn" in content
    assert '<div class="kiosk-masonry" data-kiosk-masonry>' not in content
    assert "Aktuelle Abrechnung" not in content
    assert "Dein geplanter Anmeldezeitraum" not in content

    menu = content.split('<nav class="kiosk-menu" aria-label="Kiosk-Bereiche">', maxsplit=1)[1].split(
        "</nav>", maxsplit=1
    )[0]
    for available_area in ("Familie", "Partner &amp; Aktivitäten", "Hilfe", "Kontakt Lagerleitung"):
        assert available_area in menu
    for unavailable_area in (
        "Abendessen (Kalender)",
        "Letzte Schnellbuchungen",
        "Gemeinschaftsausgaben",
        "Benachrichtigungen",
    ):
        assert unavailable_area not in menu

    partner_response = kiosk_client.get(reverse("kiosk-partner-activity"))
    partner_content = partner_response.content.decode("utf-8")
    assert partner_response.status_code == 200
    assert "Grace Hopper" in partner_content
    assert 'value="booking_link_accept"' in partner_content
    assert 'value="booking_link_decline"' in partner_content


@pytest.mark.django_db
def test_pre_camp_kiosk_rejects_operational_posts(kiosk_client):
    camp = CampFactory(
        year=2099,
        starts_on=date(2099, 7, 31),
        ends_on=date(2099, 8, 14),
    )
    participant = ParticipantFactory(camp=camp)
    rule = PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Wasser",
        unit_price=Decimal("1.50"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": rule.pk,
            "quick-quantity": 1,
        },
        follow=True,
    )

    assert response.status_code == 200
    assert "Diese Funktion ist erst ab Lagerbeginn verfügbar." in response.content.decode("utf-8")
    assert not Charge.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_pre_camp_kiosk_login_uses_compact_layout(kiosk_client):
    CampFactory(
        year=2099,
        starts_on=date(2099, 7, 31),
        ends_on=date(2099, 8, 14),
    )

    response = kiosk_client.get(reverse("kiosk-login"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "kiosk-login-shell--pre-camp" in content
    assert "data-pre-camp-countdown" in content


@pytest.mark.django_db
def test_kiosk_checkin_targets_include_linked_household(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    linked = ParticipantFactory(camp=camp, first_name="Grace", last_name="B")
    linked_companion = ParticipantFamilyMember.objects.create(
        guardian=linked,
        first_name="Alan",
        last_name="B",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    linked_child = ParticipantFamilyMember.objects.create(
        guardian=linked,
        first_name="Kind",
        last_name="B",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    ParticipantBookingLink.objects.create(
        inviter=participant,
        invitee=linked,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert [target["token"] for target in response.context["checkin_participants"]] == [
        f"participant-{participant.pk}",
        f"participant-{linked.pk}",
        f"family-{linked_companion.pk}",
        f"family-{linked_child.pk}",
    ]


@pytest.mark.django_db
def test_kiosk_checkin_updates_linked_participant_dates(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    linked = ParticipantFactory(camp=camp, first_name="Grace", last_name="B")
    ParticipantBookingLink.objects.create(
        inviter=participant,
        invitee=linked,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    linked_token = f"participant-{linked.pk}"
    checkin_state_tokens = _checkin_state_tokens(kiosk_client)

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "checkin",
            "checkin_target": [linked_token],
            f"arrival_date_{linked_token}": "2026-07-03",
            f"departure_date_{linked_token}": "2026-07-09",
            f"checkin_state_{linked_token}": checkin_state_tokens[linked_token],
        },
    )

    assert response.status_code == 302
    linked.refresh_from_db()
    assert linked.arrival_date == date(2026, 7, 3)
    assert linked.departure_date == date(2026, 7, 9)
    assert linked.booked_nights == 6


@pytest.mark.django_db
def test_kiosk_checkin_rejects_unlinked_participant(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    unlinked = ParticipantFactory(camp=camp, first_name="Grace", last_name="B")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "checkin",
            "checkin_target": [f"participant-{unlinked.pk}"],
            f"arrival_date_participant-{unlinked.pk}": "2026-07-02",
            f"departure_date_participant-{unlinked.pk}": "2026-07-10",
        },
    )

    assert response.status_code == 200
    unlinked.refresh_from_db()
    assert unlinked.arrival_date is None
    assert unlinked.departure_date is None
    assert "Ein Teilnehmer darf über diesen Kiosk nicht bearbeitet werden.".encode() in response.content


@pytest.mark.django_db
def test_kiosk_checkin_rejects_departure_before_arrival(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    participant_token = f"participant-{participant.pk}"
    checkin_state_tokens = _checkin_state_tokens(kiosk_client)

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "checkin",
            "checkin_target": [participant_token],
            f"arrival_date_{participant_token}": "2026-07-10",
            f"departure_date_{participant_token}": "2026-07-02",
            f"checkin_state_{participant_token}": checkin_state_tokens[participant_token],
        },
    )

    assert response.status_code == 200
    participant.refresh_from_db()
    assert participant.arrival_date is None
    assert participant.departure_date is None
    assert "Die Abreise für Ada A muss nach der Anreise liegen.".encode() in response.content


@pytest.mark.django_db
def test_kiosk_checkin_rejects_tampered_original_state(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    participant_token = f"participant-{participant.pk}"
    checkin_state_tokens = _checkin_state_tokens(kiosk_client)

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "checkin",
            "checkin_target": [participant_token],
            f"arrival_date_{participant_token}": "2026-07-02",
            f"departure_date_{participant_token}": "2026-07-10",
            f"checkin_state_{participant_token}": (checkin_state_tokens[participant_token] + "tampered"),
        },
    )

    participant.refresh_from_db()
    assert response.status_code == 200
    assert participant.arrival_date is None
    assert participant.departure_date is None
    assert "Die Check-in-Daten konnten nicht bestätigt werden." in response.content.decode("utf-8")


@pytest.mark.django_db
def test_kiosk_checkin_updates_companion_and_child_targets(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="A",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    child = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Kind",
        last_name="A",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    companion_token = f"family-{companion.pk}"
    child_token = f"family-{child.pk}"
    checkin_state_tokens = _checkin_state_tokens(kiosk_client)

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "checkin",
            "checkin_target": [companion_token, child_token],
            f"arrival_date_{companion_token}": "2026-07-02",
            f"departure_date_{companion_token}": "2026-07-10",
            f"checkin_state_{companion_token}": checkin_state_tokens[companion_token],
            f"arrival_date_{child_token}": "2026-07-03",
            f"departure_date_{child_token}": "2026-07-09",
            f"checkin_state_{child_token}": checkin_state_tokens[child_token],
        },
    )

    assert response.status_code == 302
    companion.refresh_from_db()
    child.refresh_from_db()
    assert companion.arrival_date == date(2026, 7, 2)
    assert companion.departure_date == date(2026, 7, 10)
    assert child.arrival_date == date(2026, 7, 3)
    assert child.departure_date == date(2026, 7, 9)


@pytest.mark.django_db
def test_kiosk_home_checkin_dialog_lists_companion_and_child(kiosk_client, monkeypatch):
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="A",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Kind",
        last_name="A",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode()
    checkin_dialog = content[content.index('id="checkin-dialog"') :]
    assert "Grace A" in checkin_dialog
    assert "Kind A" in checkin_dialog


@pytest.mark.django_db
def test_kiosk_home_shows_leadership_contact_button(kiosk_client):
    camp = CampFactory()
    admin_user = UserFactory(username="leitung", email="leitung@example.test")
    admin_user.is_superuser = True
    admin_user.save()
    UserProfile.objects.create(user=admin_user, phone="0123 / 456")
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"Kontakt Lagerleitung" in response.content
    assert response.content.count(b"Kontakt Lagerleitung") == 2
    assert b"leitung@example.test" in response.content
    assert b'href="tel:0123456"' in response.content
    assert b"0123 / 456" in response.content


@pytest.mark.django_db
def test_kiosk_home_renders_balance_with_correct_signs(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    Payment.objects.create(participant=participant, amount=Decimal("15.00"), paid_on=date(2026, 7, 1))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"+15,00 \xe2\x82\xac" in response.content


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("paid", "label", "amount"),
    [("0.00", "Offener Betrag", "-3,00 €"), ("3.00", "Ausgeglichen", "0,00 €"), ("10.00", "Guthaben", "+7,00 €")],
)
def test_kiosk_balance_names_and_signs_match_on_home_and_invoice(kiosk_client, paid, label, amount):
    participant = ParticipantFactory(camp=CampFactory(show_kiosk_invoices=True))
    Charge.objects.create(
        participant=participant, kind=Charge.Kind.DRINK, description="Schorle", quantity=2, unit_price=Decimal("1.50")
    )
    if Decimal(paid):
        Payment.objects.create(participant=participant, amount=Decimal(paid), paid_on=timezone.localdate())
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    html = response.content.decode()
    home = html.split('class="kiosk-balance"', 1)[1].split("</div>", 1)[0]
    detail = html.split("kiosk-dialog-summary__row--total", 1)[1].split("</div>", 1)[0]
    for section in (home, detail):
        assert f">{label}<" in section
        assert amount in section


@pytest.mark.django_db
def test_kiosk_shared_expense_upload_storage_failure_is_a_form_error(kiosk_client, monkeypatch):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    def fail_storage_save(*args, **kwargs):
        raise OSError("media storage unavailable")

    monkeypatch.setattr("django.core.files.storage.FileSystemStorage.save", fail_storage_save)
    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": SimpleUploadedFile("rechnung.pdf", _synthetic_receipt_pdf(), content_type="application/pdf"),
        },
    )

    assert response.status_code == 200
    assert b"Rechnungsbeleg konnte nicht gespeichert werden" in response.content
    assert not Expense.objects.filter(participant=participant, description="Schrauben").exists()


@pytest.mark.django_db
def test_kiosk_receipt_upload_accepts_exact_remaining_quotas_and_records_size(kiosk_client, settings):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    other_camp = CampFactory(name="Archiv", is_active=False)
    other_participant = ParticipantFactory(camp=other_camp)
    receipt_content = _synthetic_receipt_pdf()
    ExpenseFactory(
        camp=camp,
        participant=participant,
        status=Expense.Status.APPROVED,
        receipt="receipts/existing.pdf",
        receipt_size=10,
    )
    ExpenseFactory(
        camp=other_camp,
        participant=other_participant,
        receipt="receipts/other-camp.pdf",
        receipt_size=len(receipt_content) * 10,
    )
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = len(receipt_content) + 10
    settings.EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES = len(receipt_content) + 10
    settings.EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT = 2
    settings.KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = 1
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": SimpleUploadedFile("rechnung.pdf", receipt_content, content_type="application/pdf"),
        },
    )

    assert response.status_code == 302
    expense = Expense.objects.get(participant=participant, description="Schrauben")
    try:
        assert expense.receipt_size == len(receipt_content)
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
def test_kiosk_receipt_upload_rejects_participant_byte_quota_without_side_effects(
    kiosk_client, monkeypatch, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    ExpenseFactory(
        camp=camp,
        participant=participant,
        status=Expense.Status.APPROVED,
        receipt="receipts/existing.pdf",
        receipt_size=10,
    )
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 10 * 1024 * 1024
    settings.EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES = 10
    settings.EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT = 100
    settings.KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = 25
    notifications = []
    monkeypatch.setattr("billing.views.notify_expense_submitted", notifications.append)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Weiterer Beleg",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": SimpleUploadedFile("rechnung.pdf", _synthetic_receipt_pdf(), content_type="application/pdf"),
        },
    )

    assert response.status_code == 200
    assert b"Speicherlimit f\xc3\xbcr Rechnungsbelege ist erreicht" in response.content
    assert Expense.objects.filter(participant=participant).count() == 1
    assert not any(item.is_file() for item in tmp_path.rglob("*"))
    assert notifications == []


@pytest.mark.django_db
def test_kiosk_receipt_upload_rejects_camp_byte_quota_across_participants(kiosk_client, settings):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    other_participant = ParticipantFactory(camp=camp)
    ExpenseFactory(
        camp=camp,
        participant=other_participant,
        status=Expense.Status.APPROVED,
        receipt="receipts/existing.pdf",
        receipt_size=10,
    )
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 10
    settings.EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES = 10 * 1024 * 1024
    settings.EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT = 100
    settings.KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = 25
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Weiterer Beleg",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": SimpleUploadedFile("rechnung.pdf", _synthetic_receipt_pdf(), content_type="application/pdf"),
        },
    )

    assert response.status_code == 200
    assert b"Speicherlimit f\xc3\xbcr Rechnungsbelege ist erreicht" in response.content
    assert not Expense.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_receipt_upload_rejects_participant_file_count_quota(kiosk_client, settings):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    ExpenseFactory(
        camp=camp,
        participant=participant,
        status=Expense.Status.APPROVED,
        receipt="receipts/existing.pdf",
        receipt_size=1,
    )
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 10 * 1024 * 1024
    settings.EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES = 10 * 1024 * 1024
    settings.EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT = 1
    settings.KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = 25
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Weiterer Beleg",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": SimpleUploadedFile("rechnung.pdf", _synthetic_receipt_pdf(), content_type="application/pdf"),
        },
    )

    assert response.status_code == 200
    assert b"Speicherlimit f\xc3\xbcr Rechnungsbelege ist erreicht" in response.content
    assert Expense.objects.filter(participant=participant).count() == 1


@pytest.mark.django_db
def test_kiosk_shared_expense_rejects_pending_request_limit_without_notification(kiosk_client, monkeypatch, settings):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    ExpenseFactory(camp=camp, participant=participant, status=Expense.Status.PENDING, receipt=None)
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 10 * 1024 * 1024
    settings.EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES = 10 * 1024 * 1024
    settings.EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT = 100
    settings.KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = 1
    notifications = []
    monkeypatch.setattr("billing.views.notify_expense_submitted", notifications.append)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Weiterer Antrag",
            "amount": "12.50",
            "paid_on": "2026-07-01",
        },
    )

    assert response.status_code == 200
    assert b"bereits zu viele offene Antr\xc3\xa4ge" in response.content
    assert Expense.objects.filter(participant=participant).count() == 1
    assert notifications == []


@pytest.mark.django_db
def test_shared_expense_rechecks_feature_under_camp_lock_before_save_or_notification(kiosk_client, monkeypatch):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    calls = 0
    notifications = []

    def disable_after_lock(locked_camp, feature_id):
        nonlocal calls
        calls += 1
        return calls == 1

    monkeypatch.setattr("billing.views.feature_enabled", disable_after_lock)
    monkeypatch.setattr("billing.views.notify_expense_submitted", notifications.append)

    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2026-07-01",
        },
    )

    assert response.status_code == 403
    assert not Expense.objects.filter(participant=participant, description="Schrauben").exists()
    assert notifications == []


@pytest.mark.django_db
def test_kiosk_shared_expense_upload_shows_receipt_link_and_serves_file(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    receipt_content = _synthetic_receipt_pdf()
    receipt = SimpleUploadedFile("rechnung.pdf", receipt_content, content_type="application/pdf")
    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": receipt,
        },
    )

    assert response.status_code == 302
    expense = Expense.objects.get(participant=participant, description="Schrauben")
    try:
        from billing.receipt_storage import is_encrypted_receipt_payload

        assert re.fullmatch(r"receipts/[0-9a-f]{32}\.pdf", expense.receipt.name)
        assert "rechnung" not in expense.receipt.name

        receipt_url = reverse("expense-receipt", args=[expense.pk])
        home_response = kiosk_client.get(reverse("kiosk-home"))
        assert home_response.status_code == 200
        assert b"Beleg" in home_response.content
        assert receipt_url.encode() in home_response.content

        receipt_path = Path(expense.receipt.path)
        assert receipt_path.exists()
        raw_disk_bytes = receipt_path.read_bytes()
        assert is_encrypted_receipt_payload(raw_disk_bytes)
        assert receipt_content not in raw_disk_bytes

        file_response = kiosk_client.get(receipt_url)
        assert file_response.status_code == 200
        assert b"".join(file_response.streaming_content) == receipt_content
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("route_name", "home_route_name"),
    [
        ("kiosk-shared-expense-request", "kiosk-home"),
        ("central-kiosk-shared-expense-request", "central-kiosk-home"),
    ],
)
def test_pre_camp_kiosk_shared_expense_posts_cannot_create_expenses(kiosk_client, route_name, home_route_name):
    camp = CampFactory(
        year=2099,
        starts_on=date(2099, 7, 31),
        ends_on=date(2099, 8, 14),
    )
    participant = ParticipantFactory(camp=camp)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse(route_name),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2099-08-01",
        },
    )

    assert response.status_code == 302
    assert response.url == reverse(home_route_name)
    assert not Expense.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_shared_expense_upload_rejects_unsupported_receipt_type(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    receipt = SimpleUploadedFile("rechnung.txt", b"not a receipt", content_type="text/plain")
    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": receipt,
        },
    )

    assert response.status_code == 200
    assert not Expense.objects.filter(participant=participant, description="Schrauben").exists()
    assert b"Erlaubte Dateitypen" in response.content


@pytest.mark.django_db
def test_kiosk_shared_expense_upload_rejects_oversized_receipt(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    receipt = SimpleUploadedFile("rechnung.pdf", b"x" * (5 * 1024 * 1024 + 1), content_type="application/pdf")
    response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {
            "category": "Verbrauchsmaterial",
            "description": "Schrauben",
            "amount": "12.50",
            "paid_on": "2026-07-01",
            "receipt": receipt,
        },
    )

    assert response.status_code == 200
    assert not Expense.objects.filter(participant=participant, description="Schrauben").exists()
    assert "höchstens 5 MB".encode() in response.content


@pytest.mark.django_db
def test_kiosk_expense_receipt_rejects_other_participants(kiosk_client):
    camp = CampFactory()
    viewer = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    owner = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    expense = ExpenseFactory(
        participant=owner,
        camp=camp,
        description="Fremder Beleg",
        receipt=SimpleUploadedFile("fremd.pdf", b"private receipt", content_type="application/pdf"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, viewer)
    session.save()

    try:
        response = kiosk_client.get(reverse("expense-receipt", args=[expense.pk]))

        assert response.status_code == 404
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
def test_kiosk_owner_gets_not_found_for_expense_without_receipt(kiosk_client):
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    expense = ExpenseFactory(participant=participant, camp=camp, receipt=None)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("expense-receipt", args=[expense.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_kiosk_home_sorts_shared_expense_cards_by_status_and_recency(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    approved = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Genehmigter Einkauf",
        status=Expense.Status.APPROVED,
    )
    rejected = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Abgelehnter Einkauf",
        status=Expense.Status.REJECTED,
    )
    pending_older = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Alter offener Einkauf",
        status=Expense.Status.PENDING,
    )
    pending_newer = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Neuer offener Einkauf",
        status=Expense.Status.PENDING,
    )
    Expense.objects.filter(pk=pending_older.pk).update(created_at=timezone.now() - timedelta(days=2))
    Expense.objects.filter(pk=pending_newer.pk).update(created_at=timezone.now() - timedelta(days=1))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert [expense.pk for expense in response.context["participant_expenses"]] == [
        pending_newer.pk,
        pending_older.pk,
        rejected.pk,
        approved.pk,
    ]


@pytest.mark.django_db
def test_kiosk_home_renders_shared_expense_cards_with_receipt_and_rejection_details(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    rejected = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Grillgut für alle mit einer langen Beschreibung",
        amount=Decimal("42.00"),
        paid_on=date(2026, 7, 2),
        status=Expense.Status.REJECTED,
        rejection_reason="Der Beleg ist nicht lesbar.",
    )
    pending = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Getränkekisten",
        amount=Decimal("18.50"),
        paid_on=date(2026, 7, 3),
        status=Expense.Status.PENDING,
        receipt=SimpleUploadedFile("kisten.pdf", b"receipt", content_type="application/pdf"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    try:
        response = kiosk_client.get(reverse("kiosk-home"))

        assert response.status_code == 200
        content = response.content
        assert content.count(b'class="shared-expense-card"') == 2
        assert f'data-expense-id="{rejected.pk}"'.encode() in content
        assert "Grillgut für alle mit einer langen Beschreibung".encode() in content
        assert "42,00 €".encode() in content
        assert b'datetime="2026-07-02"' in content
        assert b"Kein Beleg" in content
        assert b"kiosk-status-text kiosk-status-text--danger" in content
        assert b"<summary>Ablehnungsgrund anzeigen</summary>" in content
        assert b"Der Beleg ist nicht lesbar." in content
        assert b"rejection-reason-dialog" not in content
        assert reverse("expense-receipt", args=[pending.pk]).encode() in content
    finally:
        pending.receipt.delete(save=False)


@pytest.mark.django_db
def test_kiosk_home_marks_image_receipts_for_internal_preview(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    expense = ExpenseFactory(
        participant=participant,
        camp=camp,
        description="Küche PNG",
        receipt=SimpleUploadedFile(
            "kueche.png",
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
            content_type="image/png",
        ),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    try:
        response = kiosk_client.get(reverse("kiosk-home"))

        assert response.status_code == 200
        content = response.content
        assert b'data-receipt-preview="image"' in content
        assert 'data-receipt-alt="Küche PNG"'.encode() in content
        assert reverse("expense-receipt", args=[expense.pk]).encode() in content
    finally:
        expense.receipt.delete(save=False)


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "central-"])
def test_kiosk_dialogs_name_the_heading_and_keep_one_close_outside_the_scroller(kiosk_client, prefix):
    today = timezone.localdate()
    camp = CampFactory(starts_on=today, ends_on=today + timedelta(days=2), show_kiosk_invoices=True)
    CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="donations", defaults={"enabled": True})
    session = kiosk_client.session
    authenticate_kiosk_session(session, ParticipantFactory(camp=camp))
    session.save()
    response = kiosk_client.get(reverse(f"{prefix}kiosk-home"))
    assert response.status_code == 200
    dialogs = {
        match[1]: match[0]
        for match in re.finditer(r'<dialog[^>]*? id="([^"]+)".*?</dialog>', response.content.decode(), re.DOTALL)
    }
    for name in (
        "checkin",
        "quick",
        "food",
        "donate",
        "contact",
        "family",
        "family-management",
        "shared-expenses",
        "meal-calendar",
        "meal",
        "quick-bookings",
        "summary",
        "pin-change",
        "quick-cancel",
        "meal-retract",
        "kiosk-menu",
    ):
        dialog = dialogs[f"{name}-dialog"]
        assert f'aria-labelledby="{name}-dialog-title"' in dialog
        assert f'id="{name}-dialog-title"' in dialog
        assert dialog.count('aria-label="Schließen"') == 1, name
        assert '<svg aria-hidden="true"' in dialog
        content = "kiosk-menu" if name == "kiosk-menu" else "dialog-body"
        assert dialog.index('aria-label="Schließen"') < dialog.index(f'class="{content}'), name
    for name in ("checkin", "family", "meal", "pin-change", "donate"):
        assert ">Abbrechen</button>" in dialogs[f"{name}-dialog"]
    for name in ("meal", "pin-change"):
        assert dialogs[f"{name}-dialog"].count("data-dismiss-kiosk-dialog") == 2


@pytest.mark.django_db
def test_kiosk_home_renders_only_ordered_core_cards_and_menu_dialogs(kiosk_client, monkeypatch):
    monkeypatch.setattr(Participant, "target_shifts", property(lambda participant: 2))
    monkeypatch.setattr("billing.models.timezone.localdate", lambda: date(2026, 7, 5))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 14), show_kiosk_invoices=True)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    inviter = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    ParticipantBookingLink.objects.create(inviter=inviter, invitee=participant)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content
    assert b"data-kiosk-masonry" in content
    card_markers = [
        b'data-kiosk-card="drinks"',
        b'data-kiosk-card="food"',
        b'data-kiosk-card="shifts"',
        b'data-kiosk-card="check-in"',
    ]
    positions = [content.index(marker) for marker in card_markers]
    assert positions == sorted(positions)
    assert positions[1] < content.index(b'class="kiosk-summary-card__value') < positions[2]
    assert content.count(b'id="kiosk-home-shift-progress"') == 1
    summary_action = content.index(b"data-open-summary-dialog")
    summary_dialog = content.index(b'id="summary-dialog"')
    assert summary_action < summary_dialog
    assert b"Aktuelle Abrechnung" in content[summary_dialog:]
    assert content.count(b"data-kiosk-card=") == 4
    food_card_end = content.index(b"</section>", positions[1])
    food_card = content[positions[1] : food_card_end]
    assert b'data-dialog-target="meal-calendar-dialog"' in food_card
    assert b'data-dialog-target="breakfast-meal-calendar"' not in food_card
    assert b">Verpflegung buchen</h2>" in food_card
    for dialog_id in (
        b"kiosk-menu-dialog",
        b"meal-calendar-dialog",
        b"quick-bookings-dialog",
        b"shared-expenses-dialog",
        b"family-management-dialog",
    ):
        assert b'id="' + dialog_id + b'"' in content
    assert b'id="booking-links-dialog"' not in content
    assert "Noch keine Anträge eingereicht.".encode() in content


@pytest.mark.django_db
def test_kiosk_home_shows_order_sent_for_next_day(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 10, 30))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 3),
        meal_booking_cutoff_time=time(12, 0),
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    MealOrder.objects.create(camp=camp, meal_date=date(2026, 7, 2))
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"Die Bestellung wurde abgeschickt." in response.content
    content = response.content.decode()
    next_day_start = content.index('data-open-meal-day-detail="meal-day-detail-2026-07-02"')
    next_day_end = content.index("</button>", next_day_start)
    assert "Geschlossen" in content[next_day_start:next_day_end]
    assert 'data-meal-date="2026-07-02"' not in content


@pytest.mark.django_db
def test_kiosk_home_does_not_show_not_sent_order_as_dispatched(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 10, 30))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp)
    MealOrder.objects.create(camp=camp, meal_date=date(2026, 7, 2), is_sent=False)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"Die Bestellung wurde abgeschickt." not in response.content
    assert b"bis zur manuellen Sperre m\xc3\xb6glich" in response.content


@pytest.mark.django_db
def test_kiosk_rejects_meal_booking_after_order_was_sent(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 10, 30))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 2),
        meal_booking_cutoff_time=time(14, 45),
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    meal_date = date(2026, 7, 2)
    MealOrder.objects.create(camp=camp, meal_date=meal_date)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": [meal_date.isoformat()],
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": [f"participant-{participant.pk}"],
            f"meal-variant-participant-{participant.pk}": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert "Die Bestellung für 02.07.2026 wurde bereits abgeschickt.".encode() in response.content
    assert not MealSignup.objects.filter(participant=participant, meal_date=meal_date).exists()


@pytest.mark.django_db
def test_kiosk_menu_explains_destinations_and_has_an_explicit_trigger(kiosk_client):
    participant = ParticipantFactory()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode()
    assert 'aria-controls="kiosk-menu-dialog"' in content
    assert 'aria-haspopup="dialog"' in content
    assert "Weitere Bereiche öffnen" in content
    assert "Abendessen (Kalender)" in content
    assert "Abendessen nach Lagertag buchen und verwalten." in content
    assert "Letzte Schnellbuchungen" in content
    assert "Getränke, Frühstück und Snacks prüfen oder stornieren." in content


@pytest.mark.django_db
def test_kiosk_home_shows_soft_meal_richtzeit_before_order_sent(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 10, 30))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(meal_booking_cutoff_time=time(14, 45))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"Die Richtzeit ist 14:45 Uhr" in response.content
    assert b"bis zur manuellen Sperre m\xc3\xb6glich" in response.content


@pytest.mark.django_db
def test_kiosk_meal_calendar_renders_all_camp_days_with_menu_and_participant_price(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 6, 30, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 3))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    MealPlanEntry.objects.create(
        camp=camp,
        meal_date=date(2026, 7, 2),
        meal=MealSignup.Meal.DINNER,
        description="Pasta mit Salat",
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode()
    calendar_start = content.index('<div class="meal-status-calendar"')
    calendar_end = content.index("</div>", calendar_start)
    status_calendar = content[calendar_start:calendar_end]
    assert 'data-meal-date="2026-07-01"' in content
    assert 'data-meal-date="2026-07-02"' in content
    assert 'data-meal-date="2026-07-03"' in content
    assert "Pasta mit Salat" in status_calendar
    assert "7,00 €" in status_calendar
    assert "Menü" in content
    assert "7,00 €" in content


@pytest.mark.django_db
def test_kiosk_meal_calendar_preloads_dinner_overrides_and_sent_orders(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(starts_on=fixed_now.date(), ends_on=fixed_now.date() + timedelta(days=6))
    participant = ParticipantFactory(camp=camp)
    MealBookingOverride.objects.create(
        camp=camp,
        meal_date=fixed_now.date() + timedelta(days=1),
        meal=MealSignup.Meal.DINNER,
        state=MealBookingOverride.State.CLOSED,
    )
    MealOrder.objects.create(camp=camp, meal_date=fixed_now.date() + timedelta(days=2), is_sent=True)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    with CaptureQueriesContext(connection) as queries:
        response = kiosk_client.get(reverse("kiosk-home"))

    override_queries = [query for query in queries if "billing_mealbookingoverride" in query["sql"]]
    sent_order_queries = [
        query for query in queries if "billing_mealorder" in query["sql"] and '"meal_date" IN' in query["sql"]
    ]
    assert response.status_code == 200
    assert len(override_queries) == 1
    assert len(sent_order_queries) == 1


@pytest.mark.django_db
def test_kiosk_meal_calendar_shows_closed_days_without_booking_action(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 2, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 3))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Geschlossen" in content
    assert "Nicht auswählbar" in content
    assert "Buchungen und Rücknahmen für 01.07.2026 sind geschlossen." in content
    assert 'data-meal-date="2026-07-01"' not in content
    assert 'data-meal-date="2026-07-03"' in content


@pytest.mark.django_db
def test_kiosk_home_keeps_manual_lock_hint_after_richtzeit(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 18, 30))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(meal_booking_cutoff_time=time(12, 0))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode()
    meal_section_start = content.index('id="meal-calendar-dialog"')
    assert "Richtzeit ist 12:00 Uhr" in content[meal_section_start:]
    assert "bis zur manuellen Sperre möglich" in content[meal_section_start:]
    assert "melde dich bitte bei der Lagerleitung" not in content[meal_section_start:]
    status_start = content.index("Die Richtzeit ist 12:00 Uhr")
    calendar_start = content.index('<div class="meal-status-calendar"')
    assert meal_section_start < status_start < calendar_start


@pytest.mark.django_db
def test_kiosk_meal_status_calendar_shows_day_states_and_detail_dialog(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 3))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    active_signup = MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 2),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
    )
    MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 3),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.VEGAN,
        status=MealSignup.Status.RETRACTED,
        retracted_at=timezone.now(),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    content = response.content.decode()
    assert response.status_code == 200
    assert content.count("meal-status-day") >= 3
    assert "meal-status-day meal-status-day--empty" in content
    assert "meal-status-day meal-status-day--booked" in content
    assert "meal-status-day meal-status-day--retracted" in content
    assert 'id="meal-day-detail-2026-07-02"' in content
    assert f'name="meal_signup_id" value="{active_signup.pk}"' in content
    assert "Gebucht für" in content
    assert "Ada Lovelace" in content
    assert "Essensanmeldungen</h2>" not in content
    assert "meal-signup-compact" not in content


@pytest.mark.django_db
@pytest.mark.parametrize("meal", [MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER])
@pytest.mark.parametrize(
    ("signup_status", "expected_owner_status"),
    [
        (MealSignup.Status.ACTIVE, "booked"),
        (MealSignup.Status.RETRACTED, "retracted"),
    ],
)
def test_kiosk_linked_meal_signup_does_not_set_current_calendar_status(
    kiosk_client, monkeypatch, meal, signup_status, expected_owner_status
):
    """A partner signup stays visible without changing the current account's calendar state."""
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    meal_date = date(2026, 7, 2)
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 3))
    owner = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    linked = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    ParticipantBookingLink.objects.create(
        inviter=owner,
        invitee=linked,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    signup = MealSignup.objects.create(
        participant=owner,
        meal_date=meal_date,
        meal=meal,
        variant=MealSignup.Variant.NORMAL,
        status=signup_status,
        retracted_at=timezone.now() if signup_status == MealSignup.Status.RETRACTED else None,
    )
    Charge.objects.create(
        participant=owner,
        kind=Charge.Kind.FOOD,
        description="Abendessen" if meal == MealSignup.Meal.DINNER else "Frühstück",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=meal_date,
    )

    session = kiosk_client.session
    authenticate_kiosk_session(session, linked)
    session.save()
    linked_response = kiosk_client.get(reverse("kiosk-home"))

    assert linked_response.status_code == 200
    calendar_key = "breakfast_calendar_days" if meal == MealSignup.Meal.BREAKFAST else "dinner_calendar_days"
    linked_days = linked_response.context[calendar_key]
    linked_day = next(day for day in linked_days if day["date"] == meal_date)
    linked_slot = linked_day["meals"][0]
    assert linked_slot["status"] == "empty"
    assert linked_day["linked_booking_count"] == (1 if signup_status == MealSignup.Status.ACTIVE else 0)
    if meal == MealSignup.Meal.DINNER:
        html = linked_response.content.decode()
        detail = html.split(f'id="meal-day-detail-{meal_date}"', 1)[1].split("</dialog>", 1)[0]
        assert "Eigenes Konto" in detail and "Ungebucht" in detail
        assert ("1 Buchung" in detail) == (signup_status == MealSignup.Status.ACTIVE)
    assert signup in linked_slot["signups"]
    assert signup in linked_response.context["meal_signups"]
    assert not Charge.objects.filter(participant=linked).exists()
    assert not MealSignup.objects.filter(participant=linked).exists()

    authenticate_kiosk_session(session, owner)
    session.save()
    owner_response = kiosk_client.get(reverse("kiosk-home"))
    owner_days = owner_response.context[calendar_key]
    owner_day = next(day for day in owner_days if day["date"] == meal_date)
    assert owner_day["meals"][0]["status"] == expected_owner_status
    assert owner_day["linked_booking_count"] == 0


@pytest.mark.django_db
def test_kiosk_own_active_signup_is_not_mixed_with_retracted_partner_signup(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    meal_date = date(2026, 7, 2)
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 3))
    owner = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    partner = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    ParticipantBookingLink.objects.create(
        inviter=owner,
        invitee=partner,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    MealSignup.objects.create(
        participant=owner,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        status=MealSignup.Status.ACTIVE,
    )
    partner_signup = MealSignup.objects.create(
        participant=partner,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        status=MealSignup.Status.RETRACTED,
        retracted_at=timezone.now(),
    )

    session = kiosk_client.session
    authenticate_kiosk_session(session, owner)
    session.save()
    response = kiosk_client.get(reverse("kiosk-home"))

    day = next(day for day in response.context["dinner_calendar_days"] if day["date"] == meal_date)
    slot = day["meals"][0]
    assert slot["status"] == "booked"
    assert partner_signup in slot["signups"]


@pytest.mark.django_db
def test_kiosk_meal_day_detail_opens_booking_for_the_selected_date(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    meal_date = date(2026, 7, 2)
    camp = CampFactory(
        starts_on=meal_date,
        ends_on=meal_date,
        allow_dinner_prebooking_before_camp=True,
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    MealPlanEntry.objects.create(
        camp=camp,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        description="Kartoffelsuppe mit Brot",
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    content = response.content.decode()
    detail_start = content.index('id="meal-day-detail-2026-07-02"')
    detail_end = content.index("</dialog>", detail_start)
    day_detail = content[detail_start:detail_end]
    assert response.status_code == 200
    assert "Essen für diesen Tag buchen" in day_detail
    assert "data-open-meal-dialog" in day_detail
    assert 'data-meal-date="2026-07-02"' in day_detail
    assert 'data-meal="dinner"' in day_detail
    assert 'data-meal-label="Abendessen"' in day_detail
    assert "Kartoffelsuppe mit Brot" in day_detail
    assert "Preis: 7,00 €" in day_detail
    assert 'id="meal-dialog-close"' in content
    assert "über “Essen buchen”" not in day_detail


@pytest.mark.django_db
def test_kiosk_meal_day_detail_uses_price_rule_name_and_shows_free_price(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    meal_date = date(2026, 7, 2)
    camp = CampFactory(
        starts_on=meal_date,
        ends_on=meal_date,
        allow_dinner_prebooking_before_camp=True,
    )
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        name="Kostenloses Abendessen",
        unit_price=Decimal("0.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    content = response.content.decode()
    detail_start = content.index('id="meal-day-detail-2026-07-02"')
    detail_end = content.index("</dialog>", detail_start)
    day_detail = content[detail_start:detail_end]
    assert response.status_code == 200
    assert "Kostenloses Abendessen" in day_detail
    assert "Preis: 0,00 €" in day_detail


@pytest.mark.django_db
def test_kiosk_meal_booking_dialog_shows_all_camp_days_with_prices(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 3))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Nudeln mit Salat",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    content = response.content.decode()
    assert response.status_code == 200
    assert 'class="meal-booking-calendar"' in content
    assert content.count("meal-booking-day") >= 3
    assert "Nudeln mit Salat" in content
    assert "7,00 €" in content
    assert 'data-meal-date-select="2026-07-02"' in content
    assert 'data-meal-date-select="2026-07-01"' in content
    assert 'data-meal-date-select="2026-07-01"' in content and "disabled" in content


@pytest.mark.django_db
def test_kiosk_meal_booking_dialog_keeps_child_only_price_day_selectable(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory(
        starts_on=date(2026, 7, 2),
        ends_on=date(2026, 7, 2),
        allow_dinner_prebooking_before_camp=True,
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace", is_child=False)
    ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Kind",
        last_name="Lovelace",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=True,
        applies_to_adults=False,
        name="Kinder-Abendessen",
        unit_price=Decimal("4.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    content = response.content.decode()
    assert response.status_code == 200
    assert 'data-meal-date="2026-07-02"' in content
    assert "Kinder-Abendessen" in content
    assert "4,00 €" in content


@pytest.mark.django_db
def test_kiosk_books_drink_with_camp_drink_price_and_subsidy_flag(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(
        camp=camp,
        first_name="Ada",
        last_name="Lovelace",
        is_youth_group=True,
        hilfssatz=Decimal("0.5000"),
        berufssatz=Decimal("0.3300"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Getränk",
        unit_price=Decimal("2.50"),
        foerdersatz=Decimal("1.0000"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": PriceRule.objects.get(camp=camp, kind=PriceRule.Kind.DRINK).pk,
            "quick-quantity": 2,
            "quick-booking-token": _rendered_quick_booking_token(kiosk_client),
        },
    )

    assert response.status_code == 302
    entry = Charge.objects.get(participant=participant, kind=Charge.Kind.DRINK)
    assert entry.description == "Getränk (Kiosk)"
    assert entry.position_report_description == "Getränk (Kiosk)"
    assert entry.quantity == Decimal("2.00")
    assert entry.unit_price == Decimal("2.50")
    assert entry.foerdersatz == Decimal("1.0000")
    assert entry.kiosk_booked_by == participant


@pytest.mark.django_db
def test_kiosk_quick_booking_token_is_one_time_but_fresh_render_allows_identical_booking(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    rule = PriceRuleFactory(camp=camp, kind=PriceRule.Kind.DRINK, name="Wasser", unit_price=Decimal("1.50"))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    first_render = kiosk_client.get(reverse("kiosk-home"))
    token_match = re.search(
        rb'name="quick-booking-token" value="([^"]+)"',
        first_render.content,
    )
    assert token_match is not None
    token = token_match.group(1).decode()
    payload = {
        "action": "quick",
        "quick-price_rule": rule.pk,
        "quick-quantity": 1,
        "quick-booking-token": token,
    }

    first_post = kiosk_client.post(reverse("kiosk-home"), payload)
    replay_post = kiosk_client.post(reverse("kiosk-home"), payload)
    changed_replay_post = kiosk_client.post(
        reverse("kiosk-home"),
        {**payload, "quick-quantity": 3},
    )

    assert first_post.status_code == 302
    assert replay_post.status_code == 302
    assert changed_replay_post.status_code == 302
    assert Charge.objects.filter(participant=participant, kind=Charge.Kind.DRINK).count() == 1
    charge = Charge.objects.get(participant=participant, kind=Charge.Kind.DRINK)
    assert charge.quantity == Decimal("1")

    fresh_render = kiosk_client.get(reverse("kiosk-home"))
    fresh_token = (
        re.search(
            rb'name="quick-booking-token" value="([^"]+)"',
            fresh_render.content,
        )
        .group(1)
        .decode()
    )
    fresh_payload = {**payload, "quick-booking-token": fresh_token}
    fresh_post = kiosk_client.post(reverse("kiosk-home"), fresh_payload)

    assert fresh_post.status_code == 302
    assert Charge.objects.filter(participant=participant, kind=Charge.Kind.DRINK).count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("token_mutation", ["tampered", "expired", "wrong_participant"])
def test_kiosk_quick_booking_rejects_invalid_one_time_tokens_without_charge(kiosk_client, token_mutation, monkeypatch):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    other_participant = ParticipantFactory(camp=camp)
    rule = PriceRuleFactory(camp=camp, kind=PriceRule.Kind.DRINK, name="Wasser", unit_price=Decimal("1.50"))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))
    token = re.search(rb'name="quick-booking-token" value="([^"]+)"', response.content).group(1).decode()
    if token_mutation == "tampered":
        token = f"{token}x"
    elif token_mutation == "expired":
        monkeypatch.setattr("billing.views.KIOSK_QUICK_BOOKING_TOKEN_MAX_AGE_SECONDS", 0)
    else:
        authenticate_kiosk_session(session, other_participant)
        session.save()

    post_response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": rule.pk,
            "quick-quantity": 1,
            "quick-booking-token": token,
        },
    )

    assert post_response.status_code == 200
    assert "Buchung konnte nicht verarbeitet werden" in post_response.content.decode()
    assert not Charge.objects.exists()


@pytest.mark.django_db
def test_companion_uses_own_booking_identity_but_guardian_pays_and_controls_targets(kiosk_client):
    camp = CampFactory()
    guardian = ParticipantFactory(camp=camp, first_name="Guardian", last_name="User")
    companion = ParticipantFamilyMember.objects.create(
        guardian=guardian,
        first_name="Companion",
        last_name="User",
        role=ParticipantFamilyMember.Role.COMPANION,
        is_youth_group=True,
    )
    rule = PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Begleitergetränk",
        unit_price=Decimal("2.50"),
        foerdersatz=Decimal("0.2500"),
        applies_to_adults=False,
        applies_to_children=False,
        applies_to_companions=True,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, guardian, family_member=companion)
    session.save()

    home_response = kiosk_client.get(reverse("kiosk-home"))

    assert [target["token"] for target in home_response.context["meal_targets"]] == [f"family-{companion.pk}"]
    assert [target["token"] for target in home_response.context["checkin_participants"]] == [f"family-{companion.pk}"]

    unauthorized_response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": rule.pk,
            "quick-quantity": 1,
            "quick-target": f"participant-{guardian.pk}",
            "quick-targets-submitted": "1",
        },
    )

    assert unauthorized_response.status_code == 200
    assert not Charge.objects.filter(participant=guardian, family_member=companion).exists()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": rule.pk,
            "quick-quantity": 1,
            "quick-target": f"family-{companion.pk}",
            "quick-booking-token": _rendered_quick_booking_token(kiosk_client),
        },
    )

    assert response.status_code == 302
    charge = Charge.objects.get(participant=guardian, family_member=companion)
    assert charge.kiosk_booked_by == guardian
    assert charge.foerdersatz == Decimal("0.2500")
    audit_log = KioskActionAuditLog.objects.get(charge=charge)
    assert audit_log.actor_participant == guardian
    assert audit_log.actor_family_member == companion


@pytest.mark.django_db
def test_kiosk_quick_booking_rejects_explicitly_empty_target_selection(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    rule = PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Wasser",
        unit_price=Decimal("1.50"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": rule.pk,
            "quick-quantity": 1,
            "quick-targets-submitted": "1",
        },
    )

    assert response.status_code == 200
    assert "Bitte mindestens eine Person auswählen." in response.content.decode("utf-8")
    assert not Charge.objects.exists()


@pytest.mark.django_db
def test_kiosk_can_cancel_own_quick_booking_within_cancel_window(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        kiosk_booked_by=participant,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 302
    charge.refresh_from_db()
    assert charge.deleted_at is not None
    assert charge.deleted_by is None
    original_day = timezone.localdate(charge.created_at)
    export = build_finance_export_data(camp=camp, period_start=original_day, period_end=timezone.localdate())
    assert sorted(row.amount for row in export.rows if row.reference == charge.booking_reference) == [
        Decimal("-1.50"),
        Decimal("1.50"),
    ]


@pytest.mark.django_db
def test_restoring_own_quick_cancel_preserves_each_cancellation_in_finance_export(kiosk_client, monkeypatch):
    from unittest.mock import MagicMock

    from django.contrib.admin import AdminSite
    from django.test import RequestFactory

    from billing.admin import ChargeAdmin
    from billing.models import BookingAuditLog
    from tests.factories import SuperUserFactory

    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    start = timezone.make_aware(datetime.combine(today, time(23, 56)))
    monkeypatch.setattr(timezone, "now", lambda: start)
    camp = CampFactory(starts_on=today, ends_on=tomorrow)
    participant = ParticipantFactory(camp=camp)
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        unit_price=Decimal("1.50"),
        occurred_on=today,
        kiosk_booked_by=participant,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    admin = ChargeAdmin(Charge, AdminSite())
    request = RequestFactory().post("/admin/billing/charge/")
    request.user = SuperUserFactory()
    request._messages = MagicMock()
    charges = Charge.objects.filter(pk=charge.pk)

    def export(first=today, last=tomorrow):
        return build_finance_export_data(camp=camp, period_start=first, period_end=last)

    # Both cancellations fall inside the original 15-minute window, across midnight.
    for cycle, minutes in enumerate((2, 7), start=1):
        cancel_time = start + timedelta(minutes=minutes)
        monkeypatch.setattr(timezone, "now", lambda now=cancel_time: now)
        response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})
        assert response.status_code == 302
        charge.refresh_from_db()
        assert charge.deleted_at == cancel_time
        assert not charge.kiosk_action_audit_logs.exists()
        cancelled = export()
        assert cancelled.totals["income"] == 0
        restore_time = cancel_time + timedelta(minutes=3)
        monkeypatch.setattr(timezone, "now", lambda now=restore_time: now)
        admin.restore_selected_charges(request, charges)
        restored = charge.audit_logs.filter(action=BookingAuditLog.Action.RESTORED).latest("pk")
        assert restored.before["deleted_at"] == cancel_time.astimezone(UTC).isoformat()
        data = export()
        assert len({row.id for row in data.rows}) == len(data.rows) == cycle * 2 + 1
        assert set(cancelled.rows).issubset(data.rows)
        assert data.totals["income"] == Decimal("1.50")
        assert data == export()
        assert export(today, today).totals["income"] == 0
        assert export(tomorrow, tomorrow).totals["income"] == Decimal("1.50")

    # A later admin deletion must not invalidate either earlier self-cancellation.
    admin.soft_delete_selected_charges(request, charges)
    assert export().totals["income"] == 0
    admin.restore_selected_charges(request, charges)
    assert export().totals["income"] == Decimal("1.50")
    assert len(export().rows) == 7


@pytest.mark.django_db
def test_kiosk_rejects_quick_booking_cancel_after_cancel_window(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        kiosk_booked_by=participant,
    )
    Charge.objects.filter(pk=charge.pk).update(created_at=timezone.now() - timedelta(minutes=16))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 200
    charge.refresh_from_db()
    assert charge.deleted_at is None


@pytest.mark.django_db
def test_kiosk_allows_quick_booking_cancel_after_charge_appeared_in_settlement_snapshot(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        occurred_on=timezone.localdate(),
        kiosk_booked_by=participant,
    )
    run = create_settlement_run(camp, UserFactory())
    snapshot = run.settlements.get(participant=participant)
    snapshot_data = snapshot.data
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 302
    charge.refresh_from_db()
    assert charge.deleted_at is not None
    snapshot.refresh_from_db()
    assert snapshot.data == snapshot_data


@pytest.mark.django_db
def test_kiosk_allows_quick_booking_cancel_when_charge_is_not_in_earlier_settlement_snapshot(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    create_settlement_run(camp, UserFactory())
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Frühstück (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("4.00"),
        occurred_on=timezone.localdate() + timedelta(days=1),
        kiosk_booked_by=participant,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 302
    charge.refresh_from_db()
    assert charge.deleted_at is not None


@pytest.mark.django_db
def test_kiosk_rejects_quick_booking_cancel_for_unrelated_participant(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    other = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    charge = Charge.objects.create(
        participant=other,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        kiosk_booked_by=other,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 200
    charge.refresh_from_db()
    assert charge.deleted_at is None


@pytest.mark.django_db
def test_kiosk_linked_quick_booking_can_be_cancelled_by_booking_participant(kiosk_client):
    camp = CampFactory()
    booker = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    linked = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    ParticipantBookingLink.objects.create(
        inviter=booker,
        invitee=linked,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    PriceRuleFactory(camp=camp, kind=PriceRule.Kind.DRINK, name="Wasser", unit_price=Decimal("1.50"))
    session = kiosk_client.session
    authenticate_kiosk_session(session, booker)
    session.save()
    kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": PriceRule.objects.get(camp=camp, kind=PriceRule.Kind.DRINK).pk,
            "quick-quantity": 1,
            "quick-target": [f"participant-{linked.pk}"],
            "quick-booking-token": _rendered_quick_booking_token(kiosk_client),
        },
    )
    charge = Charge.objects.get(participant=linked, kind=Charge.Kind.DRINK)

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 302
    charge.refresh_from_db()
    assert charge.kiosk_booked_by == booker
    assert charge.deleted_at is not None
    today = timezone.localdate(charge.deleted_at)
    data = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    assert sorted(row.amount for row in data.rows if row.reference == charge.booking_reference) == [
        Decimal("-1.50"),
        Decimal("1.50"),
    ]

    from unittest.mock import MagicMock

    from django.contrib.admin import AdminSite
    from django.test import RequestFactory

    from billing.admin import ChargeAdmin
    from tests.factories import SuperUserFactory

    request = RequestFactory().post("/admin/billing/charge/")
    request.user = SuperUserFactory()
    request._messages = MagicMock()
    ChargeAdmin(Charge, AdminSite()).restore_selected_charges(request, Charge.objects.filter(pk=charge.pk))
    restored = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    assert len(restored.rows) == 3
    assert restored.totals["income"] == Decimal("1.50")
    assert (
        kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk}).status_code == 302
    )
    replay = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    assert len({row.id for row in replay.rows}) == len(replay.rows) == 4
    assert replay.totals["income"] == 0
    assert replay == build_finance_export_data(camp=camp, period_start=today, period_end=today)


@pytest.mark.django_db
def test_kiosk_billed_linked_participant_can_cancel_own_quick_booking(kiosk_client):
    camp = CampFactory()
    booker = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    linked = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    charge = Charge.objects.create(
        participant=linked,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk) für Grace Hopper",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        kiosk_booked_by=booker,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, linked)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "quick_cancel", "charge_id": charge.pk})

    assert response.status_code == 302
    charge.refresh_from_db()
    assert charge.deleted_at is not None


@pytest.mark.django_db
def test_kiosk_home_shows_quick_booking_cancel_action(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Frühstück (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("4.00"),
        kiosk_booked_by=participant,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Letzte Schnellbuchungen" in content
    assert "quick_cancel" in content
    assert "Stornieren" in content
    assert 'class="quick-booking-list"' in content
    assert "data-open-quick-cancel-dialog" in content
    assert 'id="quick-cancel-dialog"' in content


@pytest.mark.django_db
def test_kiosk_home_filters_quick_booking_list_to_kiosk_created_charges(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    quick_charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        kiosk_booked_by=participant,
    )
    for index in range(9):
        Charge.objects.create(
            participant=participant,
            kind=Charge.Kind.FOOD,
            description=f"Admin-Essen {index}",
            quantity=Decimal("1.00"),
            unit_price=Decimal("7.00"),
        )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert f'data-charge-id="{quick_charge.pk}"' in content
    assert content.count('name="action" value="quick_cancel"') == 1


@pytest.mark.django_db
def test_kiosk_meal_signup_ignores_client_price_tampering_and_uses_server_rule(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
        foerdersatz=Decimal("0"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    payload = {
        "action": "meal",
        "meal-meal_dates": date(2026, 7, 1).isoformat(),
        "meal-meal": MealSignup.Meal.DINNER,
        "meal-variant": MealSignup.Variant.NORMAL,
        "meal-unit_price": "0.01",
        "meal-foerdersatz": "100",
    }
    kiosk_client.post(reverse("kiosk-home"), payload)
    payload["meal-variant"] = MealSignup.Variant.VEGAN
    response = kiosk_client.post(reverse("kiosk-home"), payload)

    assert response.status_code == 302
    signup = MealSignup.objects.get(participant=participant)
    assert signup.variant == MealSignup.Variant.VEGAN
    charge = Charge.objects.get(participant=participant, kind=Charge.Kind.FOOD)
    assert charge.description == "Abendessen Abendessen"
    assert charge.unit_price == Decimal("7.00")
    assert signup.charge == charge


@pytest.mark.django_db
def test_kiosk_meal_signup_uses_date_specific_price_only_for_matching_date(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Abendessen",
        unit_price=Decimal("7.00"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        meal_date=date(2026, 7, 2),
        applies_to_children=False,
        applies_to_adults=True,
        name="Grillabend",
        unit_price=Decimal("9.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    normal_charge = Charge.objects.get(participant=participant, occurred_on=date(2026, 7, 1))
    assert normal_charge.description == "Standard Abendessen Abendessen"
    assert normal_charge.unit_price == Decimal("7.00")

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 2).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    special_charge = Charge.objects.get(participant=participant, occurred_on=date(2026, 7, 2))
    assert special_charge.description == "Grillabend Abendessen"
    assert special_charge.unit_price == Decimal("9.00")


@pytest.mark.django_db
def test_kiosk_books_multiple_meal_dates_and_targets_atomically(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    first_date = date(2026, 7, 1)
    second_date = date(2026, 7, 2)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=second_date)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    selected = ParticipantFactory(camp=camp, first_name="Grace", last_name="Hopper")
    unselected = ParticipantFactory(camp=camp, first_name="Katherine", last_name="Johnson")
    for linked in (selected, unselected):
        ParticipantBookingLink.objects.create(
            inviter=participant,
            invitee=linked,
            status=ParticipantBookingLink.Status.ACCEPTED,
        )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Abendessen",
        unit_price=Decimal("7.00"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        meal_date=second_date,
        applies_to_children=False,
        applies_to_adults=True,
        name="Grillabend",
        unit_price=Decimal("9.00"),
    )
    existing_charge = Charge.objects.create(
        participant=selected,
        kind=Charge.Kind.FOOD,
        description="Alte Buchung",
        quantity=1,
        unit_price=Decimal("6.00"),
        occurred_on=first_date,
    )
    existing_signup = MealSignup.objects.create(
        participant=selected,
        meal_date=first_date,
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=existing_charge,
    )
    untouched_signup = MealSignup.objects.create(
        participant=unselected,
        meal_date=second_date,
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": [first_date.isoformat(), second_date.isoformat()],
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": [f"participant-{participant.pk}", f"participant-{selected.pk}"],
            f"meal-variant-participant-{participant.pk}": MealSignup.Variant.VEGAN,
            f"meal-variant-participant-{selected.pk}": MealSignup.Variant.VEGAN,
        },
    )

    assert response.status_code == 302
    assert response["Location"] == f"{reverse('kiosk-home')}?dialog=meal-calendar"
    assert (
        MealSignup.objects.filter(
            participant__in=[participant, selected],
            meal_date__in=[first_date, second_date],
            status=MealSignup.Status.ACTIVE,
        ).count()
        == 4
    )
    existing_signup.refresh_from_db()
    existing_charge.refresh_from_db()
    untouched_signup.refresh_from_db()
    assert existing_signup.variant == MealSignup.Variant.VEGAN
    assert existing_charge.description == "Standard Abendessen Abendessen"
    assert existing_charge.unit_price == Decimal("7.00")
    assert untouched_signup.variant == MealSignup.Variant.NORMAL
    assert Charge.objects.get(participant=participant, occurred_on=second_date).unit_price == Decimal("9.00")
    assert Charge.objects.get(participant=selected, occurred_on=second_date).unit_price == Decimal("9.00")


@pytest.mark.django_db
def test_kiosk_rejects_entire_meal_batch_when_one_date_has_no_price(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    first_date = date(2026, 7, 1)
    second_date = date(2026, 7, 2)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=second_date)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        meal_date=first_date,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen erster Tag",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": [first_date.isoformat(), second_date.isoformat()],
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert b"02.07.2026" in response.content
    assert response.context["meal_dialog_open"] is True
    assert {day["date"] for day in response.context["meal_calendar_days"] if day["selected"]} == {
        first_date,
        second_date,
    }
    assert not MealSignup.objects.filter(participant=participant).exists()
    assert not Charge.objects.filter(participant=participant, kind=Charge.Kind.FOOD).exists()


@pytest.mark.django_db
def test_kiosk_rejects_entire_meal_batch_when_one_date_is_locked(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 10, 0))
    _freeze_meal_lock_time(monkeypatch, fixed_now)
    first_date = fixed_now.date()
    second_date = first_date + timedelta(days=1)
    camp = CampFactory(starts_on=first_date, ends_on=second_date)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    MealBookingOverride.objects.create(
        camp=camp,
        meal_date=second_date,
        meal=MealSignup.Meal.DINNER,
        state=MealBookingOverride.State.CLOSED,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": [first_date.isoformat(), second_date.isoformat()],
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert "Buchungen und Rücknahmen".encode() in response.content
    assert not MealSignup.objects.filter(participant=participant).exists()
    assert not Charge.objects.filter(participant=participant, kind=Charge.Kind.FOOD).exists()


@pytest.mark.django_db
def test_kiosk_normalizes_duplicate_meal_dates(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": [meal_date.isoformat(), meal_date.isoformat()],
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    assert MealSignup.objects.filter(participant=participant, meal_date=meal_date).count() == 1
    assert Charge.objects.filter(participant=participant, occurred_on=meal_date, kind=Charge.Kind.FOOD).count() == 1


@pytest.mark.django_db
def test_kiosk_rejects_meal_date_outside_configured_camp(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 3).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert "meal_dates" in response.context["meal_form"].errors
    assert not MealSignup.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_rejects_unknown_meal_target_without_partial_booking(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": meal_date.isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": [f"participant-{participant.pk}", "participant-999999"],
        },
    )

    assert response.status_code == 200
    assert "nicht verfügbar".encode() in response.content
    participant_target = next(
        target for target in response.context["meal_targets"] if target["token"] == f"participant-{participant.pk}"
    )
    assert participant_target["meal_selected"] is True
    assert not MealSignup.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_meal_signup_for_tomorrow_stays_open_after_camp_cutoff(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 12, 1))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    camp = CampFactory(
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 2),
        meal_booking_cutoff_time=time(12, 0),
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 2).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    assert MealSignup.objects.filter(participant=participant, status=MealSignup.Status.ACTIVE).exists()


@pytest.mark.django_db
def test_kiosk_meal_signup_for_tomorrow_stays_open_before_camp_cutoff(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 1, 11, 59))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    camp = CampFactory(
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 2),
        meal_booking_cutoff_time=time(12, 0),
    )
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 2).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    assert MealSignup.objects.filter(participant=participant, status=MealSignup.Status.ACTIVE).exists()


@pytest.mark.django_db
def test_kiosk_meal_signup_for_past_date_is_locked(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 2, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert b"Buchungen und R\xc3\xbccknahmen" in response.content
    assert not MealSignup.objects.filter(participant=participant).exists()
    assert not Charge.objects.filter(participant=participant, kind=Charge.Kind.FOOD).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("meal", [MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER])
def test_kiosk_meal_signup_for_today_is_open(kiosk_client, monkeypatch, meal):
    fixed_now = timezone.make_aware(datetime(2026, 7, 2, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory(starts_on=date(2026, 7, 2), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=meal,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 2).isoformat(),
            "meal-meal": meal,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    assert MealSignup.objects.filter(participant=participant, meal=meal, meal_date=date(2026, 7, 2)).exists()


@pytest.mark.django_db
def test_kiosk_retracts_meal_signup_and_soft_deletes_food_charge(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Abendessen Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=date(2026, 7, 2),
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 2),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk})

    assert response.status_code == 302
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.RETRACTED
    assert signup.retracted_at is not None
    assert charge.deleted_at is not None

    def movements(day):
        export = build_finance_export_data(camp=camp, period_start=day, period_end=day)
        return [row.amount for row in export.rows if row.reference == charge.booking_reference]

    assert movements(date(2026, 7, 1)) == [Decimal("-7.00")]
    assert movements(date(2026, 7, 2)) == [Decimal("7.00")]
    assert movements(date(2026, 7, 3)) == []
    assert movements(date(2026, 7, 1)) == [Decimal("-7.00")]
    assert not charge.audit_logs.exists()


@pytest.mark.django_db
def test_restored_self_meal_remains_exportable_after_kiosk_rebooking(kiosk_client, monkeypatch):
    from unittest.mock import MagicMock

    from django.contrib.admin import AdminSite
    from django.test import RequestFactory

    from billing.admin import ChargeAdmin
    from tests.factories import SuperUserFactory

    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 10))
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        unit_price=Decimal("7.00"),
        name="Abendessen",
        foerdersatz=0,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    payload = {
        "action": "meal",
        "meal-meal_dates": date(2026, 7, 2).isoformat(),
        "meal-meal": MealSignup.Meal.DINNER,
        "meal-variant": MealSignup.Variant.NORMAL,
    }
    assert kiosk_client.post(reverse("kiosk-home"), payload).status_code == 302
    signup = MealSignup.objects.get(participant=participant)
    charge = signup.charge
    assert (
        kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk}).status_code
        == 302
    )
    charge.refresh_from_db()
    data = build_finance_export_data(camp=camp, period_start=camp.starts_on, period_end=camp.ends_on)
    old_ids = {row.id for row in data.rows if row.reference == charge.booking_reference}
    assert sorted(row.amount for row in data.rows if row.reference == charge.booking_reference) == [
        Decimal("-7.00"),
        Decimal("7.00"),
    ]
    request = RequestFactory().post("/admin/billing/charge/")
    request.user = SuperUserFactory()
    request._messages = MagicMock()
    ChargeAdmin(Charge, AdminSite()).restore_selected_charges(request, Charge.objects.filter(pk=charge.pk))
    assert kiosk_client.post(reverse("kiosk-home"), payload).status_code == 302
    signup.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    data = build_finance_export_data(camp=camp, period_start=camp.starts_on, period_end=camp.ends_on)
    entries = [row for row in data.rows if row.reference == charge.booking_reference]
    assert sorted(row.amount for row in entries) == [Decimal("-7.00"), Decimal("7.00"), Decimal("7.00")]
    assert old_ids < {row.id for row in entries}


@pytest.mark.django_db
def test_kiosk_allows_meal_retraction_after_charge_appeared_in_settlement_snapshot(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=date(2026, 7, 2),
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 2),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    run = create_settlement_run(camp, UserFactory())
    snapshot = run.settlements.get(participant=participant)
    snapshot_data = snapshot.data
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk})

    assert response.status_code == 302
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.RETRACTED
    assert signup.retracted_at is not None
    assert charge.deleted_at is not None
    snapshot.refresh_from_db()
    assert snapshot.data == snapshot_data


@pytest.mark.django_db
def test_kiosk_rejects_snapshotted_meal_retraction_after_catering_order(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 7, 1, 10, 0)))
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=date(2026, 7, 2),
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 2),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    create_settlement_run(camp, UserFactory())
    MealOrder.objects.create(camp=camp, meal_date=signup.meal_date)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk})

    assert response.status_code == 200
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    assert signup.retracted_at is None
    assert charge.deleted_at is None


@pytest.mark.django_db
def test_kiosk_rejects_retraction_for_past_meal_signup(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 7, 2, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Abendessen Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=date(2026, 7, 1),
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 1),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk})

    assert response.status_code == 200
    assert b"Buchungen und R\xc3\xbccknahmen" in response.content
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    assert signup.retracted_at is None
    assert charge.deleted_at is None


@pytest.mark.django_db
@pytest.mark.parametrize("meal", [MealSignup.Meal.BREAKFAST, MealSignup.Meal.DINNER])
def test_kiosk_allows_retraction_for_today_meal_signup(kiosk_client, monkeypatch, meal):
    fixed_now = timezone.make_aware(datetime(2026, 7, 2, 10, 0))
    monkeypatch.setattr("billing.services.timezone.localtime", lambda value=None, timezone=None: fixed_now)
    monkeypatch.setattr("billing.services.timezone.localdate", lambda value=None, timezone=None: fixed_now.date())
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    charge = Charge.objects.create(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Frühstück" if meal == MealSignup.Meal.BREAKFAST else "Abendessen Abendessen",
        quantity=1,
        unit_price=Decimal("7.00"),
        occurred_on=date(2026, 7, 2),
    )
    signup = MealSignup.objects.create(
        participant=participant,
        meal_date=date(2026, 7, 2),
        meal=meal,
        variant=MealSignup.Variant.NORMAL,
        charge=charge,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk})

    assert response.status_code == 302
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.RETRACTED
    assert signup.retracted_at is not None
    assert charge.deleted_at is not None


@pytest.mark.django_db
def test_kiosk_meal_signup_requires_person_when_dialog_selection_is_empty(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-targets-submitted": "1",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert "Bitte mindestens eine Person auswählen.".encode() in response.content
    assert not MealSignup.objects.filter(participant=participant).exists()
    assert not Charge.objects.filter(participant=participant, kind=Charge.Kind.FOOD).exists()


@pytest.mark.django_db
def test_kiosk_cannot_self_award_family_subsidy_when_creating_member_and_booking_meal(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Vater", last_name="Muster")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=True,
        applies_to_adults=False,
        name="Abendessen Kind",
        unit_price=Decimal("4.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_create",
            "family-first_name": "Kind",
            "family-last_name": "Muster",
            "family-role": ParticipantFamilyMember.Role.CHILD,
            "family-is_youth_group": "on",
            "family-confirm_settlement_change": "on",
        },
    )

    assert response.status_code == 302
    family_member = ParticipantFamilyMember.objects.get(guardian=participant)
    assert family_member.is_youth_group is False

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": [f"family-{family_member.pk}"],
            f"meal-variant-family-{family_member.pk}": MealSignup.Variant.NORMAL_CHILD,
        },
    )

    assert response.status_code == 302
    signup = MealSignup.objects.get(participant=participant, family_member=family_member)
    assert signup.variant == MealSignup.Variant.NORMAL_CHILD
    charge = Charge.objects.get(participant=participant, kind=Charge.Kind.FOOD)
    assert charge.description == "Abendessen Kind Abendessen für Kind Muster"
    assert charge.unit_price == Decimal("4.00")
    assert charge.family_member == family_member


@pytest.mark.django_db
def test_kiosk_deactivates_own_family_member(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    family_member = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Byron",
        last_name="Lovelace",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "family_member_deactivate",
            "family_member_id": family_member.pk,
        },
    )

    assert response.status_code == 302
    family_member.refresh_from_db()
    assert family_member.is_active is False


@pytest.mark.parametrize(
    ("action", "id_field"),
    [
        ("meal_retract", "meal_signup_id"),
        ("family_member_deactivate", "family_member_id"),
        ("booking_link_accept", "booking_link_id"),
        ("booking_link_decline", "booking_link_id"),
        ("booking_link_revoke", "booking_link_id"),
    ],
)
@pytest.mark.django_db
def test_kiosk_rejects_non_numeric_related_object_ids(kiosk_client, action, id_field):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    before_counts = {
        "meal_signups": MealSignup.objects.count(),
        "family_members": ParticipantFamilyMember.objects.count(),
        "booking_links": ParticipantBookingLink.objects.count(),
    }

    route_name = "kiosk-partner-activity" if action.startswith("booking_link_") else "kiosk-home"
    response = kiosk_client.post(
        reverse(route_name),
        {
            "action": action,
            id_field: "not-an-id",
        },
    )

    assert response.status_code == 200
    assert b"wurde nicht gefunden" in response.content
    assert MealSignup.objects.count() == before_counts["meal_signups"]
    assert ParticipantFamilyMember.objects.count() == before_counts["family_members"]
    assert ParticipantBookingLink.objects.count() == before_counts["booking_links"]


@pytest.mark.django_db
def test_kiosk_shifts_rejects_non_numeric_shift_id_without_side_effect(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    shift = Shift.objects.create(
        camp=camp,
        name="Küchendienst",
        date=date(2026, 7, 1),
        required_slots=1,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-shifts"),
        {
            "action": "signup",
            "shift_id": "not-an-id",
        },
    )

    assert response.status_code == 302
    assert response["Location"] == reverse("kiosk-shifts")
    assert not ShiftAssignment.objects.filter(shift=shift).exists()


@pytest.mark.django_db
def test_invalid_partner_invite_stays_on_activity_page(kiosk_client):
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace")
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-partner-activity"),
        {
            "action": "booking_link_invite",
            "link-participant": "",
        },
    )

    assert response.status_code == 200
    assert response.context["booking_link_form"].errors
    assert b"Partner &amp; Aktivit\xc3\xa4ten" in response.content


@pytest.mark.django_db
def test_kiosk_booking_link_invite_accept_revoke_flow(kiosk_client):
    camp = CampFactory()
    inviter = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    invitee = ParticipantFactory(camp=camp, first_name="Grace", last_name="B")
    session = kiosk_client.session
    authenticate_kiosk_session(session, inviter)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-partner-activity"),
        {
            "action": "booking_link_invite",
            "link-participant": invitee.pk,
        },
    )

    assert response.status_code == 302
    link = ParticipantBookingLink.objects.get(inviter=inviter, invitee=invitee)
    assert link.status == ParticipantBookingLink.Status.PENDING

    authenticate_kiosk_session(session, invitee)
    session.save()
    response = kiosk_client.post(
        reverse("kiosk-partner-activity"),
        {
            "action": "booking_link_accept",
            "booking_link_id": link.pk,
        },
    )

    assert response.status_code == 302
    link.refresh_from_db()
    assert link.status == ParticipantBookingLink.Status.ACCEPTED
    response = kiosk_client.get(reverse("kiosk-home"))
    assert f"participant-{inviter.pk}".encode() in response.content

    response = kiosk_client.post(
        reverse("kiosk-partner-activity"),
        {
            "action": "booking_link_revoke",
            "booking_link_id": link.pk,
        },
    )

    assert response.status_code == 302
    link.refresh_from_db()
    assert link.status == ParticipantBookingLink.Status.REVOKED
    assert list(
        KioskActionAuditLog.objects.filter(booking_link=link).values_list("action", flat=True).order_by("created_at")
    ) == [
        KioskActionAuditLog.Action.LINK_INVITED,
        KioskActionAuditLog.Action.LINK_ACCEPTED,
        KioskActionAuditLog.Action.LINK_REVOKED,
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("kiosk_mode", ["private", "central"])
@pytest.mark.parametrize("action", ["booking_link_invite", "booking_link_accept"])
def test_booking_link_mutations_recheck_partner_feature_after_camp_lock(kiosk_client, monkeypatch, kiosk_mode, action):
    camp = CampFactory()
    inviter = ParticipantFactory(camp=camp)
    invitee = ParticipantFactory(camp=camp)
    link = None
    if action == "booking_link_accept":
        link = ParticipantBookingLink.objects.create(inviter=inviter, invitee=invitee)
    actor = inviter if action == "booking_link_invite" else invitee
    session = kiosk_client.session
    authenticate_kiosk_session(session, actor)
    session.save()
    route = "central-kiosk-partner-activity" if kiosk_mode == "central" else "kiosk-partner-activity"

    from billing import views

    original_lock = views._lock_booking_link_participant_pair

    def disable_feature_after_lock(participant, target):
        result = original_lock(participant, target)
        CampFeatureOverride.objects.update_or_create(
            camp=camp,
            feature_id="partners",
            defaults={"enabled": False},
        )
        return result

    monkeypatch.setattr(views, "_lock_booking_link_participant_pair", disable_feature_after_lock)
    data = {"action": action}
    if action == "booking_link_invite":
        data["link-participant"] = invitee.pk
    else:
        data["booking_link_id"] = link.pk

    response = kiosk_client.post(reverse(route), data)

    assert response.status_code == 403
    assert ParticipantBookingLink.objects.filter(inviter__camp=camp).count() == (1 if link else 0)
    if link:
        link.refresh_from_db()
        assert link.status == ParticipantBookingLink.Status.PENDING


@pytest.mark.django_db
def test_booking_link_decline_and_revoke_remain_available_when_partners_disabled(kiosk_client):
    camp = CampFactory()
    inviter = ParticipantFactory(camp=camp)
    invitee = ParticipantFactory(camp=camp)
    session = kiosk_client.session
    authenticate_kiosk_session(session, invitee)
    session.save()
    pending = ParticipantBookingLink.objects.create(inviter=inviter, invitee=invitee)
    CampFeatureOverride.objects.create(camp=camp, feature_id="partners", enabled=False)

    response = kiosk_client.post(
        reverse("kiosk-partner-activity"), {"action": "booking_link_decline", "booking_link_id": pending.pk}
    )

    assert response.status_code == 302
    pending.refresh_from_db()
    assert pending.status == ParticipantBookingLink.Status.DECLINED

    accepted = ParticipantBookingLink.objects.create(
        inviter=inviter, invitee=invitee, status=ParticipantBookingLink.Status.ACCEPTED
    )
    authenticate_kiosk_session(session, inviter)
    session.save()
    response = kiosk_client.post(
        reverse("kiosk-partner-activity"), {"action": "booking_link_revoke", "booking_link_id": accepted.pk}
    )

    assert response.status_code == 302
    accepted.refresh_from_db()
    assert accepted.status == ParticipantBookingLink.Status.REVOKED


@pytest.mark.django_db
def test_kiosk_books_meal_for_linked_participant_on_linked_account(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    inviter = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    invitee = ParticipantFactory(camp=camp, first_name="Grace", last_name="B")
    ParticipantBookingLink.objects.create(
        inviter=inviter,
        invitee=invitee,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Abendessen",
        unit_price=Decimal("7.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, inviter)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": [f"participant-{invitee.pk}"],
            f"meal-variant-participant-{invitee.pk}": MealSignup.Variant.VEGAN,
        },
    )

    assert response.status_code == 302
    signup = MealSignup.objects.get(participant=invitee)
    assert signup.variant == MealSignup.Variant.VEGAN
    assert not Charge.objects.filter(participant=inviter, kind=Charge.Kind.FOOD).exists()
    charge = Charge.objects.get(participant=invitee, kind=Charge.Kind.FOOD)
    assert charge.description == "Abendessen Abendessen"
    assert charge.unit_price == Decimal("7.00")


@pytest.mark.django_db
def test_kiosk_shows_linked_participant_family_member_meal_signups(kiosk_client):
    camp = CampFactory()
    viewer = ParticipantFactory(camp=camp, first_name="Ada", last_name="A")
    linked = ParticipantFactory(camp=camp, first_name="Grace", last_name="B")
    family_member = ParticipantFamilyMember.objects.create(
        guardian=linked,
        first_name="Kind",
        last_name="B",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    ParticipantBookingLink.objects.create(
        inviter=viewer,
        invitee=linked,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    MealSignup.objects.create(
        participant=linked,
        meal_date=date(2026, 7, 1),
        meal=MealSignup.Meal.DINNER,
        variant=MealSignup.Variant.NORMAL,
    )
    MealSignup.objects.create(
        participant=linked,
        family_member=family_member,
        meal_date=date(2026, 7, 1),
        meal=MealSignup.Meal.BREAKFAST,
        variant=MealSignup.Variant.NORMAL_CHILD,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, viewer)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert b"Grace B" in response.content
    assert b"Kind B" in response.content
    assert any(signup.family_member_id == family_member.pk for signup in response.context["meal_signups"])


@pytest.mark.django_db
def test_kiosk_drink_form_filters_by_participant_type(kiosk_client):
    camp = CampFactory()
    participant_child = ParticipantFactory(camp=camp, is_child=True, first_name="C", last_name="C")
    participant_companion = ParticipantFactory(camp=camp, is_companion=True, first_name="A", last_name="A")
    participant_adult = ParticipantFactory(camp=camp, first_name="B", last_name="B")

    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Child Drink",
        applies_to_children=True,
        applies_to_adults=False,
        applies_to_companions=False,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Companion Drink",
        applies_to_children=False,
        applies_to_adults=False,
        applies_to_companions=True,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.DRINK,
        name="Adult Drink",
        applies_to_children=False,
        applies_to_adults=True,
        applies_to_companions=False,
    )

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant_child)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))
    assert b"Child Drink" in response.content
    assert b"Companion Drink" not in response.content
    assert b"Adult Drink" not in response.content

    authenticate_kiosk_session(session, participant_companion)
    session.save()
    response = kiosk_client.get(reverse("kiosk-home"))
    assert b"Child Drink" not in response.content
    assert b"Companion Drink" in response.content
    assert b"Adult Drink" not in response.content

    authenticate_kiosk_session(session, participant_adult)
    session.save()
    response = kiosk_client.get(reverse("kiosk-home"))
    assert b"Child Drink" not in response.content
    assert b"Companion Drink" not in response.content
    assert b"Adult Drink" in response.content


@pytest.mark.django_db
def test_kiosk_quick_food_tiles_hide_date_specific_meal_rules(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=PriceRule.MealType.BREAKFAST,
        meal_date=None,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Frühstück",
        unit_price=Decimal("4.00"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=PriceRule.MealType.BREAKFAST,
        meal_date=date(2026, 7, 2),
        applies_to_children=False,
        applies_to_adults=True,
        name="Spezial Frühstück",
        unit_price=Decimal("6.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    assert "Standard Frühstück".encode() in response.content
    assert "Spezial Frühstück".encode() not in response.content
    assert b'id="food-step-date"' not in response.content
    assert b"data-food-date" not in response.content


@pytest.mark.django_db
def test_kiosk_quick_food_booking_applies_todays_date_specific_breakfast_price(kiosk_client, monkeypatch):
    booking_date = date(2026, 7, 2)
    monkeypatch.setattr("billing.views.timezone.localdate", lambda value=None, timezone=None: booking_date)
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    standard_rule = PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=PriceRule.MealType.BREAKFAST,
        meal_date=None,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Frühstück",
        unit_price=Decimal("4.00"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=PriceRule.MealType.BREAKFAST,
        meal_date=booking_date,
        applies_to_children=False,
        applies_to_adults=True,
        name="Spezial Frühstück",
        unit_price=Decimal("6.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": standard_rule.pk,
            "quick-quantity": 1,
            "quick-quick_date": date(2030, 1, 1).isoformat(),
            "quick-booking-token": _rendered_quick_booking_token(kiosk_client),
        },
    )

    assert response.status_code == 302
    charge = Charge.objects.get(participant=participant, kind=Charge.Kind.FOOD)
    assert charge.description == "Spezial Frühstück (Kiosk)"
    assert charge.unit_price == Decimal("6.00")
    assert charge.occurred_on == booking_date


@pytest.mark.django_db
def test_kiosk_meal_signup_child_breakfast_override(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp, first_name="Timmy", is_child=True)

    # Standard price
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=True,
        applies_to_adults=False,
        name="Standard Frühstück Kind",
        unit_price=Decimal("4.00"),
    )

    # Override price for July 2nd
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        meal_date=date(2026, 7, 2),
        is_default=False,
        applies_to_children=True,
        applies_to_adults=False,
        name="Besonderes Frühstück",
        unit_price=Decimal("5.50"),
    )

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    # Book standard day
    kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL_CHILD,
        },
    )

    # Book override day
    kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 2).isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL_CHILD,
        },
    )

    charges = list(Charge.objects.filter(participant=participant, kind=Charge.Kind.FOOD).order_by("occurred_on"))
    assert len(charges) == 2
    assert charges[0].unit_price == Decimal("4.00")
    assert charges[0].description == "Standard Frühstück Kind Frühstück"
    assert charges[1].unit_price == Decimal("5.50")
    assert charges[1].description == "Besonderes Frühstück Frühstück"


@pytest.mark.django_db
def test_kiosk_offers_breakfast_prebooking_in_meal_calendar(kiosk_client, monkeypatch):
    """Expose future breakfast bookings alongside the existing dinner calendar."""
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Frühstück",
        unit_price=Decimal("5.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert 'data-meal-type="breakfast"' in content
    assert "Jetzt buchen" in content
    assert "Für später vorbestellen" in content
    assert 'data-dialog-target="breakfast-meal-calendar"' not in content
    assert 'data-dialog-target="breakfast-meal-dialog"' not in content
    meal_day = next(day for day in response.context["breakfast_calendar_days"] if day["date"] == meal_date)
    breakfast_slot = meal_day["meals"][0]
    assert breakfast_slot["price_rule"].name == "Standard Frühstück"
    assert breakfast_slot["locked"] is False
    assert response.context["dinner_calendar_days"]


@pytest.mark.django_db
def test_kiosk_meal_calendars_keep_slots_descriptions_prices_and_aria_separate(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Frühstück",
        unit_price=Decimal("5.00"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.DINNER,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        name="Standard Abendessen",
        unit_price=Decimal("7.00"),
    )
    MealPlanEntry.objects.create(
        camp=camp,
        meal_date=meal_date,
        meal=MealSignup.Meal.DINNER,
        description="Pasta mit Salat",
    )
    breakfast_signup = MealSignup.objects.create(
        participant=participant,
        meal_date=meal_date,
        meal=MealSignup.Meal.BREAKFAST,
        variant=MealSignup.Variant.NORMAL,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))
    content = response.content.decode()

    dinner_day = next(day for day in response.context["dinner_calendar_days"] if day["date"] == meal_date)
    breakfast_day = next(day for day in response.context["breakfast_calendar_days"] if day["date"] == meal_date)
    assert dinner_day["meals"][0]["description"] == "Pasta mit Salat"
    assert breakfast_day["meals"][0]["description"] == ""
    assert breakfast_day["meals"][0]["price_rule"].name == "Standard Frühstück"
    assert breakfast_day["status"] == "booked"
    assert dinner_day["status"] == "empty"
    assert f'data-meal-signup-id="{breakfast_signup.pk}"' in content
    assert 'id="breakfast-meal-calendar"' not in content
    assert 'id="breakfast-meal-day-detail-' not in content

    dinner_calendar = content[
        content.index('id="meal-calendar-dialog"') : content.index(
            "</dialog>", content.index('id="meal-calendar-dialog"')
        )
    ]
    breakfast_calendar = content[
        content.index('id="breakfast-meal-dialog"') : content.index(
            "</dialog>", content.index('id="breakfast-meal-dialog"')
        )
    ]
    assert "Pasta mit Salat" in dinner_calendar
    assert "Pasta mit Salat" not in breakfast_calendar
    assert "Standard Frühstück" not in dinner_calendar
    assert "Standard Frühstück" in breakfast_calendar
    assert "Frühstück nach Lagertag auswählen" in breakfast_calendar
    assert "Gebucht" in breakfast_calendar
    assert 'data-dialog-target="breakfast-bookings-dialog"' in breakfast_calendar
    assert "Abendessen:" in dinner_calendar
    assert 'aria-label="' in dinner_calendar
    assert 'aria-label="' in breakfast_calendar


@pytest.mark.django_db
def test_kiosk_breakfast_calendar_shows_retracted_status_separately(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=meal_date, ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        name="Frühstück",
        unit_price=Decimal("5.00"),
    )
    MealSignup.objects.create(
        participant=participant,
        meal_date=meal_date,
        meal=MealSignup.Meal.BREAKFAST,
        variant=MealSignup.Variant.NORMAL,
        status=MealSignup.Status.RETRACTED,
        retracted_at=timezone.now(),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))

    breakfast_day = response.context["breakfast_calendar_days"][0]
    dinner_day = response.context["dinner_calendar_days"][0]
    assert breakfast_day["status"] == "retracted"
    assert breakfast_day["status_label"] == "Zurückgenommen"
    assert dinner_day["status"] == "empty"


@pytest.mark.django_db
def test_kiosk_breakfast_booking_without_price_is_rejected(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert response.context["breakfast_meal_dialog_open"] is True
    assert response.context["meal_dialog_open"] is False
    breakfast_dialog = response.content.decode().split('id="breakfast-meal-dialog"', 1)[1].split("</dialog>", 1)[0]
    assert 'role="alert"' in breakfast_dialog
    assert "kein Preis hinterlegt" in breakfast_dialog
    assert not MealSignup.objects.filter(participant=participant).exists()
    assert not Charge.objects.filter(participant=participant, kind=Charge.Kind.FOOD).exists()


@pytest.mark.django_db
def test_kiosk_breakfast_booking_rejects_date_outside_camp(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=date(2026, 7, 2))
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("5.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 3).isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert "keine gültige Auswahl" in response.context["meal_form"].errors["meal_dates"][0]
    assert not MealSignup.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_duplicate_breakfast_booking_updates_one_signup(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("5.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    payload = {
        "action": "meal",
        "meal-meal_dates": meal_date.isoformat(),
        "meal-meal": MealSignup.Meal.BREAKFAST,
        "meal-variant": MealSignup.Variant.NORMAL,
    }

    assert kiosk_client.post(reverse("kiosk-home"), payload).status_code == 302
    payload["meal-variant"] = MealSignup.Variant.VEGAN
    assert kiosk_client.post(reverse("kiosk-home"), payload).status_code == 302

    signup = MealSignup.objects.get(participant=participant, meal=MealSignup.Meal.BREAKFAST)
    assert signup.variant == MealSignup.Variant.VEGAN
    assert Charge.objects.filter(participant=participant, occurred_on=meal_date, kind=Charge.Kind.FOOD).count() == 1


@pytest.mark.django_db
def test_kiosk_books_breakfast_for_family_member(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    family_member = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Kind",
        last_name="Muster",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=True,
        applies_to_adults=False,
        unit_price=Decimal("3.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": meal_date.isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": f"family-{family_member.pk}",
            f"meal-variant-family-{family_member.pk}": MealSignup.Variant.NORMAL_CHILD,
        },
    )

    assert response.status_code == 302
    signup = MealSignup.objects.get(family_member=family_member, meal=MealSignup.Meal.BREAKFAST)
    assert signup.charge is not None
    assert signup.charge.unit_price == Decimal("3.00")


@pytest.mark.django_db
def test_kiosk_breakfast_booking_stays_open_after_richtzeit(kiosk_client, monkeypatch):
    fixed_now = timezone.make_aware(datetime(2026, 6, 30, 13, 0))
    _freeze_meal_lock_time(monkeypatch, fixed_now)
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date, meal_booking_cutoff_time=time(12, 0))
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("5.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": meal_date.isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 302
    assert MealSignup.objects.filter(
        participant=participant,
        meal=MealSignup.Meal.BREAKFAST,
        meal_date=meal_date,
    ).exists()


@pytest.mark.django_db
def test_kiosk_breakfast_booking_rejects_unknown_target_without_partial_state(kiosk_client, monkeypatch):
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(datetime(2026, 6, 30, 10, 0)))
    meal_date = date(2026, 7, 1)
    camp = CampFactory(starts_on=date(2026, 6, 30), ends_on=meal_date)
    participant = ParticipantFactory(camp=camp)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=MealSignup.Meal.BREAKFAST,
        is_default=True,
        applies_to_children=False,
        applies_to_adults=True,
        unit_price=Decimal("5.00"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": meal_date.isoformat(),
            "meal-meal": MealSignup.Meal.BREAKFAST,
            "meal-variant": MealSignup.Variant.NORMAL,
            "meal-target": "participant-999999",
        },
    )

    assert response.status_code == 200
    assert "nicht verfügbar".encode() in response.content
    assert not MealSignup.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_meal_signup_without_price_rule_shows_error(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    # intentionally not creating a PriceRule for dinner

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal",
            "meal-meal_dates": date(2026, 7, 1).isoformat(),
            "meal-meal": MealSignup.Meal.DINNER,
            "meal-variant": MealSignup.Variant.NORMAL,
        },
    )

    assert response.status_code == 200
    assert (
        b"Keine Preisregel f\xc3\xbcr diese Mahlzeit hinterlegt." in response.content
        or b"error" in response.content.lower()
        or b"fehler" in response.content.lower()
    )
    assert not MealSignup.objects.filter(participant=participant).exists()


@pytest.mark.django_db
def test_kiosk_books_snack_successfully(kiosk_client):
    camp = CampFactory()
    participant = ParticipantFactory(
        camp=camp,
        first_name="Ada",
        last_name="Lovelace",
    )
    rule = PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.MEAL,
        meal_type=PriceRule.MealType.SNACK,
        name="Mittagssnack",
        unit_price=Decimal("4.50"),
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "quick",
            "quick-price_rule": rule.pk,
            "quick-quantity": 1,
            "quick-booking-token": _rendered_quick_booking_token(kiosk_client),
        },
    )

    assert response.status_code == 302
    entry = Charge.objects.get(participant=participant, kind=Charge.Kind.FOOD)
    assert entry.description == "Mittagssnack (Kiosk)"
    assert entry.quantity == Decimal("1.00")
    assert entry.unit_price == Decimal("4.50")


@pytest.mark.django_db
def test_kiosk_show_invoices_setting_toggle(kiosk_client):
    camp = CampFactory(is_active=True, show_kiosk_invoices=False)
    participant = ParticipantFactory(camp=camp)
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.get(reverse("kiosk-home"))
    assert response.status_code == 200
    disabled_content = response.content.decode("utf-8")
    assert "Meine Rechnungen" not in disabled_content
    assert "Aktuelle Abrechnung" not in disabled_content
    assert "data-open-summary-dialog>Details öffnen</button>" not in disabled_content

    pdf_response = kiosk_client.get(reverse("kiosk-current-settlement-pdf"))
    assert pdf_response.status_code == 403

    camp.show_kiosk_invoices = True
    camp.save()

    response_active = kiosk_client.get(reverse("kiosk-home"))
    assert response_active.status_code == 200
    content = response_active.content.decode("utf-8")
    assert "Meine Rechnungen" in content
    assert "data-open-summary-dialog" in content
    assert 'id="summary-dialog"' in content
    assert 'data-pdf-preview="true"' in content
    assert 'id="global-pdf-dialog"' in content

    pdf_response = kiosk_client.get(reverse("kiosk-current-settlement-pdf"))
    assert pdf_response.status_code == 200
    assert pdf_response["X-Frame-Options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in pdf_response["Content-Security-Policy"]


@pytest.mark.django_db
def test_companion_pin_change_revokes_participant_only_kiosk_routes(kiosk_client):
    camp = CampFactory(is_active=True, show_kiosk_invoices=True)
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("2468")
    participant.pin.save()
    companion = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Grace",
        last_name="Hopper",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    companion.pin.set_pin("2468")
    companion.pin.save()

    login_response = kiosk_client.post(
        reverse("kiosk-login"),
        {"participant": f"family-{companion.pk}", "pin": "2468"},
    )
    assert login_response.status_code == 302
    assert kiosk_client.get(reverse("kiosk-current-settlement-pdf")).status_code == 403
    assert kiosk_client.get(reverse("kiosk-home")).status_code == 200
    assert kiosk_client.get(reverse("kiosk-shared-expense-request")).status_code == 200

    companion.pin.set_pin("8642")
    companion.pin.save()

    settlement_response = kiosk_client.get(reverse("kiosk-current-settlement-pdf"))
    assert settlement_response.status_code == 302
    assert settlement_response.url == reverse("kiosk-login")
    home_response = kiosk_client.get(reverse("kiosk-home"))
    assert home_response.status_code == 302
    assert home_response.url == reverse("kiosk-login")
    post_response = kiosk_client.post(
        reverse("kiosk-shared-expense-request"),
        {"category": "Verbrauchsmaterial", "description": "Schrauben", "amount": "12.50", "paid_on": "2026-07-01"},
    )
    assert post_response.status_code == 302
    assert post_response.url == reverse("kiosk-login")


@pytest.mark.django_db
def test_kiosk_self_registration_creates_pending_participant(kiosk_client):
    camp = CampFactory(is_active=True)
    response = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Lukas",
            "last_name": "Neumann",
            "email": "lukas@example.com",
            "phone": "0170123456",
            "pin": "246813",
            "pin_repeat": "246813",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("kiosk-login")

    p = Participant.objects.get(camp=camp, first_name="Lukas", last_name="Neumann")
    assert p.status == Participant.Status.PENDING_APPROVAL
    assert p.pin.pin_hash != "246813"
    assert p.pin.check_pin("246813") is True

    # Must NOT be visible in kiosk login dropdown
    login_page = kiosk_client.get(reverse("kiosk-login"))
    assert "Lukas Neumann" not in login_page.content.decode("utf-8")


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "central-"])
def test_kiosk_self_registration_rejects_mismatched_pin(kiosk_client, prefix):
    camp = CampFactory(is_active=True)

    response = kiosk_client.post(
        reverse(f"{prefix}kiosk-self-register"),
        {
            "first_name": "Lukas",
            "last_name": "Neumann",
            "pin": "246813",
            "pin_repeat": "864297",
        },
    )

    assert response.status_code == 400
    assert b"Die PINs stimmen nicht \xc3\xbcberein." in response.content
    opening_tag = response.content.split(b'<dialog id="self-registration-dialog"', 1)[1].split(b">", 1)[0]
    assert b"open" not in opening_tag.split()
    assert b"data-auto-open-dialog" in opening_tag
    assert b'aria-labelledby="kiosk-registration-title"' in opening_tag
    assert response.content.count(b'aria-current="step"') == 1
    assert b'value="Lukas"' in response.content and b'value="Neumann"' in response.content
    assert b"246813" not in response.content and b"864297" not in response.content
    dialog = response.content.split(b'id="self-registration-dialog"', 1)[1].split(b"</dialog>", 1)[0]
    assert response.content.count(b"Fehler bei der Registrierung.") == 1
    assert b"Fehler bei der Registrierung." in dialog
    assert dialog.count(b'role="alert"') == 1
    assert b'aria-describedby="id_enrollment_pin_repeat_error"' in dialog
    assert b'id="id_enrollment_pin_repeat_error"' in dialog
    assert response.content.count(b'id="id_pin"') == 1
    assert b'for="id_enrollment_pin"' in response.content
    assert b'id="id_enrollment_pin"' in response.content
    assert not Participant.objects.filter(camp=camp, first_name="Lukas", last_name="Neumann").exists()


@pytest.mark.django_db
def test_kiosk_self_registration_rejects_trivial_pins(kiosk_client):
    camp = CampFactory(is_active=True)

    for trivial_pin in ["000000", "111111", "123456", "654321"]:
        response = kiosk_client.post(
            reverse("kiosk-self-register"),
            {
                "first_name": "Lukas",
                "last_name": "Neumann",
                "pin": trivial_pin,
                "pin_repeat": trivial_pin,
            },
        )
        assert response.status_code == 400
        assert "sicherere PIN" in response.content.decode("utf-8")
        assert not Participant.objects.filter(camp=camp, first_name="Lukas", last_name="Neumann").exists()


@pytest.mark.django_db
def test_kiosk_self_registration_allows_dates_within_4_day_buffer(kiosk_client, kiosk_registration_today):
    camp = CampFactory(
        is_active=True,
        starts_on=date(2026, 8, 10),
        ends_on=date(2026, 8, 20),
    )
    response = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Lukas",
            "last_name": "Neumann",
            "arrival_date": "2026-08-07",  # 3 days before start (within 4-day buffer)
            "departure_date": "2026-08-23",  # 3 days after end (within 4-day buffer)
            "pin": "246813",
            "pin_repeat": "246813",
        },
    )
    assert response.status_code == 302
    p = Participant.objects.get(camp=camp, first_name="Lukas", last_name="Neumann")
    assert p.arrival_date == date(2026, 8, 7)
    assert p.departure_date == date(2026, 8, 23)


@pytest.mark.django_db
def test_kiosk_self_registration_rejects_dates_outside_4_day_buffer(kiosk_client, kiosk_registration_today):
    CampFactory(
        is_active=True,
        starts_on=date(2026, 8, 10),
        ends_on=date(2026, 8, 20),
    )
    # Arrival 5 days before start
    resp_early = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Anna",
            "last_name": "Meier",
            "arrival_date": "2026-08-05",
            "departure_date": "2026-08-15",
            "pin": "246813",
            "pin_repeat": "246813",
        },
    )
    assert resp_early.status_code == 400
    assert "maximal 4 Tage (halbe Woche) vor Lagerbeginn" in resp_early.content.decode("utf-8")

    # Departure 5 days after end
    resp_late = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Ben",
            "last_name": "Schulz",
            "arrival_date": "2026-08-10",
            "departure_date": "2026-08-26",
            "pin": "246813",
            "pin_repeat": "246813",
        },
    )
    assert resp_late.status_code == 400
    assert "maximal 4 Tage (halbe Woche) nach Lagerende" in resp_late.content.decode("utf-8")

    # Departure before arrival
    resp_invalid_order = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Clara",
            "last_name": "Weber",
            "arrival_date": "2026-08-15",
            "departure_date": "2026-08-12",
            "pin": "246813",
            "pin_repeat": "246813",
        },
    )
    assert resp_invalid_order.status_code == 400
    assert "Die Abreise muss nach der Anreise liegen" in resp_invalid_order.content.decode("utf-8")


@pytest.mark.django_db
def test_kiosk_self_registration_renders_wizard_steps_and_min_max(kiosk_client, kiosk_registration_today):
    CampFactory(
        is_active=True,
        starts_on=date(2026, 8, 10),
        ends_on=date(2026, 8, 20),
    )
    response = kiosk_client.get(reverse("kiosk-login"))
    assert response.status_code == 200
    content = response.content.decode("utf-8")

    assert "wizard-dialog" in content
    assert 'data-wizard-step="1"' in content
    assert 'data-wizard-step="4"' in content
    assert 'min="2026-08-06"' in content  # 10th minus 4 days
    assert 'max="2026-08-24"' in content  # 20th plus 4 days
    assert "Hinweis zur Frühanreise" in content
    assert "6 bis 10 Ziffern" in content
    assert "4- bis 12-stellige" not in content
    for field in ("pin", "pin_repeat"):
        widget = response.context["enrollment_form"][field]
        assert 'minlength="6"' in str(widget) and 'maxlength="10"' in str(widget)
        assert 'autocomplete="new-password"' in str(widget)
        assert 'type="password"' in str(widget)


@pytest.mark.django_db
@pytest.mark.parametrize(("length", "valid"), [(5, False), (6, True), (10, True), (11, False)])
def test_kiosk_self_registration_checks_personal_pin_bounds(kiosk_client, length, valid):
    camp = CampFactory(is_active=True)
    pin = "82649037518"[:length]
    response = kiosk_client.post(
        reverse("kiosk-self-register"),
        {"first_name": "Test", "last_name": "Nordlicht", "pin": pin, "pin_repeat": pin},
    )
    applicants = Participant.objects.filter(camp=camp)
    if valid:
        assert response.status_code == 302
        applicant = applicants.get()
        assert applicant.status == Participant.Status.PENDING_APPROVAL
        assert applicant.pin.check_pin(pin)
    else:
        assert response.status_code == 400
        assert not applicants.exists()
        assert set(response.context["enrollment_form"].errors) == {"pin", "pin_repeat"}
        assert b"6 bis 10 Ziffern" in response.content
        assert pin.encode() not in response.content


@pytest.mark.django_db
def test_kiosk_self_registration_is_persistently_rate_limited(kiosk_client, settings):
    CampFactory(is_active=True)
    settings.KIOSK_REGISTRATION_MAX_ATTEMPTS = 2
    settings.KIOSK_REGISTRATION_ATTEMPT_WINDOW = 900

    for index in range(2):
        response = kiosk_client.post(
            reverse("kiosk-self-register"),
            {
                "first_name": f"Teilnehmer{index}",
                "last_name": "Neumann",
                "pin": "246813",
                "pin_repeat": "246813",
            },
            REMOTE_ADDR="192.0.2.10",
        )
        assert response.status_code == 302

    session_cookie_name = settings.SESSION_COOKIE_NAME
    kiosk_client.cookies.pop(session_cookie_name, None)
    blocked_response = kiosk_client.post(
        reverse("kiosk-self-register"),
        {
            "first_name": "Teilnehmer2",
            "last_name": "Neumann",
            "pin": "246813",
            "pin_repeat": "246813",
        },
        REMOTE_ADDR="192.0.2.10",
    )

    assert blocked_response.status_code == 429
    assert blocked_response["Retry-After"] == "900"
    assert b"Zu viele Registrierungsversuche" in blocked_response.content
    assert b'id="self-registration-dialog" data-auto-open-dialog' in blocked_response.content
    assert b'value="246813"' not in blocked_response.content
    assert Participant.objects.count() == 2


@pytest.mark.django_db
def test_admin_approval_requires_pin_and_explicit_price_attribute_confirmation(kiosk_client):
    admin_user = UserFactory(is_staff=True, is_superuser=True)
    kiosk_client.force_login(admin_user)
    camp = CampFactory(is_active=True)
    p = ParticipantFactory(
        camp=camp, first_name="Clara", last_name="Müller", status=Participant.Status.PENDING_APPROVAL
    )

    detail_response = kiosk_client.get(reverse("camp-registrations", kwargs={"camp_id": camp.pk}))
    detail_content = detail_response.content.decode("utf-8")
    assert detail_response.status_code == 200
    assert f'id="approval-{p.pk}-confirmed"' in detail_content
    assert "Preisrelevante Angaben geprüft" in detail_content
    assert f'id="approval-{p.pk}-hilfssatz"' in detail_content
    assert f'id="approval-{p.pk}-berufssatz"' in detail_content
    assert "Nur bei Jugendgruppe erforderlich" in detail_content
    assert 'class="responsive-record-table pending-registration-table"' in detail_content
    assert 'data-label="Aktionen"' in detail_content
    assert "PIN fehlt – Freigabe ist gesperrt" in detail_content

    response = kiosk_client.post(
        reverse("participant-approve-registration", kwargs={"camp_id": camp.pk, "participant_id": p.pk}),
        {
            "is_child": "on",
            "is_youth_group": "on",
            "hilfssatz": "0.5000",
            "berufssatz": "0.3300",
            "price_attributes_confirmed": "on",
        },
    )

    assert response.status_code == 302
    p.refresh_from_db()
    assert p.status == Participant.Status.PENDING_APPROVAL

    p.pin.set_pin("2468")
    p.pin.save()
    response = kiosk_client.post(
        reverse("participant-approve-registration", kwargs={"camp_id": camp.pk, "participant_id": p.pk}),
        {
            "is_child": "on",
            "is_youth_group": "on",
        },
    )

    assert response.status_code == 422
    form = response.context["pending_registration_rows"][0]["approval_form"]
    assert set(form.errors) == {"price_attributes_confirmed", "hilfssatz", "berufssatz"}
    assert "autofocus" in str(form["hilfssatz"])
    assert "autofocus" not in str(form["berufssatz"])
    assert all(str(errors[0]) in response.content.decode() for errors in form.errors.values())
    p.refresh_from_db()
    assert p.status == Participant.Status.PENDING_APPROVAL

    response = kiosk_client.post(reverse("participant-approve-registration", args=[camp.pk, p.pk]), {"is_child": "on"})
    assert response.status_code == 422
    html = response.content.decode()
    confirmation = html.split(f'id="approval-{p.pk}-confirmed"', 1)[1].split(">", 1)[0]
    assert "autofocus" in confirmation and "checked" not in confirmation
    assert f'aria-describedby="approval-{p.pk}-price_attributes_confirmed_error"' in confirmation
    p.refresh_from_db()
    assert p.status == Participant.Status.PENDING_APPROVAL

    response = kiosk_client.post(
        reverse("participant-approve-registration", kwargs={"camp_id": camp.pk, "participant_id": p.pk}),
        {
            "is_child": "on",
            "is_youth_group": "on",
            "hilfssatz": "0.5000",
            "berufssatz": "0.3300",
            "price_attributes_confirmed": "on",
        },
    )

    assert response.status_code == 302
    p.refresh_from_db()
    assert p.status == Participant.Status.REGISTERED
    assert p.is_child is True
    assert p.is_youth_group is True
    assert p.is_companion is False
    assert p.hilfssatz == Decimal("0.5000")
    assert p.berufssatz == Decimal("0.3300")

    # Now visible in kiosk login dropdown
    login_page = kiosk_client.get(reverse("kiosk-login"))
    assert "Clara Müller" in login_page.content.decode("utf-8")


@pytest.mark.django_db
def test_admin_rejects_self_registration(kiosk_client):
    admin_user = UserFactory(is_staff=True, is_superuser=True)
    kiosk_client.force_login(admin_user)
    camp = CampFactory(is_active=True)
    p = ParticipantFactory(camp=camp, first_name="Tim", last_name="Test", status=Participant.Status.PENDING_APPROVAL)

    # Reject
    response = kiosk_client.post(
        reverse("participant-reject-registration", kwargs={"camp_id": camp.pk, "participant_id": p.pk})
    )
    assert response.status_code == 302
    assert not Participant.objects.filter(pk=p.pk).exists()


@pytest.mark.django_db
def test_stale_registration_rejection_preserves_concurrent_approval(kiosk_client, monkeypatch):
    from billing import consent_retention

    admin_user = UserFactory(is_staff=True, is_superuser=True)
    kiosk_client.force_login(admin_user)
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp, status=Participant.Status.PENDING_APPROVAL)
    consent_profile = ConsentProfile.objects.create(participant=participant)
    original_delete = consent_retention.delete_participant_with_consent_data

    def approve_before_locked_delete(participant, *, camp_id, require_pending_registration=False):
        Participant.objects.filter(pk=participant.pk).update(status=Participant.Status.REGISTERED)
        delete_kwargs = {"camp_id": camp_id}
        if require_pending_registration:
            delete_kwargs["require_pending_registration"] = True
        return original_delete(participant, **delete_kwargs)

    monkeypatch.setattr(
        consent_retention,
        "delete_participant_with_consent_data",
        approve_before_locked_delete,
    )

    response = kiosk_client.post(
        reverse(
            "participant-reject-registration",
            kwargs={"camp_id": camp.pk, "participant_id": participant.pk},
        ),
        follow=True,
    )

    participant.refresh_from_db()
    assert participant.status == Participant.Status.REGISTERED
    assert ConsentProfile.objects.filter(pk=consent_profile.pk).exists()
    assert "zwischenzeitlich bearbeitet" in response.content.decode("utf-8")
    assert "abgelehnt und entfernt" not in response.content.decode("utf-8")


@pytest.mark.django_db
def test_admin_cannot_reject_registered_participant_through_registration_action(kiosk_client):
    admin_user = UserFactory(is_staff=True, is_superuser=True)
    kiosk_client.force_login(admin_user)
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp, status=Participant.Status.REGISTERED)

    response = kiosk_client.post(
        reverse(
            "participant-reject-registration",
            kwargs={"camp_id": camp.pk, "participant_id": participant.pk},
        )
    )

    assert response.status_code == 404
    assert Participant.objects.filter(pk=participant.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("route_name", ["kiosk-home", "central-kiosk-home"])
def test_kiosk_donation_creates_charge(kiosk_client, route_name):
    from decimal import Decimal

    from django.urls import reverse

    from billing.models import Charge
    from tests.factories import CampFactory, ParticipantFactory

    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse(route_name),
        {
            "action": "donate",
            "donation_amount": "15,50",
        },
    )

    assert response.status_code == 302
    assert response.url == reverse(route_name)

    charge = Charge.objects.filter(participant=participant, kind=Charge.Kind.DONATION).last()
    assert charge is not None
    assert charge.unit_price == Decimal("15.50")
    assert charge.kiosk_booked_by == participant

    confirmation = kiosk_client.get(response.url)
    assert confirmation.status_code == 200
    assert "Vielen Dank für deine Spende von 15,50 €!" in confirmation.content.decode()
    assert "confetti.browser" not in confirmation.content.decode()
    assert "show_party_animation" not in kiosk_client.session


@pytest.mark.django_db
def test_kiosk_donation_invalid_amount(kiosk_client):
    from django.urls import reverse

    from billing.models import Charge
    from tests.factories import CampFactory, ParticipantFactory

    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)

    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-home"),
        {"action": "donate", "donation_amount": "-5"},
    )

    assert response.status_code == 302
    assert not Charge.objects.filter(participant=participant, kind=Charge.Kind.DONATION).exists()
