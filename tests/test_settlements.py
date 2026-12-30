from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from billing.models import Charge, CreditPayout, CustomTariffGroup, Expense, ExpenseAllocation, PriceRule
from billing.services import (
    calculate_participant_settlement,
    calculate_participant_settlements,
    participant_kiosk_summaries,
    set_tariff_mode,
)
from tests.factories import (
    ActorFactory,
    CampFactory,
    ChargeFactory,
    DrinkEntryFactory,
    ExpenseFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    PaymentFactory,
    PriceRuleFactory,
)


@pytest.mark.django_db
def test_settlement_groups_matching_bookings_and_keeps_all_references():
    participant = ParticipantFactory()
    booking_date = date(2026, 7, 28)
    first = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("2.00"),
        unit_price=Decimal("1.50"),
        occurred_on=booking_date,
    )
    second = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("3.00"),
        unit_price=Decimal("1.50"),
        occurred_on=booking_date,
    )
    other_day = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("1.50"),
        occurred_on=date(2026, 7, 29),
    )
    other_price = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Wasser (Kiosk)",
        quantity=Decimal("1.00"),
        unit_price=Decimal("2.00"),
        occurred_on=booking_date,
    )

    result = calculate_participant_settlement(participant)

    assert len(result.lines) == 3
    grouped = next(
        line for line in result.lines if line.occurred_on == booking_date and line.unit_price == Decimal("1.50")
    )
    assert grouped.quantity == Decimal("5.00")
    assert grouped.gross_total == Decimal("7.50")
    assert grouped.booking_references == (first.booking_reference, second.booking_reference)
    assert any(line.booking_references == (other_day.booking_reference,) for line in result.lines)
    assert any(line.booking_references == (other_price.booking_reference,) for line in result.lines)


@pytest.mark.django_db
def test_settlement_grouping_preserves_per_booking_rounding():
    participant = ParticipantFactory(
        is_youth_group=True,
        hilfssatz=Decimal("1.0000"),
        berufssatz=Decimal("1.0000"),
    )
    booking_date = date(2026, 7, 28)
    for _ in range(2):
        ChargeFactory(
            participant=participant,
            kind=Charge.Kind.DRINK,
            description="Kleine geförderte Buchung",
            quantity=Decimal("1.00"),
            unit_price=Decimal("0.03"),
            foerdersatz=Decimal("0.5000"),
            occurred_on=booking_date,
        )

    result = calculate_participant_settlement(participant)

    assert len(result.lines) == 1
    assert result.lines[0].quantity == Decimal("2.00")
    assert result.lines[0].gross_total == Decimal("0.06")
    assert result.lines[0].subsidy_amount == Decimal("0.04")
    assert result.lines[0].total == Decimal("0.02")
    assert result.total_subsidy == Decimal("0.04")
    assert result.total_due == Decimal("0.02")


@pytest.mark.django_db
def test_settlement_uses_local_creation_date_when_booking_date_is_missing():
    participant = ParticipantFactory()
    charge = ChargeFactory(participant=participant, occurred_on=None)
    created_at = datetime(2026, 7, 28, 22, 7, tzinfo=UTC)
    Charge.objects.filter(pk=charge.pk).update(created_at=created_at)
    charge.refresh_from_db()

    with timezone.override("Europe/Berlin"):
        result = calculate_participant_settlement(participant)

    assert charge.created_at.date() == date(2026, 7, 28)
    assert result.lines[0].occurred_on == date(2026, 7, 29)
    assert result.lines[0].booking_references == (charge.booking_reference,)


@pytest.mark.django_db
def test_settlement_calculates_due_paid_advanced_and_balance():
    camp = CampFactory()
    participant = ParticipantFactory(
        camp=camp,
        first_name="Ada",
        last_name="Lovelace",
        booked_nights=2,
        actual_nights=3,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Lagerpauschale",
        unit_price=Decimal("50.00"),
        is_default=True,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.NIGHT,
        name="Übernachtung",
        unit_price=Decimal("10.00"),
        is_default=True,
    )
    ChargeFactory(
        participant=participant,
        kind=Charge.Kind.FOOD,
        description="Verpflegung",
        quantity=Decimal("2"),
        unit_price=Decimal("7.50"),
    )
    DrinkEntryFactory(
        participant=participant,
        quantity=3,
        unit_price=Decimal("1.50"),
    )
    PaymentFactory(participant=participant, amount=Decimal("40.00"), paid_on=date(2025, 7, 1))
    ExpenseFactory(
        participant=participant,
        category="Einkauf",
        description="Brötchen",
        amount=Decimal("12.00"),
        reimbursable=True,
        status=Expense.Status.APPROVED,
    )

    result = calculate_participant_settlement(participant)

    assert result.total_due == Decimal("99.50")
    assert result.total_paid == Decimal("40.00")
    assert result.total_advanced == Decimal("12.00")
    assert result.balance == Decimal("47.50")


@pytest.mark.django_db
def test_participant_kiosk_summaries_batch_partner_billing_queries(django_assert_num_queries):
    camp = CampFactory()
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.NIGHT,
        name="Übernachtung",
        unit_price=Decimal("10.00"),
        is_default=True,
    )
    participants = []
    for index in range(3):
        participant = ParticipantFactory(camp=camp, actual_nights=index + 1)
        charge = ChargeFactory(
            participant=participant,
            description=f"Buchung {index}",
            unit_price=Decimal("5.00"),
        )
        DrinkEntryFactory(
            participant=participant,
            quantity=2,
            unit_price=Decimal("1.50"),
        )
        PaymentFactory(
            participant=participant,
            amount=Decimal("2.00"),
            paid_on=date(2025, 7, 1),
        )
        expense = ExpenseFactory(
            participant=participant,
            description=f"Auslage {index}",
            amount=Decimal("4.00"),
            reimbursable=True,
            status=Expense.Status.APPROVED,
        )
        ExpenseAllocation.objects.create(
            expense=expense,
            participant=participant,
            amount=Decimal("1.00"),
        )
        participants.append((participant, charge))

    with django_assert_num_queries(9):
        summaries = participant_kiosk_summaries([participant for participant, _charge in participants])

    assert set(summaries) == {participant.pk for participant, _charge in participants}
    for index, (participant, charge) in enumerate(participants):
        summary = summaries[participant.pk]
        assert summary["total_due"] == Decimal(19 + (index * 10))
        assert summary["total_paid"] == Decimal("2.00")
        assert summary["total_advanced"] == Decimal("4.00")
        assert summary["balance"] == Decimal(13 + (index * 10))
        assert any(line["booking_references"] == (charge.booking_reference,) for line in summary["lines"])


@pytest.mark.django_db
def test_settlement_allows_overpayment():
    participant = ParticipantFactory(first_name="Grace", last_name="Hopper")
    ChargeFactory(
        participant=participant,
        kind=Charge.Kind.OTHER,
        description="Sonstiges",
        quantity=Decimal("1"),
        unit_price=Decimal("5.00"),
    )
    PaymentFactory(participant=participant, amount=Decimal("10.00"), paid_on=date(2025, 7, 1))

    result = calculate_participant_settlement(participant)

    assert result.balance == Decimal("-5.00")
    assert result.is_overpaid is True


@pytest.mark.django_db
def test_single_and_batch_settlement_totals_match_across_finance_inputs():
    camp = CampFactory(tariff_mode="group", starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 5))
    admin = ActorFactory()
    tariff_group = CustomTariffGroup.objects.create(
        camp=camp,
        name="Ermäßigt",
        subsidy_rate=Decimal("0.2500"),
    )
    participant = ParticipantFactory(
        camp=camp,
        is_youth_group=True,
        tariff_group=tariff_group,
        hilfssatz=Decimal("0.5000"),
        booked_nights=2,
        actual_nights=3,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Lagerpauschale",
        unit_price=Decimal("20.00"),
        is_default=True,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.NIGHT,
        name="Übernachtung",
        unit_price=Decimal("4.00"),
        is_default=True,
    )
    companion = ParticipantFamilyMemberFactory(
        guardian=participant,
        first_name="Begleitung",
        role="companion",
        is_youth_group=True,
    )
    ChargeFactory(
        participant=participant,
        description="Erstattete Buchung",
        unit_price=Decimal("6.00"),
        foerdersatz=Decimal("0.2500"),
        family_member=companion,
    )
    deleted_charge = ChargeFactory(
        participant=participant,
        description="Stornierte Buchung",
        unit_price=Decimal("99.00"),
    )
    deleted_charge.deleted_at = timezone.now()
    deleted_charge.save(update_fields=["deleted_at"])
    DrinkEntryFactory(participant=participant, quantity=2, unit_price=Decimal("1.50"))
    PaymentFactory(participant=participant, amount=Decimal("30.00"))
    deleted_payment = PaymentFactory(participant=participant, amount=Decimal("99.00"))
    deleted_payment.deleted_at = timezone.now()
    deleted_payment.save(update_fields=["deleted_at"])
    expense = ExpenseFactory(
        participant=participant,
        amount=Decimal("8.00"),
        reimbursable=True,
        status=Expense.Status.APPROVED,
    )
    ExpenseAllocation.objects.create(expense=expense, participant=participant, amount=Decimal("3.00"))
    CreditPayout.objects.create(
        participant=participant,
        amount=Decimal("2.00"),
        method=CreditPayout.Method.CASH,
        created_by=admin,
        idempotency_key=uuid4(),
    )

    single_before_restore = calculate_participant_settlement(participant)
    batch_before_restore = calculate_participant_settlements([participant])[participant.pk]
    assert single_before_restore == batch_before_restore
    assert single_before_restore.total_gross == Decimal("64.00")
    assert single_before_restore.total_subsidy == Decimal("1.50")
    assert single_before_restore.total_due == Decimal("62.50")
    assert single_before_restore.total_paid == Decimal("30.00")
    assert single_before_restore.total_advanced == Decimal("8.00")
    assert single_before_restore.total_payouts == Decimal("2.00")
    assert single_before_restore.balance == Decimal("26.50")
    assert all("Stornierte Buchung" not in line.label for line in single_before_restore.lines)
    assert any(line.target_name == companion.full_name for line in single_before_restore.lines)

    deleted_charge.deleted_at = None
    deleted_charge.save(update_fields=["deleted_at"])
    deleted_payment.deleted_at = None
    deleted_payment.save(update_fields=["deleted_at"])
    restored_single = calculate_participant_settlement(participant)
    restored_batch = calculate_participant_settlements([participant])[participant.pk]

    assert restored_single == restored_batch
    assert restored_single.total_gross == Decimal("163.00")
    assert restored_single.total_subsidy == Decimal("1.50")
    assert restored_single.total_due == Decimal("161.50")
    assert restored_single.total_paid == Decimal("129.00")
    assert restored_single.total_advanced == Decimal("8.00")
    assert restored_single.total_payouts == Decimal("2.00")
    assert restored_single.balance == Decimal("26.50")
    assert any("Stornierte Buchung" in line.label for line in restored_single.lines)
    assert restored_single != single_before_restore


def test_empty_batch_returns_without_database_access():
    assert calculate_participant_settlements([]) == {}


@pytest.mark.django_db
def test_tariff_mode_change_keeps_single_batch_parity():
    camp = CampFactory(tariff_mode="group")
    tariff_group = CustomTariffGroup.objects.create(
        camp=camp,
        name="Ermäßigt",
        subsidy_rate=Decimal("0.2500"),
    )
    participant = ParticipantFactory(
        camp=camp,
        is_youth_group=True,
        tariff_group=tariff_group,
        hilfssatz=Decimal("0.5000"),
        berufssatz=Decimal("0.2000"),
    )
    ChargeFactory(participant=participant, unit_price=Decimal("10.00"), foerdersatz=Decimal("0.4000"))

    grouped_single = calculate_participant_settlement(participant)
    grouped_batch = calculate_participant_settlements([participant])[participant.pk]
    assert grouped_single == grouped_batch
    assert grouped_single.total_subsidy == Decimal("1.00")
    assert grouped_single.total_due == Decimal("9.00")

    admin = ActorFactory(is_superuser=True)
    set_tariff_mode(camp=camp, mode="personal", changed_by=admin)
    personal_single = calculate_participant_settlement(participant)
    personal_batch = calculate_participant_settlements([participant])[participant.pk]
    assert personal_single == personal_batch
    assert personal_single.total_subsidy == Decimal("0.40")
    assert personal_single.total_due == Decimal("9.60")


@pytest.mark.django_db
def test_settlement_applies_price_element_subsidy_rates_for_youth_group_members():
    camp = CampFactory()
    participant = ParticipantFactory(
        camp=camp,
        first_name="Mia",
        last_name="Muster",
        is_youth_group=True,
        hilfssatz=Decimal("0.5000"),
        berufssatz=Decimal("0.3300"),
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Lagerpauschale",
        unit_price=Decimal("100.00"),
        is_default=True,
        foerdersatz=Decimal("0.4000"),
    )
    ChargeFactory(
        participant=participant,
        kind=Charge.Kind.DRINK,
        description="Getränk",
        unit_price=Decimal("10.00"),
        foerdersatz=Decimal("1.0000"),
    )

    result = calculate_participant_settlement(participant)

    assert result.total_gross == Decimal("110.00")
    assert result.total_subsidy == Decimal("8.25")
    assert result.total_due == Decimal("101.75")


@pytest.mark.django_db
def test_settlement_selects_matching_camp_flat_rate_for_companion_and_duration():
    camp = CampFactory()
    participant = ParticipantFactory(
        camp=camp,
        first_name="Bea",
        last_name="Begleitung",
        is_companion=True,
        actual_nights=10,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Teilnehmer 2 Wochen",
        unit_price=Decimal("300.00"),
        camp_flat_role=PriceRule.CampFlatRole.PARTICIPANT,
        camp_flat_duration=PriceRule.CampFlatDuration.TWO_WEEKS,
        is_default=True,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Begleitperson 2 Wochen",
        unit_price=Decimal("180.00"),
        camp_flat_role=PriceRule.CampFlatRole.COMPANION,
        camp_flat_duration=PriceRule.CampFlatDuration.TWO_WEEKS,
        is_default=True,
    )

    result = calculate_participant_settlement(participant)

    assert [line.label for line in result.lines] == ["Begleitperson 2 Wochen"]
    assert result.total_due == Decimal("180.00")


@pytest.mark.django_db
def test_participant_owned_child_and_companion_keep_their_existing_rule_filters():
    camp = CampFactory()
    child = ParticipantFactory(camp=camp, is_child=True)
    companion = ParticipantFactory(camp=camp, is_companion=True)
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Teilnehmer nur Erwachsene",
        unit_price=Decimal("100.00"),
        camp_flat_role=PriceRule.CampFlatRole.PARTICIPANT,
        camp_flat_duration=PriceRule.CampFlatDuration.ONE_WEEK,
        applies_to_children=False,
        applies_to_adults=True,
        is_default=True,
    )
    PriceRuleFactory(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Begleitperson",
        unit_price=Decimal("150.00"),
        camp_flat_role=PriceRule.CampFlatRole.COMPANION,
        camp_flat_duration=PriceRule.CampFlatDuration.ONE_WEEK,
        applies_to_companions=True,
        is_default=True,
    )

    child_result = calculate_participant_settlement(child)
    companion_result = calculate_participant_settlement(companion)

    assert child_result.total_due == Decimal("0.00")
    assert [line.label for line in companion_result.lines] == ["Begleitperson"]


@pytest.mark.django_db
def test_participant_camp_flat_duration():
    from billing.models import PriceRule
    from billing.services import participant_camp_flat_duration

    # Test with 5 nights (should be ONE_WEEK)
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, actual_nights=5)
    result = participant_camp_flat_duration(participant)
    assert result == PriceRule.CampFlatDuration.ONE_WEEK

    # Test with 10 nights (should be TWO_WEEKS)
    participant = ParticipantFactory(camp=camp, actual_nights=10)
    result = participant_camp_flat_duration(participant)
    assert result == PriceRule.CampFlatDuration.TWO_WEEKS

    # Test with booked_nights
    participant = ParticipantFactory(camp=camp, booked_nights=3)
    result = participant_camp_flat_duration(participant)
    assert result == PriceRule.CampFlatDuration.ONE_WEEK


@pytest.mark.django_db
def test_approve_shared_expense_pro_rata():
    from billing.models import Expense, ExpenseAllocation
    from billing.services import approve_shared_expense

    camp = CampFactory()
    p1 = ParticipantFactory(camp=camp)
    p2 = ParticipantFactory(camp=camp)
    p3 = ParticipantFactory(camp=camp)

    expense = ExpenseFactory(
        camp=camp,
        participant=p1,
        amount=Decimal("12.00"),
        allocation_method=Expense.AllocationMethod.ALL_ACTIVE,
        status=Expense.Status.PENDING,
    )

    approve_shared_expense(expense, approved_by=None, participant_ids=[p1.pk, p2.pk, p3.pk])

    assert expense.status == Expense.Status.APPROVED
    allocations = list(ExpenseAllocation.objects.filter(expense=expense).order_by("amount"))
    assert len(allocations) == 3

    amounts = sorted([a.amount for a in allocations])
    assert amounts == [Decimal("4.00"), Decimal("4.00"), Decimal("4.00")]


@pytest.mark.django_db
def test_approve_shared_expense_locks_current_expense_row():
    from billing.services import approve_shared_expense

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    expense = ExpenseFactory(
        camp=camp,
        participant=participant,
        amount=Decimal("12.00"),
        allocation_method=Expense.AllocationMethod.NONE,
        status=Expense.Status.PENDING,
    )

    with patch("billing.services.Expense.objects.select_for_update", wraps=Expense.objects.select_for_update) as locked:
        approve_shared_expense(expense, approved_by=None)

    locked.assert_called_once_with()
    expense.refresh_from_db()
    assert expense.status == Expense.Status.APPROVED


@pytest.mark.django_db
@pytest.mark.parametrize("reason", ["", "   ", "\t\n\u00a0"])
def test_reject_shared_expense_requires_a_reason_before_status_or_notification(reason):
    from billing.services import reject_shared_expense

    expense = ExpenseFactory(status=Expense.Status.PENDING)
    actor = ActorFactory()
    before = Expense.objects.values().get(pk=expense.pk)
    with (
        patch("billing.services.transaction.on_commit") as queue_notification,
        pytest.raises(ValidationError, match="Begründung"),
    ):
        reject_shared_expense(expense, rejected_by=actor, rejection_reason=reason)
    assert Expense.objects.values().get(pk=expense.pk) == before
    assert expense.status == Expense.Status.PENDING
    queue_notification.assert_not_called()


@pytest.mark.django_db
def test_reject_shared_expense_locks_pending_expense_and_updates_caller():
    from billing.services import reject_shared_expense

    expense = ExpenseFactory(status=Expense.Status.PENDING)
    rejected_by = ActorFactory()

    with (
        patch("billing.services.Expense.objects.select_for_update", wraps=Expense.objects.select_for_update) as locked,
        patch("billing.services.transaction.on_commit") as queue_notification,
    ):
        reject_shared_expense(expense, rejected_by=rejected_by, rejection_reason="  Beleg unleserlich\n")

    locked.assert_called_once_with()
    queue_notification.assert_called_once()
    assert expense.status == Expense.Status.REJECTED
    assert expense.approved_by == rejected_by
    assert expense.approved_at is not None
    assert expense.rejection_reason == "Beleg unleserlich"
    expense.refresh_from_db()
    assert expense.status == Expense.Status.REJECTED
    assert expense.approved_by == rejected_by
    assert expense.rejection_reason == "Beleg unleserlich"


@pytest.mark.django_db
def test_reject_shared_expense_rechecks_stale_status_after_approval():
    from billing.services import approve_shared_expense, reject_shared_expense

    participant = ParticipantFactory()
    stale_expense = ExpenseFactory(
        camp=participant.camp,
        participant=participant,
        amount=Decimal("12.00"),
        allocation_method=Expense.AllocationMethod.ALL_ACTIVE,
        status=Expense.Status.PENDING,
    )
    approval_expense = Expense.objects.get(pk=stale_expense.pk)
    approve_shared_expense(approval_expense, approved_by=None)

    assert stale_expense.status == Expense.Status.PENDING
    assert ExpenseAllocation.objects.filter(expense=stale_expense, participant=participant).count() == 1

    with (
        patch("billing.services.Expense.objects.select_for_update", wraps=Expense.objects.select_for_update) as locked,
        patch("billing.services.transaction.on_commit") as queue_notification,
        pytest.raises(ValidationError, match="Nur ausstehende Ausgaben können abgelehnt werden"),
    ):
        reject_shared_expense(stale_expense, rejected_by=ActorFactory(), rejection_reason="Zu spät")

    locked.assert_called_once_with()
    queue_notification.assert_not_called()
    stale_expense.refresh_from_db()
    assert stale_expense.status == Expense.Status.APPROVED
    assert ExpenseAllocation.objects.filter(expense=stale_expense, participant=participant).count() == 1


@pytest.mark.django_db
def test_approve_shared_expense_rechecks_stale_status_after_rejection():
    from billing.services import approve_shared_expense, reject_shared_expense

    participant = ParticipantFactory()
    stale_expense = ExpenseFactory(
        camp=participant.camp,
        participant=participant,
        amount=Decimal("12.00"),
        allocation_method=Expense.AllocationMethod.ALL_ACTIVE,
        status=Expense.Status.PENDING,
    )
    rejection_expense = Expense.objects.get(pk=stale_expense.pk)
    reject_shared_expense(rejection_expense, rejected_by=ActorFactory(), rejection_reason="Nicht umlagefähig")

    assert stale_expense.status == Expense.Status.PENDING

    with (
        patch("billing.services.Expense.objects.select_for_update", wraps=Expense.objects.select_for_update) as locked,
        patch("billing.services.transaction.on_commit") as queue_notification,
        pytest.raises(ValidationError, match="Nur ausstehende Ausgaben können genehmigt werden"),
    ):
        approve_shared_expense(stale_expense, approved_by=ActorFactory())

    locked.assert_called_once_with()
    queue_notification.assert_not_called()
    stale_expense.refresh_from_db()
    assert stale_expense.status == Expense.Status.REJECTED
    assert not ExpenseAllocation.objects.filter(expense=stale_expense).exists()


@pytest.mark.django_db
def test_settlement_includes_shared_expense_allocation():
    from billing.models import Expense, ExpenseAllocation

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)

    expense = ExpenseFactory(
        camp=camp,
        participant=participant,
        description="Grillkohle",
        amount=Decimal("15.00"),
        status=Expense.Status.APPROVED,
        reimbursable=True,
    )
    ExpenseAllocation.objects.create(expense=expense, participant=participant, amount=Decimal("5.00"))

    result = calculate_participant_settlement(participant)

    # Participant gets advanced 15.00, and is allocated 5.00 due
    assert result.total_advanced == Decimal("15.00")
    assert result.total_due == Decimal("5.00")
    assert any("Umlage" in line.label and "Grillkohle" in line.label for line in result.lines)
