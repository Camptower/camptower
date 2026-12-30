"""Private installed PWA. No actual payments, deliveries, external admission or production data."""

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from billing.models import (
    Charge,
    MealBookingOverride,
    MealOrder,
    MealSignup,
    OfflineShiftOperation,
    Payment,
    PriceRule,
    ShiftAssignment,
)
from tests.test_offline_shifts import actor as actor
from tests.test_offline_shifts import offer as offer
from tests.test_offline_shifts import post, send, signed

pytestmark = pytest.mark.django_db


@pytest.fixture
def menu(offer, settings):
    settings.OFFLINE_SHIFT_AUTHORITY.scopes = ("drinks", "meals", "shifts")
    camp = offer.camp
    camp.ends_on += timedelta(days=1)
    camp.save()
    drink = PriceRule.objects.create(camp=camp, kind="drink", name="Wasser 0,5 l", unit_price="1.50")
    PriceRule.objects.create(camp=camp, kind="drink", name="Ada Test privat", unit_price="2.50")
    for meal in ["dinner", "breakfast"]:
        PriceRule.objects.create(
            camp=camp, kind="meal", meal_type=meal, name="Privater Freitext", is_default=True, unit_price="6.50"
        )
    return drink


def catalog(client):
    response = post(client, "catalog")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    return response.json()


def choice(snapshot, kind, index=0):
    entry = [entry for entry in snapshot["items"] if entry[0] == kind][index]
    return ref(snapshot, entry)


def ref(snapshot, entry):
    # The opaque reference includes exactly what the browser displayed at confirmation.
    content = json.dumps([snapshot["catalog"], *entry], separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()[:32]


def test_catalog_is_automatic_bounded_and_contains_no_personal_or_free_text(client, menu):
    snapshot = catalog(client)
    assert len(snapshot["tickets"]) == len({t["operation"] for t in snapshot["tickets"]}) == 12
    assert all(len(t["data_key"]) == len(t["device_key"]) == 64 for t in snapshot["tickets"])
    assert "Ada" not in str(snapshot)
    assert "privat" not in str(snapshot).lower()
    assert "participant" not in str(snapshot)
    assert {item[0] for item in snapshot["items"]} == {"drink", "meal", "shift"}
    assert [item[1] for item in snapshot["items"] if item[0] == "drink"] == ["Wasser 0,5 l"]
    assert len([item for item in snapshot["items"] if item[0] == "meal"]) == 8
    assert datetime.fromisoformat(snapshot["expires_at"]) > timezone.now() + timedelta(minutes=10)
    assert not Charge.objects.exists()
    assert not MealSignup.objects.exists()
    assert not ShiftAssignment.objects.exists()


def test_catalog_disabled_by_default_and_no_implicit_financial_grant(client, offer, menu, settings):
    settings.OFFLINE_SHIFT_AUTHORITY.scopes = ("shifts",)
    assert {item[0] for item in catalog(client)["items"]} == {"shift"}
    settings.OFFLINE_SHIFT_AUTHORITY = None
    assert post(client, "catalog").status_code == 404


def test_separate_same_drinks_then_dinner_and_shift_use_distinct_atomic_receipts(client, menu, actor, offer):
    snapshot = catalog(client)
    for ticket, kind in zip(snapshot["tickets"][:4], ("drink", "drink", "meal", "shift"), strict=True):
        reference = choice(snapshot, kind)
        receipt = send(client, ticket, "claim", reference).json()
        assert receipt["state"] == "committed" and receipt["kind"] == kind
        assert receipt["operation"] == ticket["operation"] and receipt["choice"] == reference
        assert send(client, ticket, "status").json() == receipt
        assert send(client, ticket, "claim", reference).json() == receipt
        assert send(client, ticket, "claim", "f" * 32).status_code == 409
    drinks = Charge.objects.filter(kind="drink", participant=actor, kiosk_booked_by=actor)
    assert drinks.count() == 2
    assert {d.kiosk_confirmation_nonce.hex for d in drinks} == {t["operation"] for t in snapshot["tickets"][:2]}
    assert all(d.unit_price == Decimal("1.50") and d.quantity == 1 and d.occurred_on == offer.date for d in drinks)
    signup = MealSignup.objects.get(participant=actor, family_member=None)
    assert signup.charge.kiosk_booked_by == actor and signup.charge.unit_price == Decimal("6.50")
    assert ShiftAssignment.objects.get(shift=offer).participant == actor
    assert OfflineShiftOperation.objects.filter(state="committed").count() == 4
    assert Charge.objects.count() == 3 and not Payment.objects.exists()


@pytest.mark.parametrize("kind", ["drink", "meal", "shift"])
def test_tampered_display_or_additional_amount_does_not_authorize_another_booking(client, menu, kind):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    entry = next(i for i in snapshot["items"] if i[0] == kind)
    entry[-1] = "0.01"
    assert send(client, ticket, "claim", ref(snapshot, entry)).status_code == 422
    command = signed(client, ticket, "claim", ref(snapshot, entry))
    assert post(client, "claim", **command, occurred_on="2020-01-01").status_code == 400
    assert post(client, "claim", **command, amount=1).status_code == 400
    assert not Charge.objects.exists() and not ShiftAssignment.objects.exists()


@pytest.mark.parametrize("change", ["price", "archive", "delete", "scope", "price_aba", "archive_aba", "duplicate"])
def test_drink_version_must_hold_throughout_the_server_interval(client, menu, change):
    snapshot = catalog(client)
    command = choice(snapshot, "drink")
    if change == "price":
        menu.unit_price = "2.00"
        menu.save()
    elif change == "archive":
        menu.is_archived = True
        menu.save()
    elif change == "delete":
        menu.delete()
    elif change == "scope":
        menu.applies_to_adults = False
        menu.save()
    elif change == "duplicate":
        PriceRule.objects.create(camp=menu.camp, kind="drink", name=menu.name, unit_price="1.50")
    elif change == "price_aba":
        menu.unit_price = "3.00"
        menu.save()
        menu.unit_price = "1.50"
        menu.save()
    else:
        menu.is_archived = True
        menu.save()
        menu.is_archived = False
        menu.save()
    ticket = snapshot["tickets"][0]
    receipt = send(client, ticket, "claim", command).json()
    assert receipt["state"] == "conflict" and receipt["reason"] == "offer_changed"
    assert send(client, ticket, "status").json() == receipt
    assert not Charge.objects.exists()


@pytest.mark.parametrize("change", ["order", "closed", "order_aba", "closed_aba", "price", "signup", "retracted"])
def test_dinner_cutoff_and_already_changed_meal_are_never_overwritten(client, actor, menu, offer, change):
    snapshot = catalog(client)
    dinner = next(i for i in snapshot["items"] if i[0] == "meal" and i[1] == "Abendessen")
    day = datetime.fromisoformat(dinner[3]).date()
    if change.startswith("order"):
        order = MealOrder.objects.create(camp=actor.camp, meal_date=day)
        if change == "order_aba":
            order.is_sent = False
            order.save()
    elif change.startswith("closed"):
        override = MealBookingOverride.objects.create(camp=actor.camp, meal_date=day, meal="dinner", state="closed")
        if change == "closed_aba":
            override.state = "open"
            override.save()
    elif change == "price":
        PriceRule.objects.create(
            camp=actor.camp, kind="meal", meal_type="dinner", meal_date=day, name="Tagespreis", unit_price="8.50"
        )
    else:
        MealSignup.objects.create(
            participant=actor,
            meal_date=day,
            meal="dinner",
            variant="vegan",
            status="retracted" if change == "retracted" else "active",
        )
    before = list(MealSignup.objects.values())
    receipt = send(client, snapshot["tickets"][0], "claim", ref(snapshot, dinner)).json()
    assert receipt["state"] == "conflict" and receipt["reason"] in {"offer_changed", "meal_closed", "existing_meal"}
    assert list(MealSignup.objects.values()) == before
    assert not Charge.objects.exists()


def test_reauthentication_with_same_device_and_pin_releases_only_the_same_owner(client, actor, menu, settings):
    snapshot = catalog(client)
    identifier = choice(snapshot, "drink")
    session = client.session
    session.cycle_key()
    client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key
    assert send(client, snapshot["tickets"][0], "claim", identifier).json()["state"] == "committed"
    actor.pin.set_pin("978623")
    actor.pin.save()
    assert post(client, "challenge", operation=snapshot["tickets"][1]["operation"]).status_code == 403
    assert Charge.objects.count() == 1


def test_server_logout_prevents_automatic_submission_even_if_browser_cleanup_fails(client, actor, menu):
    from tests.kiosk_helpers import authenticate_kiosk_session

    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    assert client.post("/kiosk/logout/").status_code == 302
    session = client.session
    session["kiosk_mode"] = "private"
    authenticate_kiosk_session(session, actor)
    session.save()
    assert send(client, ticket, "status").json()["state"] == "review"
    assert send(client, ticket, "claim", choice(snapshot, "drink")).json()["state"] == "review"
    assert not Charge.objects.exists()


@pytest.mark.parametrize("kind", ["drink", "meal"])
def test_failed_final_identity_check_rolls_back_effect_journal_and_notifications(
    client, menu, monkeypatch, kind, django_capture_on_commit_callbacks
):
    from billing import offline_catalog

    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    save = offline_catalog.book_cost

    def delayed(*args):
        outcome = save(*args)
        assert not outcome and Charge.objects.count() == 1
        future = timezone.now() + timedelta(seconds=31)
        monkeypatch.setattr(timezone, "now", lambda: future)
        return outcome

    monkeypatch.setattr(offline_catalog, "book_cost", delayed)
    with django_capture_on_commit_callbacks() as callbacks:
        assert send(client, ticket, "claim", choice(snapshot, kind)).status_code == 403
    assert callbacks == []
    assert not Charge.objects.exists() and not MealSignup.objects.exists()
    assert OfflineShiftOperation.objects.get(pk=ticket["operation"]).state == "prepared"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("race", ["drink", "meal", "two_meal_tickets", "two_drink_tickets", "price"])
def test_concurrent_replay_or_edit_has_one_outcome_per_intention(client, menu, race):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections, connection, connections, transaction
    from django.test import Client

    from billing.services import lock_camp_price_rules_for_update

    if connection.vendor != "postgresql":
        pytest.skip("Concurrent writers need PostgreSQL row locks")
    start = Barrier(2)
    snapshot = catalog(client)
    kind = "meal" if "meal" in race else "drink"
    first, second = snapshot["tickets"][:2]
    command = signed(client, first, "claim", choice(snapshot, kind))
    other = Client()
    other.cookies = deepcopy(client.cookies)
    second_command = signed(other, second, "claim", choice(snapshot, kind)) if race.startswith("two") else command

    def submit(browser, data, edit=False):
        close_old_connections()
        try:
            start.wait(timeout=10)
            if edit:
                with transaction.atomic():
                    _, rules = lock_camp_price_rules_for_update(menu.camp_id)
                    drink = rules[menu.pk]
                    drink.unit_price = Decimal("3.00")
                    drink.save()
                return "edited"
            reply = post(browser, "claim", **data)
            return reply.json().get("state", reply.status_code)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(submit, client, command)
        b = pool.submit(submit, other, second_command, race == "price")
        outcomes = [a.result(timeout=30), b.result(timeout=30)]
    if race == "price":
        assert outcomes[1] == "edited"
        assert outcomes[0] in {"committed", "conflict"}
    elif race == "two_meal_tickets":
        assert set(outcomes) == {"committed", "conflict"}
    elif race == "two_drink_tickets":
        assert outcomes == ["committed", "committed"]
    else:
        assert set(outcomes) == {"committed", 403}
    assert OfflineShiftOperation.objects.filter(state="committed").count() == outcomes.count("committed")
    assert Charge.objects.count() == outcomes.count("committed")
    if kind == "meal":
        assert MealSignup.objects.get().charge == Charge.objects.get()
    else:
        assert all(charge.unit_price == Decimal("1.50") for charge in Charge.objects.all())
    assert send(client, first, "status").json()["state"] in {"committed", "conflict"}


def test_still_open_tomorrow_dinner_after_reminder_matches_online_rules(client, menu, actor, monkeypatch):
    before = timezone.localtime().replace(hour=11, minute=45, second=0, microsecond=0)
    monkeypatch.setattr(timezone, "now", lambda: before)
    snapshot = catalog(client)
    tomorrow = before.date() + timedelta(days=1)
    dinner = next(i for i in snapshot["items"] if i[1] == "Abendessen" and i[3] == tomorrow.isoformat())
    after = before + timedelta(minutes=16)
    assert before.time() < actor.camp.meal_booking_cutoff_time < after.time()
    monkeypatch.setattr(timezone, "now", lambda: after)
    result = send(client, snapshot["tickets"][0], "claim", ref(snapshot, dinner)).json()
    assert result["state"] == "committed"
    assert MealSignup.objects.get(meal="dinner", meal_date=tomorrow, participant=actor).charge == Charge.objects.get()
    assert Charge.objects.get().created_at == after
    assert Charge.objects.get().occurred_on == tomorrow
    assert not Payment.objects.exists()


def test_retry_of_lost_first_drink_plus_second_intent_totals_three_euros(client, menu, actor):
    from billing.services import calculate_available_credit, calculate_participant_settlement

    balance = calculate_participant_settlement(actor).balance
    assert calculate_available_credit(actor) == Decimal("0.00")
    snapshot = catalog(client)
    first, second = snapshot["tickets"][:2]
    selected = choice(snapshot, "drink")
    receipt = send(client, first, "claim", selected).json()
    assert send(client, first, "status").json() == send(client, first, "claim", selected).json() == receipt
    assert send(client, second, "claim", selected).json()["state"] == "committed"
    assert Charge.objects.count() == 2
    assert calculate_participant_settlement(actor).balance - balance == Decimal("3.00")
    assert not Payment.objects.exists()


@pytest.mark.parametrize("kind", ["drink", "meal", "shift"])
def test_actor_scope_rechecked_during_admission(client, menu, settings, kind):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]

    def revoke(claim):
        assert claim.scope == kind + "s"
        assert claim.operation == ticket["operation"]
        settings.OFFLINE_SHIFT_AUTHORITY.scopes = tuple(
            s for s in settings.OFFLINE_SHIFT_AUTHORITY.scopes if s != claim.scope
        )
        return claim

    settings.OFFLINE_SHIFT_AUTHORITY.admit = revoke
    assert send(client, ticket, "claim", choice(snapshot, kind)).status_code == 403
    assert not Charge.objects.exists() and not ShiftAssignment.objects.exists()
    assert OfflineShiftOperation.objects.get(pk=ticket["operation"]).state == "prepared"


@pytest.mark.parametrize(
    "change", ["login", "pin", "clock", "switch", "restore", "device", "consent", "role", "maintenance"]
)
def test_cost_claim_needs_current_camp_identity_and_authority(client, actor, menu, settings, monkeypatch, change):
    from django.contrib.sessions.models import Session
    from django.http import HttpResponse

    from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, set_kiosk_access_cookie
    from billing.models import Camp, CampConsentDefinitionVersion, CampFeatureOverride, CampKioskAccess

    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    command = signed(client, ticket, "claim", choice(snapshot, "drink"))
    access = CampKioskAccess.objects.get(camp=actor.camp)
    if change == "login":
        Session.objects.filter(session_key=client.session.session_key).delete()
    elif change == "pin":
        actor.pin.set_pin("458937")
        actor.pin.save()
    elif change == "clock":
        later = timezone.now() + timedelta(hours=1)
        monkeypatch.setattr(timezone, "now", lambda: later)
        # A stale challenge fails first. Even a fresh proof cannot extend the catalog.
        assert post(client, "claim", **command).status_code == 403
        command = signed(client, ticket, "claim", choice(snapshot, "drink"))
    elif change == "switch":
        CampFeatureOverride.objects.create(camp=actor.camp, feature_id="drinks", enabled=False)
    elif change == "restore":
        settings.OFFLINE_SHIFT_AUTHORITY.generation = "generation-2"
    elif change == "device":
        response = HttpResponse()
        set_kiosk_access_cookie(response, access)
        client.cookies[KIOSK_ACCESS_COOKIE_NAME] = response.cookies[KIOSK_ACCESS_COOKIE_NAME].value
    elif change == "role":
        settings.OFFLINE_SHIFT_AUTHORITY.revision = "2"
    elif change == "maintenance":
        Camp.objects.filter(pk=actor.camp.pk).update(kiosk_maintenance_enabled=True)
    else:
        CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
        CampConsentDefinitionVersion.objects.create(
            camp=actor.camp,
            kind=CampConsentDefinitionVersion.Kind.DECLARATION,
            key="test",
            version=1,
            title="Einwilligung",
            text="Beispiel",
            required=True,
        ).publish()
    response = post(client, "claim", **command)
    if change in {"role", "clock"}:
        assert response.json()["state"] == "review"
    elif change == "maintenance":
        assert response.status_code == 503 and response["X-CampTower-Notice"] == "maintenance"
    else:
        assert response.status_code == 403
    assert not Charge.objects.exists() and not Payment.objects.exists()
    assert OfflineShiftOperation.objects.get(pk=ticket["operation"]).state == "prepared"


def test_invalid_catalog_request_non_participants_and_csrf(client, menu, actor):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    strict.cookies = client.cookies
    assert post(strict, "catalog").status_code == 403
    for extra in [{"price": 1}, {"date": "2026-01-01"}, {"participant": actor.pk}, {"scopes": ["drinks"]}]:
        assert post(client, "catalog", **extra).status_code == 400
    session = client.session
    session["kiosk_mode"] = "central"
    session.save()
    assert post(client, "catalog").status_code == 403
    assert not OfflineShiftOperation.objects.exists()


def test_one_confirmed_meal_cannot_be_overwritten_by_the_other_variant(client, menu, actor):
    snapshot = catalog(client)
    first, second = snapshot["tickets"][:2]
    normal, vegan = [i for i in snapshot["items"] if i[1] == "Abendessen"][:2]
    assert normal[3] == vegan[3]
    assert send(client, first, "claim", ref(snapshot, normal)).json()["state"] == "committed"
    current = send(client, second, "claim", ref(snapshot, vegan)).json()
    assert current["state"] == "conflict" and current["reason"] == "existing_meal"
    assert MealSignup.objects.get(participant=actor).variant == "normal"
    assert Charge.objects.count() == 1


def test_replay_never_restores_a_cancelled_drink(client, menu):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    selected = choice(snapshot, "drink")
    receipt = send(client, ticket, "claim", selected).json()
    charge = Charge.objects.get()
    charge.deleted_at = timezone.now()
    charge.save()
    assert send(client, ticket, "claim", selected).json() == receipt
    assert Charge.objects.get().deleted_at is not None


@pytest.mark.parametrize("status", ["pending_approval", "settled", "cancelled"])
def test_non_current_participant_is_blocked_on_both_issue_and_replay(client, actor, menu, status):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    command = signed(client, ticket, "claim", choice(snapshot, "drink"))
    actor.status = status
    actor.save()
    assert post(client, "catalog").status_code == 403
    assert post(client, "claim", **command).status_code == 403
    assert not Charge.objects.exists()


@pytest.mark.parametrize("method", ["update", "bulk_update", "offline_disabled", "bulk_create"])
def test_transient_price_change_with_identical_endpoints_is_not_a_valid_time_proof(client, settings, menu, method):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    authority = settings.OFFLINE_SHIFT_AUTHORITY
    if method == "offline_disabled":
        settings.OFFLINE_SHIFT_AUTHORITY = None
    if method == "bulk_create":
        alternate = PriceRule(camp=menu.camp, kind="drink", name=menu.name, unit_price="2.90")
        PriceRule.objects.bulk_create([alternate])
        alternate.delete()
    else:
        for price in ["3.00", "1.50"]:
            menu.unit_price = price
            if method == "update":
                PriceRule.objects.filter(pk=menu.pk).update(unit_price=price)
            elif method == "bulk_update":
                PriceRule.objects.bulk_update([menu], ["unit_price"])
            else:
                menu.save()
    settings.OFFLINE_SHIFT_AUTHORITY = authority
    result = send(client, ticket, "claim", choice(snapshot, "drink")).json()
    assert result["state"] == "conflict" and result["reason"] == "offer_changed"
    assert not Charge.objects.exists()


def test_expired_catalog_receipt_requires_current_scope_and_never_issues_a_second_charge(
    client, menu, settings, monkeypatch
):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    receipt = send(client, ticket, "claim", choice(snapshot, "drink")).json()
    future = timezone.now() + timedelta(hours=1, minutes=1)
    monkeypatch.setattr(timezone, "now", lambda: future)
    assert send(client, ticket, "status").json() == receipt
    settings.OFFLINE_SHIFT_AUTHORITY.scopes = ("shifts",)
    denied = send(client, ticket, "status")
    assert denied.status_code == 403
    assert "Wasser" not in str(denied.content)
    assert Charge.objects.count() == 1


def test_revalidation_of_unchanged_catalog_reuses_ids_without_releasing_secrets(client, menu):
    snapshot = catalog(client)
    for _ in range(12):
        fresh = post(client, "catalog", known=snapshot["catalog"])
        assert fresh.status_code == 200
        assert fresh.json()["catalog"] == snapshot["catalog"]
        assert fresh.json()["tickets"] == [] and fresh.json()["unchanged"] is True
        assert fresh.json()["expires_at"] == snapshot["expires_at"]
        assert fresh.json()["items"] == snapshot["items"]
        assert fresh.json()["available"] == snapshot["available"]
    assert OfflineShiftOperation.objects.count() == 12
    menu.unit_price = "1.60"
    menu.save()
    new = post(client, "catalog", known=snapshot["catalog"]).json()
    assert new["catalog"] != snapshot["catalog"] and len(new["tickets"]) == 12
    assert not {t["operation"] for t in new["tickets"]} & {t["operation"] for t in snapshot["tickets"]}


def test_server_logout_revokes_prior_catalog_even_during_admission_outage(client, actor, menu, settings):
    from tests.kiosk_helpers import authenticate_kiosk_session

    snapshot = catalog(client)
    authority = settings.OFFLINE_SHIFT_AUTHORITY
    settings.OFFLINE_SHIFT_AUTHORITY = None
    assert client.post("/kiosk/logout/").status_code == 302
    settings.OFFLINE_SHIFT_AUTHORITY = authority
    session = client.session
    session["kiosk_mode"] = "private"
    authenticate_kiosk_session(session, actor)
    session.save()
    reply = send(client, snapshot["tickets"][0], "claim", choice(snapshot, "drink")).json()
    assert reply["state"] == "review"
    assert not Charge.objects.exists()


def test_tomorrows_catering_quantity_is_unchanged_if_sent_since_snapshot(client, actor, menu):
    from billing.models import Participant
    from billing.services import calculate_meal_overview

    tomorrow = timezone.localdate() + timedelta(days=1)
    other = Participant.objects.create(camp=actor.camp, first_name="Jo", last_name="Probe")
    MealSignup.objects.create(participant=other, meal_date=tomorrow, meal="dinner", variant="vegan")
    snapshot = catalog(client)
    dinner = next(i for i in snapshot["items"] if i[1] == "Abendessen" and i[3] == tomorrow.isoformat())
    order = MealOrder.objects.create(camp=actor.camp, meal_date=tomorrow)
    sent = calculate_meal_overview(actor.camp)
    result = send(client, snapshot["tickets"][0], "claim", ref(snapshot, dinner)).json()
    assert result["state"] == "conflict" and result["reason"] == "meal_closed"
    assert MealOrder.objects.get(pk=order.pk).is_sent is True
    assert calculate_meal_overview(actor.camp) == sent
    assert MealSignup.objects.get().participant == other
    assert not Charge.objects.exists()


def test_rollback_guard_preserves_issued_catalogs_and_effects(client, menu):
    from importlib import import_module

    from django.apps import apps
    from django.db import connection
    from django.db.migrations.exceptions import IrreversibleError

    migration = import_module("billing.migrations.0118_private_offline_catalog")
    rollback = migration.Migration.operations[-1].reverse_code
    rollback(apps, connection.schema_editor())
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    receipt = send(client, ticket, "claim", choice(snapshot, "drink")).json()
    with pytest.raises(IrreversibleError, match="Buchungsbelege"):
        rollback(apps, connection.schema_editor())
    assert send(client, ticket, "status").json() == receipt
    assert Charge.objects.count() == 1


@pytest.mark.parametrize("kind", ["drink", "meal", "shift"])
def test_unique_receipt_constraint_prevents_mixed_or_missing_effects(client, menu, kind):
    from django.db import IntegrityError, transaction

    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    result = send(client, ticket, "claim", choice(snapshot, kind)).json()
    assert result["state"] == "committed"
    journal = OfflineShiftOperation.objects.filter(pk=ticket["operation"])
    with pytest.raises(IntegrityError), transaction.atomic():
        journal.update(assignment_id=1, charge_id=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        journal.update(assignment_id=None, charge_id=None)
    assert send(client, ticket, "status").json() == result


def test_catalog_limit_never_destroys_earlier_request(client, menu):
    original = catalog(client)
    for _ in range(9):
        catalog(client)
    reply = post(client, "catalog")
    assert reply.status_code == 429
    assert 0 < int(reply["Retry-After"]) <= 600
    assert send(client, original["tickets"][0], "claim", choice(original, "drink")).json()["state"] == "committed"
    assert Charge.objects.count() == 1


@pytest.mark.parametrize("kind", ["drink", "meal"])
@pytest.mark.parametrize("method", ["update", "bulk_update", "bulk_create"])
def test_orm_price_history_keeps_independent_family_available(client, menu, kind, method):
    """A changed drink cannot block an unchanged meal from the same offline session, and vice versa."""
    snapshot = catalog(client)
    rule = PriceRule.objects.filter(camp=menu.camp, kind=kind).first()
    if method == "bulk_create":
        PriceRule.objects.bulk_create([PriceRule(camp=menu.camp, kind=kind, name="Tee", unit_price="1.00")])
    elif method == "update":
        PriceRule.objects.filter(pk=rule.pk).update(unit_price="8.20")
    else:
        rule.unit_price = Decimal("8.20")
        PriceRule.objects.bulk_update([rule], ["unit_price"])
    other = "drink" if kind == "meal" else "meal"
    failed = send(client, snapshot["tickets"][0], "claim", choice(snapshot, kind)).json()
    assert failed["state"] == "conflict" and failed["reason"] == "offer_changed"
    accepted = send(client, snapshot["tickets"][1], "claim", choice(snapshot, other)).json()
    assert accepted["state"] == "committed" and accepted["kind"] == other
    assert Charge.objects.count() == 1 and not Payment.objects.exists()


def test_confirmed_meal_is_hidden_from_active_choices_but_not_disclosed_in_cold_storage(client, menu):
    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    meal = next(i for i in snapshot["items"] if i[0] == "meal")
    assert send(client, ticket, "claim", ref(snapshot, meal)).json()["state"] == "committed"
    fresh = post(client, "catalog", known=snapshot["catalog"]).json()
    assert fresh["items"] == snapshot["items"]
    assert fresh["catalog"] == snapshot["catalog"]
    for entry in fresh["items"]:
        if entry[0] == "meal":
            same_meal = entry[1] == meal[1] and entry[3] == meal[3]
            assert (ref(fresh, entry) in fresh["available"]) is not same_meal


def test_late_offline_return_can_still_check_an_expired_id_after_catalog_refresh(client, menu):
    """The server cannot infer which of its issued slots still have local ciphertext."""
    from billing.models import OfflineCatalog

    old = catalog(client)
    ticket = old["tickets"][0]
    expiry = timezone.now() - timedelta(days=8)
    OfflineCatalog.objects.filter(pk=old["catalog"]).update(issued_at=expiry - timedelta(hours=1), expires_at=expiry)
    OfflineShiftOperation.objects.filter(catalog_id=old["catalog"]).update(expires_at=expiry)
    fresh = catalog(client)
    assert send(client, ticket, "status").json()["state"] == "review"
    assert send(client, ticket, "claim", choice(old, "drink")).json()["state"] == "review"
    assert send(client, ticket, "abort").json()["state"] == "aborted"
    assert not Charge.objects.exists()
    assert send(client, fresh["tickets"][0], "claim", choice(fresh, "drink")).json()["state"] == "committed"
    assert Charge.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["meal-booking-override", "meal-order-mark-sent"])
def test_online_catering_close_during_offline_admission_blocks_charge(client, menu, settings, route):
    """The actual authorized management request commits on another connection before the claim resumes."""
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections, connections
    from django.test import Client
    from django.urls import reverse

    from tests.factories import UserFactory

    snapshot = catalog(client)
    ticket = snapshot["tickets"][0]
    day = menu.camp.ends_on
    dinner = next(i for i in snapshot["items"] if i[1] == "Abendessen" and i[3] == day.isoformat())
    manager = Client()
    manager.force_login(UserFactory(is_staff=True, is_superuser=True))

    def close_dinner():
        close_old_connections()
        try:
            data = (
                {"meal_date": day.isoformat(), "meal": "dinner", "state": "closed"}
                if route == "meal-booking-override"
                else {}
            )
            return manager.post(reverse(route, args=[menu.camp_id]), data).status_code
        finally:
            connections.close_all()

    def admit(claim):
        assert claim.scope == "meals"
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(close_dinner).result(timeout=10) == 302
        return claim

    settings.OFFLINE_SHIFT_AUTHORITY.admit = admit
    result = send(client, ticket, "claim", ref(snapshot, dinner)).json()
    assert result["state"] == "conflict" and result["reason"] == "meal_closed"
    assert send(client, ticket, "status").json() == result
    assert send(client, ticket, "claim", ref(snapshot, dinner)).json() == result
    if route == "meal-booking-override":
        assert MealBookingOverride.objects.get(camp=menu.camp, meal_date=day).state == "closed"
    else:
        assert MealOrder.objects.get(camp=menu.camp, meal_date=day).is_sent
    assert not MealSignup.objects.exists() and not Charge.objects.exists()
    assert not Payment.objects.exists()
