"""Regression cases for the additive PostgreSQL staging extension."""

from decimal import Decimal
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command, get_commands
from django.db import IntegrityError, connection
from django.urls import reverse
from django.utils import timezone

from billing.models import (
    AttendanceDay,
    Camp,
    CampKioskAccess,
    Charge,
    ConsentGuardianInvite,
    ConsentPublicationNoticeJob,
    EmailDelivery,
    Expense,
    LocalSeedOwnership,
    MealSignup,
    Participant,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    Payment,
    PushMessage,
    PushSubscription,
    Shift,
    ShiftAssignment,
)
from billing.services import calculate_camp_settlements
from tests.factories import ChargeFactory
from tests.kiosk_helpers import authenticate_kiosk_session
from tests.test_seed_staging_demo import postgresql, seed

pytest_plugins = ["tests.test_seed_staging_demo"]
pytestmark = [pytest.mark.django_db, postgresql]
ACTIVITY = (AttendanceDay, Charge, MealSignup, Payment, ShiftAssignment)
UNCHANGED = (User, Camp, Participant, CampKioskAccess, ParticipantPin, ParticipantFamilyMemberPin)
TRACKED = (*UNCHANGED, *ACTIVITY, Shift, Expense, LocalSeedOwnership)


def authorize(monkeypatch):
    info = connection.connection.info
    monkeypatch.setenv("CAMPTOWER_ALLOW_STAGING_SEED", "extend-once")
    monkeypatch.setenv("CAMPTOWER_STAGING_HOST", info.host)
    monkeypatch.setenv("CAMPTOWER_STAGING_ROLE", info.user)


@pytest.fixture
def seeded(staging, monkeypatch):
    seed(staging)
    authorize(monkeypatch)
    return staging


def extend(database):
    assert "extend_staging_demo" in get_commands()
    call_command("extend_staging_demo", "--confirm", database)


def snapshot():
    return {model: list(model.objects.order_by("pk").values()) for model in TRACKED}


def test_extension_requires_first_seed(staging, monkeypatch):
    authorize(monkeypatch)
    before = snapshot()
    with pytest.raises(CommandError):
        extend(staging)
    assert snapshot() == before


@pytest.mark.parametrize(
    ("variable", "wrong"),
    [
        ("CAMPTOWER_ALLOW_STAGING_SEED", None),
        ("CAMPTOWER_ALLOW_STAGING_SEED", "once"),
        ("CAMPTOWER_STAGING_HOST", None),
        ("CAMPTOWER_STAGING_HOST", "other.invalid"),
        ("CAMPTOWER_STAGING_ROLE", None),
        ("CAMPTOWER_STAGING_ROLE", "other_role"),
        ("CAMPTOWER_ENVIRONMENT", "production"),
        ("CAMPTOWER_STAGING_DATABASE", "other_staging"),
    ],
)
def test_requires_extension_scope_and_live_connection_binding(seeded, monkeypatch, variable, wrong):
    if wrong is None:
        monkeypatch.delenv(variable)
    else:
        monkeypatch.setenv(variable, wrong)
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_wrong_confirmation(seeded):
    with pytest.raises(CommandError):
        extend("other_staging")
    assert not LocalSeedOwnership.objects.filter(seed_key="staging-demo-v2").exists()


@pytest.mark.django_db(transaction=True)
def test_additive_extension_once_without_credentials_or_delivery(seeded, mailoutbox, tmp_path):
    before = snapshot()
    extend(seeded)
    after = snapshot()
    for model in UNCHANGED:
        assert after[model] == before[model]
    for model in (*ACTIVITY, Shift, Expense, LocalSeedOwnership):
        assert len(after[model]) > len(before[model])
        assert after[model][: len(before[model])] == before[model]

    assert Charge.objects.count() >= 200
    donations = Charge.objects.filter(kind=Charge.Kind.DONATION)
    assert donations.exists()
    assert not donations.filter(participant__is_child=True).exists()
    for donation in donations.select_related("participant"):
        assert sum(c.total for c in donation.participant.charges.all()) == sum(
            p.amount for p in donation.participant.payments.all()
        )
    for expense in Expense.objects.all():
        assert not expense.receipt and not expense.reimbursable
        assert expense.participant_id is None and expense.approved_by_id is None
        assert expense.status == Expense.Status.PENDING and not expense.allocations.exists()
    marker = LocalSeedOwnership.objects.get(seed_key="staging-demo-v2")
    assert marker.model_label == Camp._meta.label_lower
    assert marker.object_id == str(Camp.objects.get(is_active=True).pk)
    for model in (ConsentGuardianInvite, ConsentPublicationNoticeJob, EmailDelivery, PushMessage, PushSubscription):
        assert not model.objects.exists()
    assert not mailoutbox
    assert not list(tmp_path.rglob("*"))
    extend(seeded)
    assert snapshot() == after


@pytest.mark.django_db(transaction=True)
def test_manual_bookings_and_edited_people_stay_out_of_extension(seeded):
    edited, booked, revised, removed = Participant.objects.filter(
        camp__is_active=True, status=Participant.Status.ACTIVE
    ).order_by("pk")[:4]
    Participant.objects.filter(pk=edited.pk).update(first_name="Manuell")
    ChargeFactory(participant=booked, description="Manuelle Buchung")

    revised.charges.update(description="Manuelle Änderung")
    removed.charges.all().delete()

    def personal_rows():
        return {
            model: list(
                model.objects.filter(participant__in=[edited, booked, revised, removed]).order_by("pk").values()
            )
            for model in ACTIVITY
        }

    before = personal_rows()
    count = Charge.objects.count()
    extend(seeded)
    assert Charge.objects.count() > count
    assert personal_rows() == before
    edited.refresh_from_db()
    assert edited.first_name == "Manuell"


def test_failed_payment_rolls_back_extension_and_allows_retry(seeded):
    def fail_payment(execute, sql, params, many, context):
        if sql.startswith(f'INSERT INTO "{Payment._meta.db_table}"'):
            raise IntegrityError("simulated payment collision")
        return execute(sql, params, many, context)

    before = snapshot()
    with connection.execute_wrapper(fail_payment), pytest.raises((CommandError, IntegrityError)):
        extend(seeded)
    assert snapshot() == before
    extend(seeded)
    assert Charge.objects.count() >= 200


def test_refuses_conflicting_extension_marker(seeded):
    LocalSeedOwnership.objects.create(seed_key="staging-demo-v2", model_label="billing.camp", object_id="9999999")
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_refuses_modified_seed_camp(seeded):
    Camp.objects.filter(is_active=True).update(name="Manuell umbenannt")
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_requires_an_independent_owner(seeded):
    User.objects.filter(is_superuser=True).update(is_active=False)
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_existing_demo_expense_raises_conflict(seeded):
    Expense.objects.create(
        camp=Camp.objects.get(is_active=True),
        category="Material",
        description="Demo · Bastelpapier und Klebeband",
        amount="2.00",
    )
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_demo_balances_and_kiosk_retraction_leave_other_account_intact(seeded, kiosk_client):
    camp = Camp.objects.get(is_active=True)

    def totals():
        results = calculate_camp_settlements(camp)
        return tuple(
            sum(getattr(result, field) for result in results) for field in ("total_due", "total_paid", "balance")
        )

    assert totals() == (Decimal("459.00"), Decimal("226.50"), Decimal("232.50"))
    output = StringIO()
    call_command("extend_staging_demo", "--confirm", seeded, stdout=output)
    assert (
        "Vorher 51 Positionen, 22 Zahlungen, 459.00 EUR gebucht, 226.50 EUR bezahlt, 232.50 EUR offen"
        in output.getvalue()
    )
    assert (
        "Nachher 258 Positionen, 88 Zahlungen, 1127.00 EUR gebucht, 555.00 EUR bezahlt, 572.00 EUR offen"
        in output.getvalue()
    )
    assert all(person.last_name not in output.getvalue() for person in camp.participants.all())
    assert totals() == (Decimal("1127.00"), Decimal("555.00"), Decimal("572.00"))
    partial = [item for item in calculate_camp_settlements(camp) if item.total_paid and item.balance > 0]
    assert len(partial) == 11
    assert sum(item.balance for item in partial) == Decimal("186.50")
    assert (
        Payment.objects.filter(participant=partial[0].participant).order_by().values("paid_on").distinct().count() == 3
    )
    assert (
        Camp.objects.get(ends_on__lt=timezone.localdate())
        .participants.filter(archived_at__isnull=False, status=Participant.Status.SETTLED)
        .count()
        == 4
    )

    actor, control = camp.participants.filter(
        status=Participant.Status.ACTIVE, is_child=False, payments__isnull=True
    ).order_by("pk")[:2]
    meal = actor.meal_signups.get(meal_date=timezone.localdate(), meal=MealSignup.Meal.BREAKFAST)
    before = {model: list(model.objects.filter(participant=control).order_by("pk").values()) for model in ACTIVITY}
    session = kiosk_client.session
    authenticate_kiosk_session(session, actor)
    session.save()
    response = kiosk_client.post(reverse("kiosk-home"), {"action": "meal_retract", "meal_signup_id": meal.pk})
    assert response.status_code == 302
    meal.refresh_from_db()
    assert meal.status == MealSignup.Status.RETRACTED and meal.charge.deleted_at is not None
    assert {
        model: list(model.objects.filter(participant=control).order_by("pk").values()) for model in ACTIVITY
    } == before
    assert totals() == (Decimal("1123.00"), Decimal("555.00"), Decimal("568.00"))
