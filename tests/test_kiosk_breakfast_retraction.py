"""Regression tests for the authorized breakfast booking and retraction paths."""

import re
import time
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.core import signing
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from billing.models import (
    Camp,
    CampFeatureOverride,
    Charge,
    KioskActionAuditLog,
    MealSignup,
    ParticipantBookingLink,
    ParticipantFamilyMember,
)
from billing.views import _matches_kiosk_meal_retraction, _retract_meal_signup, _sign_kiosk_meal_retraction
from tests.factories import CampFactory, ParticipantFactory
from tests.kiosk_helpers import authenticate_kiosk_session
from tests.test_kiosk import _freeze_meal_lock_time


def _scenario(
    kiosk_client,
    monkeypatch,
    *,
    enabled=True,
    meal=MealSignup.Meal.BREAKFAST,
    relationship="own",
    phase="pre",
    active=True,
):
    now = {"pre": datetime(2026, 6, 30, 9), "live": datetime(2026, 7, 1, 9), "post": datetime(2026, 7, 4, 9)}[phase]
    _freeze_meal_lock_time(monkeypatch, timezone.make_aware(now))
    camp = CampFactory(
        starts_on=date(2026, 7, 1),
        ends_on=date(2026, 7, 3),
        allow_breakfast_prebooking_before_camp=enabled,
        allow_dinner_prebooking_before_camp=True,
    )
    actor = ParticipantFactory(camp=camp)
    owner = actor
    member = None
    if relationship in {"partner", "unlinked", "other_camp"}:
        owner = ParticipantFactory(
            camp=camp if relationship != "other_camp" else CampFactory(name="Anderes Testlager", is_active=False)
        )
        if relationship == "partner":
            ParticipantBookingLink.objects.create(
                inviter=actor, invitee=owner, status=ParticipantBookingLink.Status.ACCEPTED
            )
    if relationship == "family":
        member = ParticipantFamilyMember.objects.create(
            guardian=actor, first_name="Testkind", last_name="Muster", role=ParticipantFamilyMember.Role.CHILD
        )
    charge = Charge.objects.create(
        participant=owner,
        family_member=member,
        kind=Charge.Kind.FOOD,
        description="Synthetische Vorbestellung",
        quantity=1,
        unit_price=Decimal("3.00"),
        occurred_on=date(2026, 7, 2),
        kiosk_booked_by=actor,
    )
    signup = MealSignup.objects.create(
        participant=owner,
        family_member=member,
        meal_date=date(2026, 7, 2),
        meal=meal,
        variant=MealSignup.Variant.NORMAL_CHILD if member else MealSignup.Variant.NORMAL,
        status=MealSignup.Status.ACTIVE if active else MealSignup.Status.RETRACTED,
        charge=charge,
    )
    session = kiosk_client.session
    authenticate_kiosk_session(session, actor)
    session.save()
    signup = MealSignup.objects.select_related("charge").get(pk=signup.pk)
    return camp, actor, signup, charge


def _post(kiosk_client, signup, token=""):
    # A client-supplied meal type is never sufficient authorization.
    return kiosk_client.post(
        reverse("kiosk-home"),
        {
            "action": "meal_retract",
            "meal_signup_id": signup.pk,
            "meal-meal": "breakfast",
            "meal_retraction_token": token,
        },
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("enabled", "meal", "relationship", "phase", "allowed"),
    [
        (True, MealSignup.Meal.BREAKFAST, "own", "pre", True),
        (True, MealSignup.Meal.BREAKFAST, "family", "pre", True),
        (True, MealSignup.Meal.BREAKFAST, "partner", "pre", True),
        (False, MealSignup.Meal.BREAKFAST, "own", "pre", False),
        (True, MealSignup.Meal.DINNER, "own", "pre", False),
        (True, MealSignup.Meal.BREAKFAST, "unlinked", "pre", False),
        (True, MealSignup.Meal.BREAKFAST, "other_camp", "pre", False),
        (True, MealSignup.Meal.BREAKFAST, "own", "post", False),
        (False, MealSignup.Meal.BREAKFAST, "own", "live", True),
        (False, MealSignup.Meal.DINNER, "own", "live", True),
    ],
)
def test_pre_camp_policy(kiosk_client, monkeypatch, enabled, meal, relationship, phase, allowed):
    _camp, actor, signup, charge = _scenario(
        kiosk_client, monkeypatch, enabled=enabled, meal=meal, relationship=relationship, phase=phase
    )
    token = _sign_kiosk_meal_retraction(actor, signup) if relationship in {"partner", "unlinked", "other_camp"} else ""
    _post(kiosk_client, signup, token)
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == (MealSignup.Status.RETRACTED if allowed else MealSignup.Status.ACTIVE)
    assert (charge.deleted_at is not None) == allowed
    assert signup.retraction_version == int(allowed)
    assert charge.unit_price == Decimal("3.00")
    if allowed and relationship == "partner":
        audit = KioskActionAuditLog.objects.get(action=KioskActionAuditLog.Action.MEAL_RETRACTED)
        assert audit.target_participant_id == signup.participant_id
        assert audit.actor_participant_id == actor.pk
        assert audit.before["status"] == MealSignup.Status.ACTIVE
        assert audit.after["status"] == MealSignup.Status.RETRACTED
    _post(kiosk_client, signup, token)
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.retraction_version == int(allowed)


@pytest.mark.django_db
@pytest.mark.parametrize("stale", [False, True])
def test_partner_needs_current_signed_token(kiosk_client, monkeypatch, stale):
    _camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch, relationship="partner")
    token = _sign_kiosk_meal_retraction(actor, signup) if stale else ""
    if stale:
        Charge.objects.filter(pk=charge.pk).update(unit_price=Decimal("6.00"))
    _post(kiosk_client, signup, token)
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None
    assert not KioskActionAuditLog.objects.filter(action=KioskActionAuditLog.Action.MEAL_RETRACTED).exists()


@pytest.mark.django_db
def test_retraction_rechecks_revoked_prebooking_flag_under_lock(kiosk_client, monkeypatch):
    camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch)
    Camp.objects.filter(pk=camp.pk).update(allow_breakfast_prebooking_before_camp=False)
    with transaction.atomic():
        result = _retract_meal_signup(signup, actor)
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert result is False
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None


@pytest.mark.django_db
def test_retraction_preserves_past_date_denial(kiosk_client, monkeypatch):
    _camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch)
    MealSignup.objects.filter(pk=signup.pk).update(meal_date=date(2026, 6, 29))
    _post(kiosk_client, signup)
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None


@pytest.mark.django_db
@pytest.mark.parametrize("relationship", ["own", "family", "partner", "unlinked"])
def test_breakfast_management_is_reachable_and_shows_only_authorized_rows(kiosk_client, monkeypatch, relationship):
    _camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch, relationship=relationship)
    # Exercise a signing-clock second boundary without changing the app clock.
    signing_now = int(time.time())
    monkeypatch.setattr(signing, "time", SimpleNamespace(time=lambda: signing_now))
    response = kiosk_client.get(reverse("kiosk-home"))
    signing_now += 1
    assert response.status_code == 200
    html = response.content.decode()
    assert 'id="breakfast-meal-calendar"' not in html
    assert 'id="breakfast-meal-day-detail-' not in html
    assert 'id="breakfast-booking-target-names"' not in html
    if relationship == "unlinked":
        assert f'data-meal-signup-id="{signup.pk}"' not in html
        return
    booking_dialog = html.split('id="breakfast-meal-dialog"', 1)[1].split("</dialog>", 1)[0]
    assert 'data-dialog-target="breakfast-bookings-dialog"' in booking_dialog
    management = html.split('id="breakfast-bookings-dialog"', 1)[1].split("</dialog>", 1)[0]
    assert f'data-meal-signup-id="{signup.pk}"' in management
    assert "Gebucht" in management
    assert "3,00 €" in management
    assert "02.07." in management
    assert signup.get_variant_display() in management
    buttons = [
        button
        for button in re.findall(r"<button\b[^>]*>", management)
        if f'data-meal-signup-id="{signup.pk}"' in button
    ]
    assert len(buttons) == 1
    button = buttons[0]
    if relationship == "partner":
        assert 'data-meal-retract-partner="true"' in button
        token = re.search(r'data-meal-retraction-token="([^"]+)"', button)
        assert token is not None
        assert _matches_kiosk_meal_retraction(token.group(1), actor, signup)
        _post(kiosk_client, signup, token.group(1))
        signup.refresh_from_db()
        charge.refresh_from_db()
        assert signup.status == MealSignup.Status.RETRACTED
        assert charge.deleted_at is not None
    else:
        assert 'data-meal-retract-partner="false"' in button


@pytest.mark.django_db
def test_breakfast_companion_cannot_see_or_retract_guardian_booking(kiosk_client, monkeypatch):
    _camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch)
    companion = ParticipantFamilyMember.objects.create(
        guardian=actor, first_name="Begleitung", last_name="Muster", role=ParticipantFamilyMember.Role.COMPANION
    )
    companion.pin.set_pin("987654")
    companion.pin.save()
    session = kiosk_client.session
    authenticate_kiosk_session(session, actor, family_member=companion)
    session.save()
    response = kiosk_client.get(reverse("kiosk-home"))
    assert response.status_code == 200
    html = response.content.decode()
    assert f'data-meal-signup-id="{signup.pk}"' not in html
    assert _post(kiosk_client, signup).status_code == 200
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None


@pytest.mark.django_db
def test_breakfast_retraction_stays_disabled_when_meals_feature_is_off(kiosk_client, monkeypatch):
    camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch)
    CampFeatureOverride.objects.update_or_create(camp=camp, feature_id="meals", defaults={"enabled": False})
    assert _post(kiosk_client, signup).status_code == 403
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.ACTIVE
    assert charge.deleted_at is None


@pytest.mark.django_db
def test_breakfast_pre_camp_retraction_in_central_kiosk(kiosk_client, monkeypatch):
    _camp, actor, signup, charge = _scenario(kiosk_client, monkeypatch)
    page = kiosk_client.get(reverse("central-kiosk-home"))
    assert page.status_code == 200
    assert f'data-meal-signup-id="{signup.pk}"' in page.content.decode()
    response = kiosk_client.post(reverse("central-kiosk-home"), {"action": "meal_retract", "meal_signup_id": signup.pk})
    assert response.status_code == 302
    signup.refresh_from_db()
    charge.refresh_from_db()
    assert signup.status == MealSignup.Status.RETRACTED
    assert charge.deleted_at is not None
