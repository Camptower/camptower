"""One private kiosk, one open slot, no financial side effects."""

import hashlib
import hmac
from copy import deepcopy
from datetime import UTC, datetime, time, timedelta

import pytest
from django.http import HttpResponse
from django.utils import timezone

from billing.kiosk_access import KIOSK_ACCESS_COOKIE_NAME, set_kiosk_access_cookie
from billing.models import Camp, CampKioskAccess, Participant, Shift, ShiftAssignment
from tests.kiosk_helpers import authenticate_kiosk_session

ROOT = "/kiosk/offline/v1/"
pytestmark = pytest.mark.django_db


@pytest.fixture
def actor(client, _initial_kiosk_pin_hash):
    today = timezone.localdate()
    camp = Camp.objects.create(name="Testcamp", year=today.year, starts_on=today, ends_on=today, is_active=True)
    access = CampKioskAccess.objects.create(camp=camp, pin_hash=_initial_kiosk_pin_hash)
    response = HttpResponse()
    set_kiosk_access_cookie(response, access)
    client.cookies[KIOSK_ACCESS_COOKIE_NAME] = response.cookies[KIOSK_ACCESS_COOKIE_NAME].value
    person = Participant.objects.create(
        camp=camp, first_name="Ada", last_name="Test", birth_date=today.replace(year=2000)
    )
    person.pin.pin_hash = _initial_kiosk_pin_hash
    person.pin.must_set_pin = False
    person.pin.save()
    session = client.session
    session["kiosk_mode"] = "private"
    authenticate_kiosk_session(session, person)
    session.save()
    return person


@pytest.fixture
def offer(actor, settings, monkeypatch):
    from tests.offline_authority import TestAuthority

    settings.OFFLINE_SHIFT_AUTHORITY = TestAuthority()
    # Deterministic local morning, including on CI runs just before midnight.
    moment = timezone.localtime().replace(hour=8, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(timezone, "now", lambda: moment)
    return Shift.objects.create(
        camp=actor.camp, name="Küche", date=moment.date(), start_time=time(18), end_time=time(19)
    )


def post(client, route, **fields):
    return client.post(ROOT + route + "/", fields, content_type="application/json")


def prepare(client):
    response = post(client, "prepare")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    return response.json()


def signed(client, plan, action, ref=""):
    op = plan["operation"]
    challenge = post(client, "challenge", operation=op).json()["challenge"]
    message = f"1:{op}:{challenge}:{action}:{ref}"
    proof = hmac.new(bytes.fromhex(plan["device_key"]), message.encode(), hashlib.sha256).hexdigest()
    return {"operation": op, "challenge": challenge, "proof": proof, "choice": ref}


def send(client, plan, action, ref=""):
    return post(client, action, **signed(client, plan, action, ref))


def test_unconfigured_has_no_ui_or_preparation(client, actor):
    assert b"/kiosk/offline/" not in client.get("/kiosk/shifts/").content
    assert post(client, "prepare").status_code == 404
    assert client.get("/kiosk/offline/").status_code == 404


@pytest.mark.parametrize("missing", ["current", "admit", "instance"])
def test_incomplete_authority_does_not_offer_or_cache_an_offline_plan(client, actor, settings, missing):
    from tests.offline_authority import TestAuthority

    adapter = TestAuthority()
    if missing == "instance":
        settings.OFFLINE_SHIFT_AUTHORITY = TestAuthority
    else:
        setattr(adapter, missing, None)
        settings.OFFLINE_SHIFT_AUTHORITY = adapter
    assert b"/kiosk/offline/" not in client.get("/kiosk/shifts/").content
    assert b"shifts-v1" not in client.get("/kiosk/service-worker.js").content
    assert b"private-v2" not in client.get("/kiosk/service-worker.js").content.replace(b"\\u002D", b"-")
    assert client.get("/kiosk/offline/").status_code == 404
    assert post(client, "prepare").status_code == 404


def test_private_entry_and_single_effect(client, offer):
    from billing.models import Charge, Payment

    assert b"/kiosk/offline/" in client.get("/kiosk/shifts/").content
    plan = prepare(client)
    ref = plan["offers"][0]["choice"]
    first = send(client, plan, "claim", ref)
    assert first.json()["state"] == "committed"
    assert send(client, plan, "status").json() == first.json()
    assert send(client, plan, "claim", ref).json() == first.json()
    assert ShiftAssignment.objects.filter(shift=offer).count() == 1
    assert not Charge.objects.exists()
    assert not Payment.objects.exists()


@pytest.mark.parametrize("reason", ["minor", "unknown_age", "child", "companion", "invalid_birth_date"])
def test_unsuitable_accounts_have_no_entry(client, actor, offer, reason):
    if reason in {"minor", "unknown_age"}:
        actor.birth_date = offer.date - timedelta(days=14 * 365) if reason == "minor" else None
    elif reason == "invalid_birth_date":
        actor.birth_date = offer.date + timedelta(days=1)
    else:
        setattr(actor, "is_" + reason, True)
    actor.save()
    assert b"Offline vorbereiten" not in client.get("/kiosk/shifts/").content
    assert post(client, "prepare").status_code == 403


def test_bound_number_of_live_preparations(client, offer):
    from billing.models import OfflineShiftOperation

    for _ in range(10):
        prepare(client)
    reply = post(client, "prepare")
    assert reply.status_code == 429
    assert 0 < int(reply["Retry-After"]) <= 600
    assert OfflineShiftOperation.objects.count() == 10


def test_expiry_after_writing_rolls_back_both_rows(client, offer, monkeypatch):
    from billing import views
    from billing.models import OfflineShiftOperation

    book = views._book_open_kiosk_shifts

    def book_and_wait(*args):
        result = book(*args)
        assert ShiftAssignment.objects.count() == 1
        deadline = timezone.now() + timedelta(minutes=10)
        monkeypatch.setattr(timezone, "now", lambda: deadline)
        return result

    monkeypatch.setattr(views, "_book_open_kiosk_shifts", book_and_wait)
    plan = prepare(client)
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).status_code == 403
    assert OfflineShiftOperation.objects.get().state == "prepared"
    assert not ShiftAssignment.objects.exists()


def test_missing_or_unrecognized_preparation_is_not_created(client, offer):
    from billing.models import OfflineShiftOperation

    plan = prepare(client)
    command = signed(client, plan, "claim", plan["offers"][0]["choice"])
    OfflineShiftOperation.objects.all().delete()
    assert post(client, "claim", **command).status_code == 403
    assert post(client, "challenge", operation=plan["operation"]).status_code == 403
    assert not OfflineShiftOperation.objects.exists()
    assert not ShiftAssignment.objects.exists()


def test_unavailable_admission_and_expiry_of_grant(client, offer, settings, monkeypatch):
    from billing.offline_shifts import Grant

    def outage(claim):
        raise TimeoutError

    provider = settings.OFFLINE_SHIFT_AUTHORITY
    end = timezone.now() + timedelta(seconds=30)
    provider.current = lambda camp, person: Grant(
        provider.tenant, provider.generation, provider.revision, camp, person, end
    )
    provider.admit = outage
    plan = prepare(client)
    assert timezone.datetime.fromisoformat(plan["expires_at"]) == end
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).status_code == 503
    monkeypatch.setattr(timezone, "now", lambda: end)
    assert post(client, "challenge", operation=plan["operation"]).status_code == 403
    assert not ShiftAssignment.objects.exists()


def test_projection_has_no_names_or_arbitrary_text(client, offer):
    for name, description in (("Some private note", ""), ("Abwasch", "Private data")):
        Shift.objects.create(
            camp=offer.camp, name=name, date=offer.date, start_time=time(10), end_time=time(11), description=description
        )
    plan = prepare(client)
    assert len(plan["offers"]) == 1
    assert set(plan["offers"][0]) == {"choice", "category", "start", "end"}
    assert plan["offers"][0]["category"] == "Küche"
    assert not any(term in str(plan) for term in ("Ada", "Testcamp", "Private", "note", "participant_id"))


def test_public_schedule_does_not_depend_on_the_person_or_capacity(client, actor, offer):
    from billing.models import OfflineShiftOperation

    offer.required_slots = 2
    offer.save()
    initial = prepare(client)
    assert initial["schedule"] == [{"category": "Küche", "start": "18:00", "end": "19:00"}]
    ShiftAssignment.objects.create(shift=offer, participant=actor)
    own = prepare(client)
    other = Participant.objects.create(camp=actor.camp, first_name="B", last_name="Test")
    ShiftAssignment.objects.create(shift=offer, participant=other)
    full = prepare(client)
    for read_only in (own, full):
        assert read_only["state"] == "empty"
        assert read_only["schedule"] == initial["schedule"]
        assert not {"operation", "offers", "data_key", "device_key"}.intersection(read_only)
    assert OfflineShiftOperation.objects.count() == 1


@pytest.mark.parametrize(
    "reason",
    [
        "disabled",
        "pin",
        "archived",
        "minor",
        "unknown_age",
        "maintenance",
        "wrong_camp",
        "cookie",
        "logout",
        "central",
        "expired_session",
        "authority",
    ],
)
def test_revocation_at_reconnect(client, actor, offer, settings, reason):
    from django.contrib.sessions.models import Session

    from billing.models import CampFeatureOverride

    plan = prepare(client)
    request = signed(client, plan, "claim", plan["offers"][0]["choice"])
    if reason == "disabled":
        CampFeatureOverride.objects.create(camp=actor.camp, feature_id="shifts", enabled=False)
    elif reason == "pin":
        actor.pin.reset_pin()
        actor.pin.save()
    elif reason == "archived":
        Participant.objects.filter(pk=actor.pk).update(archived_at=timezone.now())
    elif reason in {"minor", "unknown_age"}:
        actor.birth_date = offer.date - timedelta(days=14 * 365) if reason == "minor" else None
        actor.save()
    elif reason == "maintenance":
        Camp.objects.filter(pk=actor.camp_id).update(kiosk_maintenance_enabled=True)
    elif reason == "wrong_camp":
        Camp.objects.filter(pk=actor.camp_id).update(is_active=False)
    elif reason == "cookie":
        client.cookies.pop(KIOSK_ACCESS_COOKIE_NAME)
    elif reason == "logout":
        client.post("/kiosk/logout/")
    elif reason == "central":
        session = client.session
        session["kiosk_mode"] = "central"
        session.save()
    elif reason == "expired_session":
        Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))
    else:
        settings.OFFLINE_SHIFT_AUTHORITY = None
    assert post(client, "claim", **request).status_code in {403, 404, 503}
    assert not ShiftAssignment.objects.exists()


@pytest.mark.parametrize("change", ["full", "time", "removed", "text", "offered", "own", "aba", "ambiguous"])
def test_offer_race_is_terminal_without_exchange(client, actor, offer, change):
    plan = prepare(client)
    ref = plan["offers"][0]["choice"]
    other = Participant.objects.create(camp=actor.camp, first_name="B", last_name="Test")
    if change == "time":
        Shift.objects.filter(pk=offer.pk).update(start_time=time(17))
    elif change == "removed":
        offer.delete()
    elif change == "text":
        Shift.objects.filter(pk=offer.pk).update(description="Amended")
    elif change == "ambiguous":
        Shift.objects.create(
            camp=offer.camp, name=offer.name, date=offer.date, start_time=offer.start_time, end_time=offer.end_time
        )
    else:
        assignment = ShiftAssignment.objects.create(
            shift=offer, participant=actor if change == "own" else other, offered_for_exchange=change == "offered"
        )
        if change == "aba":
            assignment.delete()
    before = list(ShiftAssignment.objects.values())
    result = send(client, plan, "claim", ref)
    assert result.json()["state"] == "conflict"
    assert send(client, plan, "claim", ref).json() == result.json()
    assert list(ShiftAssignment.objects.values()) == before


def test_challenge_and_choice_integrity(client, offer):
    plan = prepare(client)
    ref = plan["offers"][0]["choice"]
    command = signed(client, plan, "claim", ref)
    assert post(client, "claim", **command, participant=1).status_code == 400
    assert post(client, "claim", **{**command, "choice": "0" * 32}).status_code == 403
    assert post(client, "claim", **command).json()["state"] == "committed"
    assert post(client, "claim", **command).status_code == 403
    assert send(client, plan, "claim", "0" * 32).status_code == 409
    assert send(client, plan, "abort").json()["state"] == "committed"
    assert ShiftAssignment.objects.count() == 1


def test_aborted_operation_stays_aborted(client, offer):
    plan = prepare(client)
    assert send(client, plan, "abort").json()["state"] == "aborted"
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).status_code == 409
    assert not ShiftAssignment.objects.exists()


@pytest.mark.parametrize("change", ["session", "clock", "revision"])
def test_expired_preparation_cannot_be_extended(client, offer, settings, monkeypatch, change):
    plan = prepare(client)
    if change == "session":
        session = client.session
        session.cycle_key()
        from django.conf import settings as config

        client.cookies[config.SESSION_COOKIE_NAME] = session.session_key
    elif change == "clock":
        later = timezone.now() + timedelta(minutes=10)
        monkeypatch.setattr(timezone, "now", lambda: later)
    else:
        settings.OFFLINE_SHIFT_AUTHORITY.revision = "2"
    assert send(client, plan, "status").json()["state"] == "review"
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).json()["state"] == "review"
    assert not ShiftAssignment.objects.exists()


def test_admission_failure_rolls_back(client, offer, settings):
    plan = prepare(client)
    settings.OFFLINE_SHIFT_AUTHORITY.admit = lambda claim: None
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).status_code == 403
    assert not ShiftAssignment.objects.exists()
    assert send(client, plan, "status").json()["state"] == "prepared"


@pytest.mark.django_db(transaction=True)
def test_admission_precedes_local_write_transaction_and_is_not_repeated(client, offer, settings):
    from django.db import connection

    calls = []

    def authorize(claim):
        assert not connection.in_atomic_block
        assert timezone.now() < claim.until <= timezone.now() + timedelta(seconds=30)
        calls.append(claim)
        return claim

    settings.OFFLINE_SHIFT_AUTHORITY.admit = authorize
    plan = prepare(client)
    ref = plan["offers"][0]["choice"]
    assert send(client, plan, "claim", ref).json()["state"] == "committed"
    assert send(client, plan, "claim", ref).json()["state"] == "committed"
    assert len(calls) == 1
    assert calls[0].operation == plan["operation"]
    assert calls[0].camp_id == offer.camp_id


@pytest.mark.parametrize("field", ["camp_id", "participant_id", "generation", "tenant", "revision"])
def test_incomplete_or_foreign_grant_is_denied(client, offer, settings, field):
    from dataclasses import replace

    provider = settings.OFFLINE_SHIFT_AUTHORITY
    current = provider.current
    provider.current = lambda *args: replace(current(*args), **{field: 0 if field.endswith("_id") else ""})
    assert post(client, "prepare").status_code == 403
    assert not ShiftAssignment.objects.exists()


@pytest.mark.parametrize(
    "reason", ["another_cookie", "another_user", "generation", "tenant", "restore", "consent", "toggle"]
)
def test_cross_scope_and_consent_revocation(client, actor, offer, settings, reason):
    from billing.models import CampConsentDefinitionVersion, CampFeatureOverride

    plan = prepare(client)
    command = signed(client, plan, "claim", plan["offers"][0]["choice"])
    access = CampKioskAccess.objects.get(camp=actor.camp)
    if reason == "another_cookie":
        response = HttpResponse()
        set_kiosk_access_cookie(response, access)
        client.cookies[KIOSK_ACCESS_COOKIE_NAME] = response.cookies[KIOSK_ACCESS_COOKIE_NAME].value
    elif reason == "another_user":
        other = Participant.objects.create(
            camp=actor.camp, first_name="Another", last_name="Adult", birth_date=actor.birth_date
        )
        other.pin.pin_hash = actor.pin.pin_hash
        other.pin.must_set_pin = False
        other.pin.save()
        session = client.session
        authenticate_kiosk_session(session, other)
        session.save()
    elif reason == "generation":
        access.revoke_all()
        access.save()
    elif reason == "tenant":
        settings.OFFLINE_SHIFT_AUTHORITY.tenant = "second-tenant"
    elif reason == "restore":
        settings.OFFLINE_SHIFT_AUTHORITY.generation = "restored"
    elif reason == "consent":
        CampFeatureOverride.objects.create(camp=actor.camp, feature_id="consent", enabled=True)
        CampConsentDefinitionVersion.objects.create(
            camp=actor.camp,
            kind=CampConsentDefinitionVersion.Kind.DECLARATION,
            key="new",
            version=1,
            title="Einwilligung",
            text="Beispiel",
            required=True,
        ).publish()
    else:
        switch = CampFeatureOverride.objects.create(camp=actor.camp, feature_id="shifts", enabled=False)
        switch.enabled = True
        switch.save()
    response = post(client, "claim", **command)
    if reason == "toggle":
        assert response.json()["state"] == "review"
    else:
        assert response.status_code == 403
    assert not ShiftAssignment.objects.exists()


def test_expiration_while_waiting_for_admission(client, offer, settings, monkeypatch):
    def delayed(claim):
        monkeypatch.setattr(timezone, "now", lambda: claim.until)
        return claim

    settings.OFFLINE_SHIFT_AUTHORITY.admit = delayed
    plan = prepare(client)
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).status_code == 403
    assert not ShiftAssignment.objects.exists()


def test_no_ambiguous_or_already_taken_shifts(client, offer, actor):
    duplicate = Shift.objects.create(
        camp=actor.camp, name=offer.name, date=offer.date, start_time=offer.start_time, end_time=offer.end_time
    )
    assert prepare(client)["state"] == "empty"
    duplicate.description = "Keine eindeutige Unterscheidung in der Kurzansicht"
    duplicate.save()
    assert prepare(client)["state"] == "empty"
    duplicate.delete()
    offer.required_slots = 2
    offer.save()
    ShiftAssignment.objects.create(shift=offer, participant=actor)
    assert prepare(client)["state"] == "empty"


@pytest.mark.parametrize("month,day", [(3, 29), (10, 25)])
def test_ten_elapsed_minutes_across_berlin_clock_change(client, offer, monkeypatch, month, day):
    moment = datetime(2026, month, day, 0, 55, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: moment)
    Camp.objects.filter(pk=offer.camp_id).update(starts_on=moment.date(), ends_on=moment.date())
    Shift.objects.filter(pk=offer.pk).update(date=moment.date())
    plan = prepare(client)
    assert datetime.fromisoformat(plan["expires_at"]) == moment + timedelta(minutes=10)
    monkeypatch.setattr(timezone, "now", lambda: moment + timedelta(minutes=10))
    assert send(client, plan, "claim", plan["offers"][0]["choice"]).json()["state"] == "review"
    assert not ShiftAssignment.objects.exists()


@pytest.mark.parametrize("month,day", [(3, 29), (10, 25)])
def test_ambiguous_or_nonexistent_shift_time_is_excluded(client, offer, monkeypatch, month, day):
    moment = datetime(2026, month, day, 0, 30, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: moment)
    Camp.objects.filter(pk=offer.camp_id).update(starts_on=moment.date(), ends_on=moment.date())
    Shift.objects.filter(pk=offer.pk).update(date=moment.date(), start_time=time(2, 45))
    assert prepare(client)["state"] == "empty"


def test_api_is_csrf_protected_and_shell_is_anonymous(client, offer):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    strict.cookies = client.cookies
    assert post(strict, "prepare").status_code == 403
    shell = strict.get("/kiosk/offline/")
    assert shell.status_code == 200 and not shell.cookies
    assert shell["X-CampTower-Shell"] == "private-v2" and "no-store" in shell["Cache-Control"]
    assert b"fliegerlager-kiosk-v105-private-v2" in shell.content
    worker = strict.get("/kiosk/service-worker.js").content.replace(b"\\u002D", b"-")
    assert b'const CACHE_NAME = "fliegerlager-kiosk-v105-private-v2";' in worker
    assert not any(term in shell.content.decode() for term in ("Ada", "csrfmiddlewaretoken", "Testcamp", "Privattext"))
    assert b"offline-shifts.js" in worker
    for path in ["/central/kiosk/service-worker.js", "/service-worker.js"]:
        assert b"offline-shifts" not in strict.get(path).content.replace(b"\\u002D", b"-")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("race", ["same_command", "two_devices", "web", "abort"])
def test_concurrent_claims_leave_one_assignment(client, offer, actor, race):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections, connection, connections
    from django.test import Client

    from billing.models import OfflineShiftOperation

    if connection.vendor != "postgresql":
        pytest.skip("Concurrent writers need PostgreSQL row locks")
    start = Barrier(2)
    first = prepare(client)
    request = signed(client, first, "claim", first["offers"][0]["choice"])
    other = Client()
    other.cookies = deepcopy(client.cookies)
    if race == "two_devices":
        response = HttpResponse()
        set_kiosk_access_cookie(response, CampKioskAccess.objects.get(camp=actor.camp))
        other.cookies[KIOSK_ACCESS_COOKIE_NAME] = response.cookies[KIOSK_ACCESS_COOKIE_NAME].value
        second = prepare(other)
        other_request = signed(other, second, "claim", second["offers"][0]["choice"])
    elif race == "abort":
        message = f"1:{first['operation']}:{request['challenge']}:abort:"
        proof = hmac.new(bytes.fromhex(first["device_key"]), message.encode(), hashlib.sha256).hexdigest()
        other_request = {**request, "choice": "", "proof": proof}
    else:
        other_request = request

    def submit(browser, command, web=False):
        close_old_connections()
        try:
            start.wait(timeout=10)
            if web:
                return browser.post("/kiosk/shifts/", {"action": "bulk_signup", "shift_ids": [offer.pk]}).status_code
            reply = post(browser, "claim" if command["choice"] else "abort", **command)
            return reply.json().get("state", reply.status_code)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(submit, client, request)
        b = pool.submit(submit, other, other_request, race == "web")
        outcomes = [a.result(timeout=30), b.result(timeout=30)]
    assignments = ShiftAssignment.objects.filter(shift=offer, participant=actor).count()
    if race == "abort":
        assert outcomes in [["committed", 403], [403, "aborted"]]
        assert assignments == outcomes.count("committed")
        assert send(client, first, "status").json()["state"] == ("committed" if assignments else "aborted")
        return
    assert assignments == 1
    assert OfflineShiftOperation.objects.filter(state="committed").count() == outcomes.count("committed")
    if race == "web":
        assert outcomes[0] in {"committed", "conflict"} and outcomes[1] == 302
    elif race == "two_devices":
        assert set(outcomes) == {"committed", "conflict"}
    else:
        assert set(outcomes) == {"committed", 403}
    assert send(client, first, "status").json()["state"] in {"committed", "conflict"}
