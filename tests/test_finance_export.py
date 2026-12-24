from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.utils import timezone
from openpyxl import load_workbook

from billing.finance_export import build_finance_export_data, finance_workbook_bytes
from billing.models import BookingAuditLog, Charge, Expense, KioskActionAuditLog, PaymentAuditLog, PriceRule
from tests.factories import (
    CampFactory,
    ChargeFactory,
    ExpenseFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    PaymentFactory,
    PriceRuleFactory,
)


@pytest.mark.django_db
def test_finance_export_is_camp_and_period_scoped_with_distinct_booking_and_payment_rows():
    camp = CampFactory(name="Finance export scoped", year=2026, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 10))
    participant = ParticipantFactory(camp=camp, first_name="Synthetic", last_name="Person")
    charge = ChargeFactory(
        participant=participant,
        kind=Charge.Kind.OTHER,
        description="Workshop materials",
        unit_price=Decimal("12.35"),
        occurred_on=date(2026, 7, 2),
    )
    payment = PaymentFactory(participant=participant, amount=Decimal("7.15"), paid_on=date(2026, 7, 3))
    expense = ExpenseFactory(
        camp=camp,
        description="Tape",
        amount=Decimal("2.10"),
        paid_on=date(2026, 7, 4),
        status=Expense.Status.APPROVED,
        cost_center=Expense.CostCenter.MATERIALS,
    )
    ChargeFactory(
        participant=ParticipantFactory(camp=CampFactory(name="Other finance camp", year=2027)),
        kind=Charge.Kind.OTHER,
        unit_price=Decimal("999.00"),
        occurred_on=date(2026, 7, 2),
    )
    ChargeFactory(
        participant=participant,
        kind=Charge.Kind.OTHER,
        unit_price=Decimal("88.00"),
        occurred_on=date(2026, 7, 11),
    )

    data = build_finance_export_data(camp=camp, period_start=date(2026, 7, 1), period_end=date(2026, 7, 10))

    assert data.schema_version
    assert data.currency == "EUR"
    assert [(row.kind, row.amount, row.reference) for row in data.rows] == [
        ("income", Decimal("12.35"), charge.booking_reference),
        ("payment", Decimal("7.15"), payment.payment_reference),
        ("expense", Decimal("-2.10"), f"A#{expense.pk:05d}"),
    ]
    assert data.rows[2].cost_center == Expense.CostCenter.MATERIALS
    assert data.totals == {
        "income": Decimal("12.35"),
        "payment": Decimal("7.15"),
        "expense": Decimal("-2.10"),
        "net_cash": Decimal("7.15"),
    }
    assert data.totals["net_cash"] == Decimal("7.15")


@pytest.mark.django_db
def test_finance_export_disambiguates_generated_rows_and_fails_closed_without_default_date():
    camp = CampFactory(name="Finance export defaults", year=2026, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 10))
    first = ParticipantFactory(camp=camp)
    second = ParticipantFactory(camp=camp)
    PriceRuleFactory(camp=camp, kind=PriceRule.Kind.CAMP_FLAT, name="Lagerpauschale", is_default=True)

    data = build_finance_export_data(camp=camp, period_start=date(2026, 7, 1), period_end=date(2026, 7, 10))

    assert len(data.rows) == 2
    assert len({row.id for row in data.rows}) == 2
    assert {row.related_id for row in data.rows} == {f"participant:{first.pk}", f"participant:{second.pk}"}

    camp.ends_on = None
    camp.save(update_fields=["ends_on", "updated_at"])
    with pytest.raises(ValueError, match="Lager hat kein Enddatum"):
        build_finance_export_data(camp=camp, period_start=date(2026, 7, 1), period_end=date(2026, 7, 10))


@pytest.mark.django_db
def test_deleted_payment_is_kept_as_payment_plus_event_dated_correction():
    today = timezone.localdate()
    camp = CampFactory(name="Finance export correction", year=2026, starts_on=today, ends_on=today)
    participant = ParticipantFactory(camp=camp)
    payment = PaymentFactory(participant=participant, amount=Decimal("8.40"), paid_on=today)
    payment.deleted_at = timezone.now()
    payment.save(update_fields=["deleted_at"])
    PaymentAuditLog.objects.create(
        participant=participant,
        payment=payment,
        action=PaymentAuditLog.Action.DELETED,
        before={"amount": "8.40", "paid_on": today.isoformat()},
    )

    data = build_finance_export_data(camp=camp, period_start=today, period_end=today)

    assert [(row.kind, row.amount) for row in data.rows] == [
        ("correction", Decimal("-8.40")),
        ("payment", Decimal("8.40")),
    ]
    assert data.totals["net_cash"] == Decimal("0.00")


@pytest.mark.django_db
def test_incomplete_payment_audit_fails_closed():
    today = timezone.localdate()
    camp = CampFactory(name="Finance export incomplete audit", year=2026, starts_on=today, ends_on=today)
    participant = ParticipantFactory(camp=camp)
    payment = PaymentFactory(participant=participant, amount=Decimal("8.40"), paid_on=today)
    payment.deleted_at = timezone.now()
    payment.save(update_fields=["deleted_at"])
    PaymentAuditLog.objects.create(
        participant=participant,
        payment=payment,
        action=PaymentAuditLog.Action.DELETED,
        before={"amount": "8.40"},
    )

    with pytest.raises(ValueError, match="Zahlungs-Audit"):
        build_finance_export_data(camp=camp, period_start=today, period_end=today)


@pytest.mark.django_db
def test_finance_workbook_has_a_traceable_detail_sheet_and_safe_text_cells():
    camp = CampFactory(name="Finance export workbook", year=2026, starts_on=date(2026, 7, 1), ends_on=date(2026, 7, 10))
    participant = ParticipantFactory(
        camp=camp, first_name="Private", last_name="Participant", email="private@test.invalid"
    )
    ChargeFactory(
        participant=participant,
        kind=Charge.Kind.OTHER,
        description='=HYPERLINK("https://example.invalid")',
        unit_price=Decimal("12.35"),
        occurred_on=date(2026, 7, 2),
    )
    data = build_finance_export_data(camp=camp, period_start=date(2026, 7, 1), period_end=date(2026, 7, 10))

    workbook = load_workbook(BytesIO(finance_workbook_bytes(data)), data_only=False)

    assert "Buchungen" in workbook.sheetnames
    sheet = workbook["Buchungen"]
    assert sheet.max_row == 2
    assert sheet["D2"].value.startswith("'")
    assert "Private" not in repr([cell.value for row in sheet.iter_rows() for cell in row])


@pytest.mark.django_db
def test_charge_history_offsets_the_original_without_counting_a_payment():
    from billing.models import BookingAuditLog
    from billing.services import charge_audit_snapshot

    today = timezone.localdate()
    participant = ParticipantFactory()
    charge = ChargeFactory(participant=participant, occurred_on=date(2020, 1, 1))
    first = charge_audit_snapshot(charge)
    charge.unit_price = Decimal("12.34")
    charge.deleted_at = timezone.now()
    charge.save()
    latest = charge_audit_snapshot(charge)
    for action, before, after in [("updated", first, latest), ("deleted", latest, {})]:
        BookingAuditLog.objects.create(
            charge=charge, participant=participant, action=action, before=before, after=after
        )
    data = build_finance_export_data(camp=participant.camp, period_start=date(2020, 1, 1), period_end=today)
    assert sorted(row.amount for row in data.rows) == list(map(Decimal, ["-12.34", "-10.00", "10.00", "12.34"]))
    assert data.totals["income"] == data.totals["net_cash"] == 0
    assert len(set(row.id for row in data.rows)) == 4
    current = build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)
    assert current.totals["income"] == -10


@pytest.mark.django_db
def test_drinks_use_actual_date_and_payouts_are_negative_and_repeatable():
    from uuid import uuid4

    from billing.models import CreditPayout
    from tests.factories import DrinkEntryFactory, UserFactory

    participant = ParticipantFactory()
    entry = DrinkEntryFactory(participant=participant)
    day = timezone.localdate(entry.booked_at)
    data = build_finance_export_data(camp=participant.camp, period_start=day, period_end=day)
    assert data.totals["income"] == Decimal("1.50")
    CreditPayout.objects.create(
        participant=participant,
        created_by=UserFactory(),
        idempotency_key=uuid4(),
        method="cash",
        amount=Decimal("3.01"),
    )
    today = timezone.localdate()

    def extract():
        return build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)

    assert extract() == extract()
    assert extract().totals["net_cash"] == Decimal("-3.01")


@pytest.mark.django_db
def test_deleted_payment_without_audit_is_never_exported_as_cash():
    payment = PaymentFactory(deleted_at=timezone.now())
    with pytest.raises(ValueError, match="Zahlungs-Audit"):
        build_finance_export_data(
            camp=payment.participant.camp, period_start=payment.paid_on, period_end=timezone.localdate()
        )


@pytest.mark.django_db
@pytest.mark.parametrize("reason", ["manual", "partner", "other", "admin"])
def test_deleted_charge_without_supported_self_cancellation_is_rejected(reason):
    from tests.factories import UserFactory

    target = ParticipantFactory()
    ChargeFactory(
        participant=target,
        kind=Charge.Kind.OTHER if reason == "other" else Charge.Kind.DRINK,
        kiosk_booked_by={"manual": None, "partner": ParticipantFactory(camp=target.camp)}.get(reason, target),
        deleted_by=UserFactory() if reason == "admin" else None,
        deleted_at=timezone.now(),
    )
    with pytest.raises(ValueError, match="Audit"):
        build_finance_export_data(camp=target.camp, period_start=date(2020, 1, 1), period_end=timezone.localdate())


@pytest.mark.django_db
def test_charge_audit_chain_ignores_mutable_family_display_label(client):
    from django.urls import reverse

    from billing.services import charge_audit_snapshot
    from tests.factories import SuperUserFactory

    today = timezone.localdate()
    participant = ParticipantFactory(camp__starts_on=today, camp__ends_on=today)
    family_member = ParticipantFamilyMemberFactory(guardian=participant, first_name="Old", last_name="Label")
    charge = ChargeFactory(participant=participant, family_member=family_member, occurred_on=today)
    initial = charge_audit_snapshot(charge)
    charge.unit_price = Decimal("12.00")
    charge.save(update_fields=["unit_price", "updated_at"])
    changed = charge_audit_snapshot(charge)
    BookingAuditLog.objects.create(
        charge=charge, participant=participant, action=BookingAuditLog.Action.UPDATED, before=initial, after=changed
    )
    client.force_login(SuperUserFactory())
    response = client.post(
        reverse("participant-family-member-edit", args=[participant.pk, family_member.pk]),
        {
            "first_name": "Old",
            "last_name": "New Label",
            "role": family_member.role,
            "is_active": "on",
            "confirm_settlement_change": "1",
        },
    )
    assert response.status_code == 302
    family_member.refresh_from_db()
    assert family_member.last_name == "New Label"

    rows = build_finance_export_data(camp=participant.camp, period_start=today, period_end=today).rows

    assert sorted(row.amount for row in rows) == [Decimal("-10.00"), Decimal("10.00"), Decimal("12.00")]
    charge.refresh_from_db()
    before = charge_audit_snapshot(charge)
    charge.unit_price = Decimal("14.00")
    charge.save()
    BookingAuditLog.objects.create(
        charge=charge, participant=participant, before=before, after=charge_audit_snapshot(charge)
    )
    data = build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)
    assert data.totals["income"] == Decimal("14.00")
    assert charge.audit_logs.order_by("pk").first().after == changed
    charge.unit_price = Decimal("15.00")
    charge.save()
    with pytest.raises(ValueError, match="Buchungs-Audit"):
        build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["unit_price", "deleted_at"])
def test_contradictory_kiosk_cancellation_audit_fails_closed(field):
    from billing.services import kiosk_charge_audit_snapshot

    today = timezone.localdate()
    participant = ParticipantFactory(camp__starts_on=today, camp__ends_on=today)
    charge = ChargeFactory(
        participant=participant, kind=Charge.Kind.DRINK, kiosk_booked_by=participant, occurred_on=today
    )
    before = kiosk_charge_audit_snapshot(charge)
    charge.deleted_at = timezone.now()
    charge.save(update_fields=["deleted_at"])
    after = kiosk_charge_audit_snapshot(charge)
    after[field] = "999.00"
    KioskActionAuditLog.objects.create(
        camp=participant.camp,
        actor_participant=participant,
        target_participant=participant,
        charge=charge,
        action=KioskActionAuditLog.Action.QUICK_CANCELLED,
        description="Synthetic contradictory cancellation",
        before=before,
        after=after,
    )

    with pytest.raises(ValueError, match="Kiosk-Audit"):
        build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)


@pytest.mark.django_db
def test_restoration_and_duplicate_payment_audit_guard():
    from billing.services import payment_audit_snapshot

    today = timezone.localdate()
    payment = PaymentFactory(paid_on=today, amount=Decimal("3.45"), method="Bar")
    snapshot = payment_audit_snapshot(payment)
    for action in ("deleted", "restored"):
        PaymentAuditLog.objects.create(
            payment=payment, participant=payment.participant, before=snapshot, after=snapshot, action=action
        )
    camp = payment.participant.camp
    data = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    assert data.totals["net_cash"] == Decimal("3.45")
    assert data.totals["correction"] == 0
    PaymentAuditLog.objects.create(payment=payment, participant=payment.participant, after=snapshot, action="restored")
    with pytest.raises(ValueError, match="Zahlungs-Audit"):
        build_finance_export_data(camp=camp, period_start=today, period_end=today)


@pytest.mark.django_db
def test_archiving_preserves_source_documents_and_camp_scoped_orphans_block_export():
    participant = ParticipantFactory()
    day = timezone.localdate()
    ChargeFactory(participant=participant, occurred_on=day)
    payment = PaymentFactory(participant=participant, paid_on=day)

    def extract():
        return build_finance_export_data(camp=participant.camp, period_start=day, period_end=day)

    before = extract()
    participant.archived_at = timezone.now()
    participant.save(update_fields=["archived_at"])
    assert extract() == before
    PaymentAuditLog.objects.create(payment=payment, participant=participant, action="deleted")
    payment.delete()
    with pytest.raises(ValueError, match="Zahlungs-Audit"):
        extract()
