"""Regression cases for the additive PostgreSQL staging extension."""

from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command, get_commands
from django.db import IntegrityError, connection
from django.urls import reverse
from django.utils import timezone

from billing.models import (
    AttendanceDay,
    BookingAuditLog,
    Camp,
    CampConsentDefinitionVersion,
    CampKioskAccess,
    Charge,
    ConsentGuardianInvite,
    ConsentPublicationNoticeJob,
    CustomCostCenter,
    EmailDelivery,
    Expense,
    KioskActionAuditLog,
    LocalSeedOwnership,
    MealSignup,
    Participant,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    Payment,
    PaymentAuditLog,
    PriceRule,
    PushMessage,
    PushSubscription,
    Settlement,
    SettlementRun,
    Shift,
    ShiftAssignment,
    ShiftAuditLog,
)
from billing.services import calculate_camp_settlements
from tests.factories import ChargeFactory, ParticipantFactory
from tests.kiosk_helpers import authenticate_kiosk_session
from tests.test_seed_staging_demo import postgresql, seed

pytest_plugins = ["tests.test_seed_staging_demo"]
pytestmark = [pytest.mark.django_db, postgresql]
ACTIVITY = (AttendanceDay, Charge, MealSignup, Payment, ShiftAssignment)
UNCHANGED = (
    Camp,
    User,
    CampKioskAccess,
    ParticipantPin,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    BookingAuditLog,
    PaymentAuditLog,
    ShiftAuditLog,
    KioskActionAuditLog,
)
ADDITIVE = (
    Settlement,
    SettlementRun,
    CampConsentDefinitionVersion,
    PriceRule,
    Participant,
    *ACTIVITY,
    Shift,
    Expense,
    LocalSeedOwnership,
)
TRACKED = (*UNCHANGED, *ADDITIVE)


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
    for model in ADDITIVE:
        assert len(after[model]) > len(before[model])
        assert after[model][: len(before[model])] == before[model]

    assert Charge.objects.filter(participant__camp__is_active=True).count() >= 58 * 11
    assert Charge.objects.count() >= 1500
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
    assert Camp.objects.count() == 3
    assert Participant.objects.count() == 48 + 24 + 58 + 12
    owned = Camp.objects.all()
    for camp in owned:
        assert set(camp.consent_definitions.values_list("kind", flat=True)) == {"rule", "declaration"}
        for draft in camp.consent_definitions.all():
            draft.full_clean()
        assert (
            PriceRule.objects.filter(camp=camp, is_default=False, kind=PriceRule.Kind.MEAL)
            .exclude(pk__in=[r["id"] for r in before[PriceRule]])
            .exists()
        )
        assert (
            camp.consent_definitions.filter(status="draft", pdf_data__isnull=True)
            .exclude(text="")
            .exclude(pk__in=[r["id"] for r in before[CampConsentDefinitionVersion]])
            .exists()
        )
    assert not CampConsentDefinitionVersion.objects.exclude(status="draft", pdf_data__isnull=True).exists()
    markers = LocalSeedOwnership.objects.filter(seed_key="staging-demo-v2", model_label="billing.camp")
    assert LocalSeedOwnership.objects.get(seed_key="staging-demo-v2", model_label="staging.complete").object_id == "3"
    assert set(markers.values_list("model_label", "object_id")) == {
        (Camp._meta.label_lower, str(camp.pk)) for camp in owned
    }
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
    count = Charge.objects.filter(participant__camp__is_active=True).count()
    extend(seeded)
    assert Charge.objects.filter(participant__camp__is_active=True).count() > count
    assert Charge.objects.count() >= 1500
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
    assert Charge.objects.filter(participant__camp__is_active=True).count() >= 58 * 11
    assert Charge.objects.count() >= 1500


def test_refuses_conflicting_extension_marker(seeded):
    LocalSeedOwnership.objects.create(seed_key="staging-demo-v2", model_label="billing.camp", object_id="9999999")
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


@pytest.mark.parametrize("conflict", ["renamed", "expense"])
def test_skips_only_modified_seed_camp(seeded, conflict):
    if conflict == "renamed":
        Camp.objects.filter(is_active=True).update(name="Manuell umbenannt")
    else:
        Expense.objects.create(
            camp=Camp.objects.get(is_active=True),
            category="Material",
            description="Demo · Bastelpapier und Klebeband",
            amount="2.00",
        )
    active = Camp.objects.get(is_active=True)

    def active_rows():
        direct = (Participant, Expense, Shift, CampConsentDefinitionVersion, PriceRule)
        return {model: list(model.objects.filter(camp=active).order_by("pk").values()) for model in direct} | {
            model: list(model.objects.filter(participant__camp=active).order_by("pk").values()) for model in ACTIVITY
        }

    before = active_rows()
    extend(seeded)
    assert active_rows() == before
    assert Camp.objects.get(is_active=True).name == active.name
    assert Settlement.objects.count() == 58
    assert Camp.objects.get(name="Staging Demo Herbstlager").participants.count() == 16
    markers = LocalSeedOwnership.objects.filter(seed_key="staging-demo-v2", model_label="billing.camp")
    assert set(markers.values_list("object_id", flat=True)) == {
        str(camp.pk) for camp in Camp.objects.filter(is_active=False)
    }
    after = snapshot()
    extend(seeded)
    assert snapshot() == after


def test_foreign_participant_blocks_only_historical_settlement(seeded):
    winter = Camp.objects.get(name="Staging Demo Winterlager")
    guest = ParticipantFactory(camp=winter)
    extend(seeded)
    assert winter.participants.count() == 5
    assert not guest.charges.exists()
    assert not SettlementRun.objects.exists()
    assert not LocalSeedOwnership.objects.filter(
        seed_key="staging-demo-v2", model_label="billing.camp", object_id=str(winter.pk)
    ).exists()
    assert Camp.objects.get(is_active=True).participants.count() == 64
    assert Camp.objects.get(name="Staging Demo Herbstlager").participants.count() == 16


def test_requires_an_independent_owner(seeded):
    User.objects.filter(is_superuser=True).update(is_active=False)
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_refuses_when_all_seed_camps_modified(seeded):
    Camp.objects.update(notes="Manuelle Notiz")
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_refuses_legacy_active_only_marker(seeded):
    LocalSeedOwnership.objects.create(
        seed_key="staging-demo-v2", model_label="billing.camp", object_id=str(Camp.objects.get(is_active=True).pk)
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

    def summary():
        due, paid, balance = totals()
        count = Charge.objects.filter(participant__camp=camp).count()
        payments = Payment.objects.filter(participant__camp=camp).count()
        return (
            f"{count} Positionen, {payments} Zahlungen, {due:.2f} EUR gebucht, "
            f"{paid:.2f} EUR bezahlt, {balance:.2f} EUR offen"
        )

    before_summary = summary()
    output = StringIO()
    call_command("extend_staging_demo", "--confirm", seeded, stdout=output)
    assert "Herbstlager" in output.getvalue() and "Winterlager" in output.getvalue()
    assert "Sommerlager" in output.getvalue()
    assert f"Vorher {before_summary}" in output.getvalue()
    assert f"Nachher {summary()}" in output.getvalue()
    assert all(person.last_name not in output.getvalue() for person in camp.participants.all())
    due, paid, balance = totals()
    assert due > paid > 0 and due - paid == balance
    partial = [item for item in calculate_camp_settlements(camp) if item.total_paid and item.balance > 0]
    assert partial
    assert (
        Payment.objects.filter(participant=partial[0].participant).order_by().values("paid_on").distinct().count() == 3
    )
    assert (
        Camp.objects.get(name="Staging Demo Winterlager", ends_on__lt=timezone.localdate())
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
    assert meal.charge.total > 0
    assert totals() == (due - meal.charge.total, paid, balance - meal.charge.total)


def test_refuses_future_booking_anchor(seeded, monkeypatch):
    yesterday = timezone.localdate() - timedelta(days=1)
    monkeypatch.setattr(timezone, "localdate", lambda: yesterday)
    before = snapshot()
    with pytest.raises(CommandError):
        extend(seeded)
    assert snapshot() == before


def test_three_scenarios_and_complete_winter_settlement(seeded):
    extend(seeded)
    today = timezone.localdate()
    assert not Charge.objects.filter(occurred_on__gt=today).exists()
    assert not Payment.objects.filter(paid_on__gt=today).exists()
    active = Camp.objects.get(is_active=True)
    assert active.participants.filter(status=Participant.Status.ACTIVE).count() == 58
    assert active.shifts.count() == 3
    assert active.expenses.count() == 2
    assert MealSignup.objects.filter(participant__camp=active, charge__kind=Charge.Kind.FOOD).count() == 58 * 5
    pre = Camp.objects.get(starts_on__gt=today)
    assert pre.participants.filter(status=Participant.Status.REGISTERED).count() == 10
    assert pre.participants.filter(status=Participant.Status.PENDING_APPROVAL).count() == 6
    assert not Charge.objects.filter(participant__camp=pre).exists()
    assert not Payment.objects.filter(participant__camp=pre).exists()
    camp = Camp.objects.get(ends_on__lt=today)
    people = camp.participants.filter(archived_at__isnull=True, status=Participant.Status.SETTLED)
    assert people.count() == 58
    assert camp.expenses.count() == 2
    assert camp.shifts.count() == 7
    assert ShiftAssignment.objects.filter(shift__camp=camp, participant__camp=camp).count() == 7
    assert AttendanceDay.objects.filter(participant__camp=camp, is_present=True).count() == 58 * 7
    assert Charge.objects.filter(participant__camp=camp, kind=Charge.Kind.DRINK).count() == 58 * 7
    meals = MealSignup.objects.filter(participant__camp=camp, charge__kind=Charge.Kind.FOOD)
    assert meals.filter(meal=MealSignup.Meal.BREAKFAST).count() == 58 * 7
    assert meals.filter(meal=MealSignup.Meal.DINNER).count() == 58 * 7
    run = SettlementRun.objects.get()
    assert run.camp == camp and run.calculated_by is None
    assert run.participant_count == run.settlements.count() == 58
    assert run.balance == 0 and run.total_due == run.total_paid > 0
    assert run.cost_center_data
    snapshots = {row.participant_id: row for row in run.settlements.all()}
    for person in people.prefetch_related("charges", "payments"):
        charges = list(person.charges.all())
        assert len(charges) == 24
        assert all(camp.starts_on <= charge.occurred_on <= camp.ends_on for charge in charges)
        billed = sum(charge.total for charge in charges)
        payments = list(person.payments.all())
        assert len(payments) == 2
        assert {payment.paid_on for payment in payments} == {camp.starts_on, camp.ends_on}
        assert all(payment.amount > 0 for payment in payments)
        row = snapshots[person.pk]
        assert row.balance == 0 and row.calculated_by is None
        assert row.data["lines"] and row.participant_name == person.full_name
        assert row.total_due == row.total_paid == billed == sum(payment.amount for payment in payments)


def test_manual_winter_cost_center_is_never_copied_into_a_snapshot(seeded):
    winter = Camp.objects.get(name="Staging Demo Winterlager")
    CustomCostCenter.objects.create(camp=winter, name="Manuelle Kostenstelle")
    extend(seeded)
    assert winter.participants.count() == 4
    assert not winter.settlement_runs.exists()
    assert Camp.objects.get(is_active=True).participants.count() == 64


@pytest.mark.django_db(transaction=True)
def test_edited_family_and_kiosk_accounts_are_excluded(seeded):
    camp = Camp.objects.get(is_active=True)
    first, second = camp.participants.filter(status=Participant.Status.ACTIVE).order_by("pk")[:2]
    ParticipantPin.objects.filter(participant=first).update(failed_attempts=1)
    ParticipantFamilyMember.objects.create(guardian=second, first_name="Neu", last_name="Beispiel", role="child")
    original = ParticipantFamilyMember.objects.exclude(guardian=second).get()
    original_guardian = original.guardian
    original.delete()
    ids = [first.pk, second.pk, original_guardian.pk]

    def rows():
        return {model: list(model.objects.filter(participant_id__in=ids).order_by("pk").values()) for model in ACTIVITY}

    before = rows()
    extend(seeded)
    assert rows() == before
    assert camp.participants.count() == 64
