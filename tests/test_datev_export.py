from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from billing.datev_export import (
    DatevExportConfig,
    DatevExportError,
    DatevHeader,
    DatevPostingRule,
    serialize_datev_buchungsstapel,
)
from billing.finance_export import FinanceExportData, FinanceExportRow


def sample_data(*rows):
    return FinanceExportData(
        schema_version="1.0",
        currency="EUR",
        camp_id=42,
        period_start=date(2025, 6, 1),
        period_end=date(2025, 6, 30),
        rows=tuple(rows),
        totals={},
    )


def row(
    *,
    id="r-1",
    kind="income",
    category="fee",
    amount="12.30",
    reference="INV-1",
    cost_center="camp-1",
    description="Teilnahmegebühr",
):
    return FinanceExportRow(
        id=id,
        kind=kind,
        date=date(2025, 6, 15),
        description=description,
        amount=Decimal(amount),
        currency="EUR",
        reference=reference,
        cost_center=cost_center,
        category=category,
    )


def config(*rules):
    return DatevExportConfig(
        header=DatevHeader(
            consultant_number="12345",
            client_number="67890",
            fiscal_year_start=date(2025, 1, 1),
            account_length=4,
            chart_of_accounts="42",
            batch_name="CampTower Juni 2025",
            created_at=datetime(2025, 7, 1, 12, 0, tzinfo=UTC),
            currency="EUR",
        ),
        rules=tuple(rules),
    )


def rule(**kwargs):
    values = {
        "kind": "income",
        "category": "fee",
        "account": "8400",
        "counter_account": "1200",
        "side": "H",
        "kost1_sphere": "1",
    }
    values.update(kwargs)
    return DatevPostingRule(**values)


def parse_lines(payload):
    import csv
    import io

    return list(csv.reader(io.StringIO(payload.decode("cp1252")), delimiter=";", quotechar='"'))


def test_writes_extf_header_125_fields_and_mapped_booking_fixture():
    payload = serialize_datev_buchungsstapel(sample_data(row()), config(rule()))
    lines = parse_lines(payload)

    assert payload.startswith(b'"EXTF";700;21;"Buchungsstapel";13;')
    assert len(lines) == 3
    assert len(lines[1]) == 125
    assert lines[2][0:14] == [
        "12,30",
        "H",
        "",
        "",
        "",
        "",
        "8400",
        "1200",
        "",
        "1506",
        "INV-1",
        "",
        "",
        "Teilnahmegebühr",
    ]
    kost1_index = lines[1].index("KOST1 - Kostenstelle")
    assert lines[2][kost1_index] == "1"  # Explicit KOST1 sphere is never inferred from CampTower cost_center.


def test_explicit_sphere_is_kost1_and_cost_center_can_only_be_explicit_kost2():
    configured = rule(kost1_sphere="2", cost_center_selector="camp-1", kost2_cost_center="CT01")
    lines = parse_lines(serialize_datev_buchungsstapel(sample_data(row()), config(configured)))
    assert lines[1][36] == "KOST1 - Kostenstelle"
    assert lines[1][37] == "KOST2 - Kostenstelle"
    assert lines[2][36] == "2"
    assert lines[2][37] == "CT01"


def test_negative_correction_flips_side_and_uses_absolute_decimal_amount():
    correction = row(kind="correction", category="fee", amount="-0.01", id="corr-1")
    configured = rule(kind="correction")
    line = parse_lines(serialize_datev_buchungsstapel(sample_data(correction), config(configured)))[2]
    assert line[0:2] == ["0,01", "S"]


def test_datev_zero_only_payments_need_no_mapping_and_add_no_postings():
    payment = row(kind="payment", category="transfer", amount="0.00", id="payment:1")
    correction = replace(payment, id="payment-audit:1", kind="correction", related_id=payment.id)
    payload = serialize_datev_buchungsstapel(sample_data(payment, correction), config(rule()))
    assert len(parse_lines(payload)) == 2  # EXTF header and column headings only.


def test_zero_amount_non_payment_finance_rows_still_fail_closed():
    with pytest.raises(DatevExportError) as exc:
        serialize_datev_buchungsstapel(sample_data(row(kind="income", amount="0.00")), config(rule()))
    assert any("null" in error.lower() for error in exc.value.errors)


@pytest.mark.django_db
def test_zero_payment_delete_restore_service_path_is_omitted_alongside_real_payment_audit_rows():
    from io import BytesIO

    from django.utils import timezone
    from openpyxl import load_workbook

    from billing.finance_export import build_finance_export_data, finance_workbook_bytes
    from billing.models import PaymentAuditLog
    from billing.services import (
        create_payment_delete_audit_log,
        payment_audit_snapshot,
        restore_payment_from_audit_log,
    )
    from tests.factories import CampFactory, PaymentFactory, SuperUserFactory

    today = timezone.localdate()
    period_start = date(today.year, 1, 1)
    period_end = date(today.year, 12, 31)
    camp = CampFactory(year=today.year)
    admin = SuperUserFactory()
    zero = PaymentFactory(participant__camp=camp, amount=Decimal("0.00"), paid_on=today)
    nonzero = PaymentFactory(participant__camp=camp, amount=Decimal("9.25"), paid_on=today)

    zero_delete = create_payment_delete_audit_log(zero, payment_audit_snapshot(zero), admin)
    zero.deleted_at = timezone.now()
    zero.deleted_by = admin
    zero.save(update_fields=["deleted_at", "deleted_by"])
    restore_payment_from_audit_log(zero_delete, admin)
    zero_restore = PaymentAuditLog.objects.get(payment=zero, action=PaymentAuditLog.Action.RESTORED)

    create_payment_delete_audit_log(nonzero, payment_audit_snapshot(nonzero), admin)
    nonzero.deleted_at = timezone.now()
    nonzero.deleted_by = admin
    nonzero.save(update_fields=["deleted_at", "deleted_by"])
    data = build_finance_export_data(camp=camp, period_start=period_start, period_end=period_end)
    export_config = config(
        rule(kind="payment", category="", side="H"),
        rule(kind="correction", category="", side="H"),
    )
    export_config = replace(
        export_config,
        header=replace(export_config.header, fiscal_year_start=period_start),
    )
    payload = serialize_datev_buchungsstapel(data, export_config)
    workbook = load_workbook(BytesIO(finance_workbook_bytes(data)))
    zero_ids = {f"payment:{zero.pk}", f"payment-audit:{zero_delete.pk}", f"payment-audit:{zero_restore.pk}"}
    assert {entry.id for entry in data.rows if entry.amount == 0} == zero_ids
    assert {entry[0] for entry in workbook["Buchungen"].values if entry[4] == 0} == zero_ids
    lines = parse_lines(payload)

    assert sorted(line[0:2] for line in lines[2:]) == [["9,25", "H"], ["9,25", "S"]]
    assert zero.payment_reference not in payload.decode("cp1252")


def test_missing_mapping_and_ambiguous_mapping_fail_closed_with_all_errors():
    data = sample_data(row(id="missing", category="other"), row(id="ambiguous"))
    rules = (rule(), rule(account="8401"))
    with pytest.raises(DatevExportError) as exc:
        serialize_datev_buchungsstapel(data, config(*rules))
    assert any("missing" in error for error in exc.value.errors)
    assert any("ambiguous" in error for error in exc.value.errors)


def test_tax_key_is_only_written_when_explicitly_configured():
    line = parse_lines(serialize_datev_buchungsstapel(sample_data(row()), config(rule(tax_key="0003"))))[2]
    assert line[8] == "0003"
    plain = parse_lines(serialize_datev_buchungsstapel(sample_data(row()), config(rule())))[2]
    assert plain[8] == ""


def test_csv_escaping_and_formula_hardening_and_unsupported_unicode_error():
    safe = row(description='=HYPERLINK("bad") ; Zahlung')
    line = parse_lines(serialize_datev_buchungsstapel(sample_data(safe), config(rule())))[2]
    assert line[13].startswith("'=HYPERLINK")
    payload = serialize_datev_buchungsstapel(sample_data(safe), config(rule()))
    assert b'""bad""' in payload
    unsafe = row(description="Grüße 東京")
    with pytest.raises(DatevExportError, match="Windows-1252"):
        serialize_datev_buchungsstapel(sample_data(unsafe), config(rule()))


def test_period_currency_and_account_length_are_validated():
    out_of_period = row()
    object.__setattr__(out_of_period, "date", date(2025, 7, 1))
    with pytest.raises(DatevExportError) as exc:
        serialize_datev_buchungsstapel(sample_data(out_of_period), config(rule()))
    assert any("zeitraum" in error.lower() for error in exc.value.errors)

    with pytest.raises(DatevExportError) as exc:
        serialize_datev_buchungsstapel(sample_data(row()), config(rule(account="840000")))
    assert any("kontonummer" in error.lower() for error in exc.value.errors)


def test_duplicate_row_ids_rejected_to_prevent_repeat_export_double_count():
    with pytest.raises(DatevExportError) as exc:
        serialize_datev_buchungsstapel(sample_data(row(id="dup"), row(id="dup")), config(rule()))
    assert any("doppelte" in error.lower() for error in exc.value.errors)


def test_stable_hash_references_are_normalized_and_original_is_retained():
    expense = row(kind="expense", category="food", reference="A#00007")
    payment = row(kind="payment", category="transfer", reference="Z#00012", id="payment:12")
    rules = (
        rule(kind="expense", category="food", side="S", kost1_sphere="3"),
        rule(kind="payment", category="transfer", side="H", kost1_sphere="1"),
    )
    lines = parse_lines(serialize_datev_buchungsstapel(sample_data(expense, payment), config(*rules)))
    assert lines[2][10] == "A-00007"
    assert lines[2][21] == "A#00007"
    assert lines[3][10] == "Z-00012"
    assert lines[3][21] == "Z#00012"


def test_skr42_requires_supported_explicit_sphere_and_fixture_matches_column_contract():
    with pytest.raises(DatevExportError) as exc:
        serialize_datev_buchungsstapel(sample_data(row()), config(rule(kost1_sphere=None)))
    assert any("SKR42" in error for error in exc.value.errors)

    import csv
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "datev-booking-batch.txt"
    fixture_lines = list(csv.reader(fixture.open(encoding="utf-8"), delimiter=";", quotechar='"'))
    # Official DATEV Developer Portal example (EXTF header + 125 v13 fields).
    assert fixture_lines[0][0:5] == ["EXTF", "700", "21", "Buchungsstapel", "13"]
    assert len(fixture_lines[0]) == 31
    assert len(fixture_lines[1]) == 125
    assert all(len(line) == 125 for line in fixture_lines[2:])


def test_output_matches_all_official_column_headings_and_quotes_kost1():
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "datev-booking-batch.txt"
    payload = serialize_datev_buchungsstapel(sample_data(row()), config(rule()))
    assert parse_lines(payload)[1] == parse_lines(fixture.read_text().encode("cp1252"))[1]
    assert payload.split(b"\r\n")[2].split(b";")[36] == b'"1"'
    assert payload.endswith(b"\r\n")


@pytest.mark.parametrize("reference", ["+123", "-12", "Ärger", "A#" + "1" * 40])
def test_belegfeld_is_safe_and_preserves_original_in_beleginfo(reference):
    payload = serialize_datev_buchungsstapel(sample_data(row(reference=reference)), config(rule()))
    result = parse_lines(payload)[2]
    assert result[10].isascii() and len(result[10]) <= 36
    assert not result[10].startswith(("+", "-", "=", "@"))
    assert result[21].removeprefix("'") == reference


def test_rejects_empty_sphere_and_invalid_batch_header():
    from dataclasses import replace

    with pytest.raises(DatevExportError):
        serialize_datev_buchungsstapel(sample_data(row()), config(rule(kost1_sphere="")))
    profile = config(rule())
    for changes in ({"batch_name": "=SUM()"}, {"fiscal_year_start": date(9999, 1, 1)}):
        with pytest.raises(DatevExportError):
            serialize_datev_buchungsstapel(
                sample_data(row()), replace(profile, header=replace(profile.header, **changes))
            )


def test_non_calendar_fiscal_year_requires_separate_datev_files_at_calendar_year_boundary():
    december = replace(row(id="dec"), date=date(2025, 12, 31))
    january = replace(row(id="jan", amount="-5.00"), date=date(2026, 1, 2))
    data = replace(sample_data(december, january), period_start=december.date, period_end=january.date)
    cfg = config(rule())
    cfg = replace(cfg, header=replace(cfg.header, fiscal_year_start=date(2025, 7, 1)))
    with pytest.raises(DatevExportError, match="31. Dezember"):
        serialize_datev_buchungsstapel(data, cfg)
    # The cross-year limitation belongs to DATEV, not the shared workbook.
    from io import BytesIO

    from openpyxl import load_workbook

    from billing.finance_export import finance_workbook_bytes

    workbook = load_workbook(BytesIO(finance_workbook_bytes(data)))
    assert {line[0] for line in list(workbook["Buchungen"].values)[1:]} == {"dec", "jan"}
    for movement, expected in [(december, ["12,30", "H"]), (january, ["5,00", "S"])]:
        period = replace(data, period_start=movement.date, period_end=movement.date, rows=(movement,))
        batch = parse_lines(serialize_datev_buchungsstapel(period, cfg))
        assert batch[2][0:2] == expected
        assert batch[2][9] == movement.date.strftime("%d%m")
