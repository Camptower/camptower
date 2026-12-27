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
        before={"amount": "8.40", "paid_on": today.isoformat(), "method": payment.method},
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
    from tests.factories import ActorFactory, DrinkEntryFactory

    participant = ParticipantFactory()
    entry = DrinkEntryFactory(participant=participant)
    day = timezone.localdate(entry.booked_at)
    data = build_finance_export_data(camp=participant.camp, period_start=day, period_end=day)
    assert data.totals["income"] == Decimal("1.50")
    CreditPayout.objects.create(
        participant=participant,
        created_by=ActorFactory(),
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
    from tests.factories import ActorFactory

    target = ParticipantFactory()
    ChargeFactory(
        participant=target,
        kind=Charge.Kind.OTHER if reason == "other" else Charge.Kind.DRINK,
        kiosk_booked_by={"manual": None, "partner": ParticipantFactory(camp=target.camp)}.get(reason, target),
        deleted_by=ActorFactory() if reason == "admin" else None,
        deleted_at=timezone.now(),
    )
    with pytest.raises(ValueError, match="Audit"):
        build_finance_export_data(camp=target.camp, period_start=date(2020, 1, 1), period_end=timezone.localdate())


@pytest.mark.django_db
def test_charge_audit_chain_ignores_mutable_family_display_label(client):
    from django.urls import reverse

    from billing.services import charge_audit_snapshot
    from tests.factories import SuperUserActorFactory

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
    client.force_login(SuperUserActorFactory())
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
def test_payment_corrections_keep_the_historic_audited_method_after_restore_and_edit(client, settings):
    import csv
    import json
    from datetime import UTC, datetime
    from unittest.mock import patch

    from django.urls import reverse

    from tests.factories import SuperUserActorFactory

    payment = PaymentFactory(paid_on=date(2026, 1, 10), amount=Decimal("12.50"), method="Bar")
    camp = payment.participant.camp
    client.force_login(SuperUserActorFactory())
    created_at = PaymentAuditLog._meta.get_field("created_at")
    delete_url = reverse("payment-delete", args=[payment.pk])
    with patch.object(created_at, "pre_save", return_value=datetime(2026, 2, 2, 12, tzinfo=UTC)):
        assert client.post(delete_url).status_code == 302
    deletion = PaymentAuditLog.objects.get(payment=payment)
    with patch.object(created_at, "pre_save", return_value=datetime(2026, 3, 3, 12, tzinfo=UTC)):
        assert client.post(reverse("payment-audit-restore", args=[deletion.pk])).status_code == 302
    with patch.object(created_at, "pre_save", return_value=datetime(2026, 3, 29, 12, tzinfo=UTC)):
        response = client.post(
            reverse("admin:billing_payment_change", args=[payment.pk]),
            {
                "participant": payment.participant_id,
                "amount": "12.50",
                "paid_on": payment.paid_on.isoformat(),
                "method": "Überweisung",
                "_save": "Speichern",
            },
        )
    assert response.status_code == 302
    payment.refresh_from_db()
    assert payment.method == "Überweisung"
    profile = {
        "header": {
            "consultant_number": "12345",
            "client_number": "67890",
            "fiscal_year_start": "2026-01-01",
            "account_length": 4,
            "batch_name": "Testlager Storno",
            "currency": "EUR",
            "chart_of_accounts": "42",
        },
        "rules": [
            {
                "kind": "correction",
                "category": name,
                "account": account,
                "counter_account": counter,
                "side": "S",
                "kost1_sphere": "1",
            }
            for name, account, counter in [("Bar", "1234", "5678"), ("Überweisung", "2345", "6789")]
        ],
    }
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): profile})
    url = reverse("camp-finance-export", args=[camp.pk])
    for month, amount, side, method, accounts in [
        ("02", -12.50, "H", "Bar", ["1234", "5678"]),
        ("03", 12.50, "S", "Bar", ["1234", "5678"]),
        ("04", -12.50, "H", "Überweisung", ["2345", "6789"]),
    ]:
        if month == "04":
            with patch.object(created_at, "pre_save", return_value=datetime(2026, 4, 4, 12, tzinfo=UTC)):
                assert client.post(delete_url).status_code == 302
        period = {"start": f"2026-{month}-01", "end": f"2026-{month}-28"}
        excel = client.post(url, {**period, "format": "xlsx"})
        assert excel.status_code == 200
        detail = load_workbook(BytesIO(excel.content), data_only=True)["Buchungen"]
        assert detail.max_row == 2
        assert detail["J2"].value == method
        assert detail["E2"].value == amount
        datev = client.post(url, {**period, "format": "datev"})
        assert datev.status_code == 200
        _, columns, row = csv.reader(datev.content.decode("cp1252").splitlines(), delimiter=";")
        assert len(columns) == len(row) == 125
        assert row[:2] == ["12,50", side]
        assert row[6:8] == accounts
    deletion.refresh_from_db()
    assert deletion.before["method"] == "Bar"
    assert PaymentAuditLog.objects.filter(payment=payment).count() == 4


@pytest.mark.django_db
def test_payment_audit_without_historic_method_fails_closed():
    day = timezone.localdate()
    participant = ParticipantFactory(camp__starts_on=day, camp__ends_on=day)
    payment = PaymentFactory(participant=participant, paid_on=day, amount=Decimal("8.40"), method="Bar")
    payment.deleted_at = timezone.now()
    payment.save(update_fields=["deleted_at"])
    PaymentAuditLog.objects.create(
        participant=participant,
        payment=payment,
        action=PaymentAuditLog.Action.DELETED,
        before={"amount": "8.40", "paid_on": day.isoformat()},
    )

    with pytest.raises(ValueError, match="Zahlungs-Audit.*Zahlungsart"):
        build_finance_export_data(camp=participant.camp, period_start=day, period_end=day)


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


@pytest.mark.django_db
def test_legacy_self_restore_without_recorded_cancellation_time_is_not_backdated():
    from billing.services import charge_audit_snapshot

    target = ParticipantFactory()
    charge = ChargeFactory(participant=target, kiosk_booked_by=target, kind=Charge.Kind.DRINK)
    snapshot = charge_audit_snapshot(charge)
    log = BookingAuditLog.objects.create(
        charge=charge, participant=target, action=BookingAuditLog.Action.RESTORED, before=snapshot, after=snapshot
    )
    day = timezone.localdate(log.created_at)
    with pytest.raises(ValueError, match="Buchungs-Audit"):
        build_finance_export_data(camp=target.camp, period_start=day, period_end=day)
    log.refresh_from_db()
    assert log.before == log.after == snapshot


@pytest.mark.django_db
@pytest.mark.parametrize("ambiguous", [False, True])
def test_legacy_kiosk_family_label_uses_historical_name_or_fails_closed(ambiguous):
    from billing.services import charge_audit_snapshot

    today = timezone.localdate()
    participant = ParticipantFactory(camp__starts_on=today, camp__ends_on=today)
    family = ParticipantFamilyMemberFactory(guardian=participant, first_name="Old", last_name="Name")
    charge = ChargeFactory(
        participant=participant,
        family_member=family,
        kiosk_booked_by=participant,
        kind=Charge.Kind.DRINK,
        occurred_on=today,
        description="Wasser (Kiosk) für Old Name",
        position_report_description="Wasser (Kiosk)",
        quantity=1,
        unit_price=Decimal("3.00"),
        foerdersatz=0,
    )
    before = charge_audit_snapshot(charge)
    before.pop("position_report_description", None)  # Legacy audit format.
    if ambiguous:
        before["family_member"] = "Already Renamed"
    family.first_name = "New"
    family.save(update_fields=["first_name"])
    charge.description = "Saft (Kiosk) für New Name"
    charge.position_report_description = "Saft (Kiosk)"
    charge.unit_price = Decimal("4.00")
    charge.save()
    after = charge_audit_snapshot(charge)
    BookingAuditLog.objects.create(
        charge=charge,
        participant=participant,
        action=BookingAuditLog.Action.UPDATED,
        before=before,
        after=after,
    )
    if ambiguous:
        with pytest.raises(ValueError, match="Buchungsbeschreibung.*kanonisch"):
            build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)
    else:
        data = build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)
        assert sorted(row.description for row in data.rows) == [
            "Korrektur Saft (Kiosk)",
            "Storno Wasser (Kiosk)",
            "Wasser (Kiosk)",
        ]
        assert data.totals["income"] == Decimal("4.00")


@pytest.mark.django_db
def test_manual_family_charge_lookalike_description_is_not_rewritten():
    today = timezone.localdate()
    participant = ParticipantFactory(camp__starts_on=today, camp__ends_on=today)
    family = ParticipantFamilyMemberFactory(guardian=participant, first_name="Synthetic", last_name="Name")
    ChargeFactory(
        participant=participant,
        family_member=family,
        occurred_on=today,
        description="Manueller Text für Synthetic Name",
        position_report_description=None,
    )
    data = build_finance_export_data(camp=participant.camp, period_start=today, period_end=today)
    assert [row.description for row in data.rows] == ["Manueller Text für Synthetic Name"]
    assert load_workbook(BytesIO(finance_workbook_bytes(data)))["Buchungen"]["D2"].value == (
        "Manueller Text für Synthetic Name"
    )

    from datetime import UTC, datetime

    from billing.datev_export import DatevExportConfig, DatevHeader, DatevPostingRule, serialize_datev_buchungsstapel

    config = DatevExportConfig(
        header=DatevHeader(
            consultant_number="12345",
            client_number="67890",
            fiscal_year_start=date(today.year, 1, 1),
            account_length=4,
            chart_of_accounts="42",
            batch_name="Synthetic free text",
            created_at=datetime.now(UTC),
            currency="EUR",
        ),
        rules=(
            DatevPostingRule(
                kind="income",
                category="charge:other",
                account="8400",
                counter_account="1200",
                side="H",
                kost1_sphere="1",
            ),
        ),
    )
    assert "Manueller Text für Synthetic Name".encode("cp1252") in serialize_datev_buchungsstapel(data, config)


def _admin_payment_payload(payment, **overrides):
    payload = {
        "participant": payment.participant_id,
        "amount": str(payment.amount),
        "paid_on": payment.paid_on.isoformat(),
        "method": payment.method,
        "note": payment.note,
        "_save": "Speichern",
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_payment_admin_edits_preserve_period_history_and_both_exports(client, settings):
    import csv
    import json
    from datetime import UTC, datetime
    from unittest.mock import patch

    from django.urls import reverse

    from tests.factories import SuperUserActorFactory

    camp = CampFactory(year=2026)
    payment = PaymentFactory(participant__camp=camp, paid_on=date(2026, 1, 10), amount=Decimal("12.50"), method="Bar")
    client.force_login(SuperUserActorFactory())
    audit_time = PaymentAuditLog._meta.get_field("created_at")
    with patch.object(audit_time, "pre_save", return_value=datetime(2026, 2, 2, 12, tzinfo=UTC)):
        assert client.post(reverse("payment-delete", args=[payment.pk])).status_code == 302
    deletion = payment.audit_logs.get(action="deleted")
    with patch.object(audit_time, "pre_save", return_value=datetime(2026, 3, 3, 12, tzinfo=UTC)):
        assert client.post(reverse("payment-audit-restore", args=[deletion.pk])).status_code == 302
    payment.refresh_from_db()
    with patch.object(audit_time, "pre_save", return_value=datetime(2026, 4, 4, 12, tzinfo=UTC)):
        assert (
            client.post(
                reverse("admin:billing_payment_change", args=[payment.pk]),
                _admin_payment_payload(payment, amount="18.75", paid_on="2026-03-15", method="Überweisung"),
            ).status_code
            == 302
        )
    payment.refresh_from_db()
    assert payment.amount == Decimal("18.75")
    assert payment.paid_on == date(2026, 3, 15)
    edit = payment.audit_logs.get(action="updated")
    assert edit.before["amount"] == "12.50"
    assert edit.after["amount"] == "18.75"
    assert edit.before["paid_on"] == "2026-01-10"
    assert edit.after["paid_on"] == "2026-03-15"
    with patch.object(audit_time, "pre_save", return_value=datetime(2026, 5, 5, 12, tzinfo=UTC)):
        assert (
            client.post(
                reverse("admin:billing_payment_change", args=[payment.pk]),
                _admin_payment_payload(payment, note="Notiz"),
            ).status_code
            == 302
        )
    assert payment.audit_logs.filter(action="updated").count() == 2

    profile = {
        "header": {
            "consultant_number": "12345",
            "client_number": "67890",
            "fiscal_year_start": "2026-01-01",
            "account_length": 4,
            "batch_name": "Testlager Korrektur",
            "currency": "EUR",
            "chart_of_accounts": "42",
        },
        "rules": [
            {
                "kind": kind,
                "category": method,
                "account": account,
                "counter_account": counter,
                "side": "S",
                "kost1_sphere": "1",
            }
            for kind in ("payment", "correction")
            for method, account, counter in [("Bar", "1234", "5678"), ("Überweisung", "2345", "6789")]
        ],
    }
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): profile})
    url = reverse("camp-finance-export", args=[camp.pk])
    expected = {
        1: [(12.50, "Bar", "S", "1234", "5678")],
        2: [(-12.50, "Bar", "H", "1234", "5678")],
        3: [(12.50, "Bar", "S", "1234", "5678")],
        4: [(-12.50, "Bar", "H", "1234", "5678"), (18.75, "Überweisung", "S", "2345", "6789")],
        5: [],
    }
    identifiers = set()
    for month, rows in expected.items():
        start, end = date(2026, month, 1), date(2026, month, 28)
        query = {"start": start.isoformat(), "end": end.isoformat()}
        data = build_finance_export_data(camp=camp, period_start=start, period_end=end)
        assert data == build_finance_export_data(camp=camp, period_start=start, period_end=end)
        assert sorted((float(row.amount), row.category) for row in data.rows) == sorted((r[0], r[1]) for r in rows)
        assert not identifiers.intersection(row.id for row in data.rows)
        identifiers.update(row.id for row in data.rows)
        excel = client.post(url, {**query, "format": "xlsx"})
        assert excel.status_code == 200
        detail = load_workbook(BytesIO(excel.content), data_only=True)["Buchungen"]
        assert sorted((line[4], line[9]) for line in list(detail.values)[1:]) == sorted((r[0], r[1]) for r in rows)
        datev = client.post(url, {**query, "format": "datev"})
        assert datev.status_code == 200
        postings = list(csv.reader(datev.content.decode("cp1252").splitlines(), delimiter=";"))[2:]
        assert sorted((float(row[0].replace(",", ".")), row[1], row[6], row[7]) for row in postings) == sorted(
            (abs(r[0]), r[2], r[3], r[4]) for r in rows
        )
    all_rows = build_finance_export_data(camp=camp, period_start=date(2026, 1, 1), period_end=date(2026, 5, 31))
    assert all_rows.totals["net_cash"] == Decimal("18.75")
    assert {row.id for row in all_rows.rows} == identifiers


@pytest.mark.django_db
def test_payment_reassignment_same_camp_remains_exportable_but_cross_camp_fails_closed(client):
    from django.urls import reverse

    from tests.factories import SuperUserActorFactory

    today = timezone.localdate()
    payment = PaymentFactory(paid_on=today, amount=Decimal("5.00"))
    old_participant = payment.participant
    camp = old_participant.camp
    same_camp = ParticipantFactory(camp=camp)
    other_camp = ParticipantFactory(camp=CampFactory(year=2029))
    client.force_login(SuperUserActorFactory())
    url = reverse("admin:billing_payment_change", args=[payment.pk])
    assert client.post(url, _admin_payment_payload(payment, participant=same_camp.pk)).status_code == 302
    payment.refresh_from_db()
    assert payment.participant_id == same_camp.pk
    data = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    assert [(row.kind, row.amount) for row in data.rows] == [("payment", Decimal("5.00"))]
    assert payment.audit_logs.filter(action="updated").count() == 1
    assert client.post(url, _admin_payment_payload(payment, participant=other_camp.pk)).status_code == 302
    payment.refresh_from_db()
    assert payment.participant_id == other_camp.pk
    for target in (camp, other_camp.camp):
        with pytest.raises(ValueError, match="Zahlungs-Audit.*Lager"):
            build_finance_export_data(camp=target, period_start=today, period_end=today)


@pytest.mark.django_db
def test_finance_document_query_count_is_constant_with_group_tariff_rows():
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from billing.services import create_custom_tariff_group
    from tests.factories import DrinkEntryFactory, SuperUserActorFactory

    today = timezone.localdate()
    camp = CampFactory(tariff_mode="group", starts_on=today, ends_on=today)
    group = create_custom_tariff_group(
        camp=camp, name="Synthetic", subsidy_rate=Decimal("0.6250"), created_by=SuperUserActorFactory()
    )
    participant = ParticipantFactory(camp=camp, tariff_group=group, is_youth_group=True)

    def add_rows():
        ChargeFactory(
            participant=participant, occurred_on=today, unit_price=Decimal("10.00"), foerdersatz=Decimal("0.40")
        )
        DrinkEntryFactory(
            participant=participant, booked_at=timezone.now(), unit_price=Decimal("10.00"), foerdersatz=Decimal("0.40")
        )

    add_rows()
    with CaptureQueriesContext(connection) as single:
        first = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    for _ in range(6):
        add_rows()
    with CaptureQueriesContext(connection) as multiple:
        result = build_finance_export_data(camp=camp, period_start=today, period_end=today)
    assert first.totals["income"] == Decimal("15.00")
    assert result.totals["income"] == Decimal("105.00")
    assert len(result.rows) == 14
    assert len(single) == len(multiple)


@pytest.mark.django_db
def test_legacy_unaudited_payment_edit_fails_closed_even_outside_changed_period():
    from billing.services import payment_audit_snapshot

    payment = PaymentFactory(paid_on=date(2026, 1, 10), amount=Decimal("3.45"), method="Bar")
    snapshot = payment_audit_snapshot(payment)
    for action in ("deleted", "restored"):
        PaymentAuditLog.objects.create(
            payment=payment, participant=payment.participant, before=snapshot, after=snapshot, action=action
        )
    payment.amount = Decimal("9.00")
    payment.paid_on = date(2026, 2, 1)
    payment.save(update_fields=["amount", "paid_on"])
    with pytest.raises(ValueError, match="Zahlungs-Audit.*unvollständig"):
        build_finance_export_data(
            camp=payment.participant.camp, period_start=date(2026, 3, 1), period_end=date(2026, 3, 31)
        )


@pytest.mark.django_db
def test_payment_admin_edit_rolls_back_if_audit_write_fails(client):
    from unittest.mock import patch

    from django.urls import reverse

    from tests.factories import SuperUserActorFactory

    payment = PaymentFactory(amount=Decimal("4.00"))
    client.force_login(SuperUserActorFactory())
    with patch("billing.admin.create_payment_update_audit_log", side_effect=RuntimeError("Synthetic audit failure")):
        with pytest.raises(RuntimeError, match="Synthetic audit failure"):
            client.post(
                reverse("admin:billing_payment_change", args=[payment.pk]),
                _admin_payment_payload(payment, amount="8.00"),
            )
    payment.refresh_from_db()
    assert payment.amount == Decimal("4.00")
    assert not payment.audit_logs.exists()


@pytest.mark.django_db
def test_legacy_cross_camp_payment_move_rejects_both_camps():
    from billing.services import payment_audit_snapshot

    today = timezone.localdate()
    payment = PaymentFactory(paid_on=today, amount=Decimal("5.00"))
    original = payment.participant
    other = ParticipantFactory(camp=CampFactory(year=2029))
    snapshot = payment_audit_snapshot(payment)
    for action in ("deleted", "restored"):
        PaymentAuditLog.objects.create(
            payment=payment, participant=original, before=snapshot, after=snapshot, action=action
        )
    payment.participant = other
    payment.save(update_fields=["participant"])
    for camp in (original.camp, other.camp):
        with pytest.raises(ValueError, match="Zahlungs-Audit.*Lager"):
            build_finance_export_data(camp=camp, period_start=today, period_end=today)


@pytest.mark.django_db
def test_payment_admin_stale_form_does_not_restore_or_edit_concurrently_deleted_payment():
    from unittest.mock import MagicMock

    from django.contrib.admin import AdminSite
    from django.test import RequestFactory

    from billing.admin import PaymentAdmin
    from billing.models import Payment
    from billing.services import create_payment_delete_audit_log, payment_audit_snapshot
    from tests.factories import SuperUserActorFactory

    payment = PaymentFactory(amount=Decimal("4.00"))
    stale = Payment.objects.get(pk=payment.pk)
    admin = SuperUserActorFactory()
    create_payment_delete_audit_log(payment, payment_audit_snapshot(payment), admin)
    payment.deleted_at = timezone.now()
    payment.deleted_by = admin
    payment.save(update_fields=["deleted_at", "deleted_by"])
    request = RequestFactory().post("/")
    request.user = admin
    stale.amount = Decimal("8.00")
    form = MagicMock(changed_data=["amount"])
    PaymentAdmin(Payment, AdminSite()).save_model(request, stale, form, change=True)
    payment.refresh_from_db()
    assert payment.amount == Decimal("4.00")
    assert payment.deleted_at is not None
    assert payment.deleted_by == admin
    assert payment.audit_logs.count() == 1
