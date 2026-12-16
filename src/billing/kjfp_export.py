"""Generate the KJFP NRW Pos. 1.1.3 Excel workbook and ZIP receipt bundle."""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
from dataclasses import replace
from datetime import date
from io import BytesIO
from typing import IO, Any
from zipfile import ZIP_DEFLATED, ZipFile

from django.core.exceptions import SuspiciousOperation
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .kjfp import (
    KjfpReport,
    _build_checks,
    _format_eur,
    build_kjfp_report,
)
from .models import Camp, Expense
from .receipt_storage import ReceiptDecryptionError

logger = logging.getLogger(__name__)

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ZIP_CONTENT_TYPE = "application/zip"

_FORMULA_PREFIXES = ("=", "+", "-", "@")
_ILLEGAL_XLSX_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_MONEY_FORMAT = "#,##0.00"
_DATE_FORMAT = "DD.MM.YYYY"

_HEADER_FILL = PatternFill("solid", fgColor="D9EAF7")
_SECTION_FILL = PatternFill("solid", fgColor="EDF2F7")
_TOTAL_FILL = PatternFill("solid", fgColor="E2E8F0")
_INPUT_FILL = PatternFill("solid", fgColor="FFF9DB")
_HIGHLIGHT_FILL = PatternFill("solid", fgColor="D1FAE5")
_THIN_BORDER_SIDE = Side(style="thin", color="CBD5E1")
_TOP_THIN_BORDER = Border(top=_THIN_BORDER_SIDE, bottom=_THIN_BORDER_SIDE)

_CHECK_STATUS_LABELS: dict[str, tuple[str, str, str]] = {
    "ok": ("OK", "FFC6EFCE", "FF006100"),
    "warning": ("Hinweis", "FFFFEB9C", "FF9C6500"),
    "muted": ("Info", "FFE7E6E6", "FF595959"),
}


def _safe_cell_value(value: Any) -> Any:
    """Return a value without illegal XML control chars that spreadsheets cannot run as a formula."""
    if isinstance(value, str):
        sanitized = _ILLEGAL_XLSX_CHARS_RE.sub("", value)
        if sanitized.lstrip().startswith(_FORMULA_PREFIXES):
            return "'" + sanitized
        return sanitized
    return value


def _configure_landscape_printing(sheet: Any, *, title_rows: str = "$1:$1") -> None:
    """Configure landscape fit-to-width printing for a worksheet."""
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_setup.scale = None
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    if sheet.max_column >= 1 and sheet.max_row >= 1:
        sheet.print_area = f"$A$1:${get_column_letter(sheet.max_column)}${sheet.max_row}"
    if title_rows:
        sheet.print_title_rows = title_rows


def _style_table_header(sheet: Any, row_idx: int, col_count: int) -> None:
    """Apply consistent header styling across a table header row."""
    for col_idx in range(1, col_count + 1):
        cell = sheet.cell(row=row_idx, column=col_idx)
        cell.font = Font(bold=True)
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _apply_column_widths(sheet: Any, widths: dict[int, float]) -> None:
    """Set fixed column widths for readable exports and printing."""
    for col_idx, width in widths.items():
        sheet.column_dimensions[get_column_letter(col_idx)].width = width


def _write_participants_sheet(workbook: Workbook, report: KjfpReport) -> int:
    """Populate the ``Teilnahmeliste`` sheet and return the data end row."""
    sheet = workbook.create_sheet("Teilnahmeliste")
    headers = [
        "lfd. Nr.",
        "Name, Vorname",
        "Rolle (L/M/H)",
        "Alter zu Beginn",
        "PLZ",
        "Geschlecht (m/w/d)",
        "Bemerkungen (Anwesenheit)",
        "Nächte",
        "KJFP-Tage",
        "Förderfähig",
        "Hinweis",
    ]
    sheet.append(headers)
    _style_table_header(sheet, 1, len(headers))

    if report.people:
        for row in report.people:
            sheet.append(
                [
                    row.index,
                    _safe_cell_value(row.sort_name),
                    _safe_cell_value(row.kjfp_role),
                    row.age_at_start,
                    _safe_cell_value(row.postal_code),
                    _safe_cell_value(row.gender),
                    _safe_cell_value("; ".join(row.attendance_comments)),
                    row.present_nights,
                    row.eligible_days,
                    "Ja" if row.is_eligible else "Nein",
                    _safe_cell_value(row.ineligible_reason),
                ]
            )
            current_row = sheet.max_row
            sheet.cell(current_row, 1).alignment = Alignment(horizontal="right")
            sheet.cell(current_row, 3).alignment = Alignment(horizontal="center")
            sheet.cell(current_row, 4).alignment = Alignment(horizontal="right")
            sheet.cell(current_row, 6).alignment = Alignment(horizontal="center")
            sheet.cell(current_row, 8).alignment = Alignment(horizontal="right")
            sheet.cell(current_row, 9).alignment = Alignment(horizontal="right")
            sheet.cell(current_row, 10).alignment = Alignment(horizontal="center")
        data_end_row = sheet.max_row
    else:
        sheet.append([None] * len(headers))
        data_end_row = sheet.max_row

    sheet.append(
        [
            "Summe",
            "Förderfähige Teilnehmende / Teilnehmertage",
            "",
            None,
            "",
            "",
            "",
            None,
            f'=SUMIF(J$2:J${data_end_row},"Ja",I$2:I${data_end_row})',
            f'=COUNTIF(J$2:J${data_end_row},"Ja")',
            "",
        ]
    )
    total_row = sheet.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = sheet.cell(total_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _TOTAL_FILL
        cell.border = _TOP_THIN_BORDER
    sheet.cell(total_row, 9).alignment = Alignment(horizontal="right")
    sheet.cell(total_row, 10).alignment = Alignment(horizontal="center")

    _apply_column_widths(
        sheet,
        {1: 9, 2: 26, 3: 13, 4: 15, 5: 11, 6: 18, 7: 32, 8: 10, 9: 12, 10: 13, 11: 30},
    )
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = f"A1:K{data_end_row}"
    _configure_landscape_printing(sheet)
    return data_end_row


def _write_expenses_sheet(workbook: Workbook, report: KjfpReport) -> int:
    """Populate the ``Belegliste`` sheet and return the eligible-expense end row."""
    sheet = workbook.create_sheet("Belegliste")
    headers = [
        "Beleg-Nr.",
        "Datum",
        "KJFP-Kategorie",
        "Kostenstelle",
        "Beschreibung",
        "Antragsteller",
        "Betrag (EUR)",
        "Beleg vorhanden",
        "Dateiname im Paket",
    ]
    sheet.append(headers)
    _style_table_header(sheet, 1, len(headers))

    if report.expenses:
        for row in report.expenses:
            receipt_status = (
                "Ja" if row.receipt_available else ("Fehlt (Datei nicht gefunden)" if row.has_receipt else "Nein")
            )
            sheet.append(
                [
                    row.receipt_number,
                    row.paid_date,
                    row.kjfp_category_label,
                    _safe_cell_value(row.cost_center_label),
                    _safe_cell_value(row.description),
                    _safe_cell_value(row.applicant_name),
                    float(row.amount),
                    receipt_status,
                    _safe_cell_value(row.archive_filename if row.receipt_available else ""),
                ]
            )
            current_row = sheet.max_row
            sheet.cell(current_row, 2).number_format = _DATE_FORMAT
            sheet.cell(current_row, 7).number_format = _MONEY_FORMAT
        data_end_row = sheet.max_row
    else:
        sheet.append([None] * len(headers))
        data_end_row = sheet.max_row

    sheet.append(
        [
            "Summe",
            "",
            "",
            "",
            "Förderfähige Ausgaben gesamt",
            "",
            f"=SUM(G$2:G${data_end_row})",
            "",
            "",
        ]
    )
    total_row = sheet.max_row
    sheet.cell(total_row, 7).number_format = _MONEY_FORMAT
    for col_idx in range(1, len(headers) + 1):
        cell = sheet.cell(total_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _TOTAL_FILL
        cell.border = _TOP_THIN_BORDER

    if report.excluded_approved_expenses:
        sheet.append([])
        sheet.append(["Nachrichtlich: Genehmigte Ausgaben außerhalb von KJFP-Kostenstellen"])
        section_row = sheet.max_row
        sheet.cell(section_row, 1).font = Font(bold=True)
        sheet.cell(section_row, 1).fill = _SECTION_FILL

        excl_headers = [
            "Ausgaben-ID",
            "Datum",
            "Umlageart",
            "Kostenstelle",
            "Beschreibung",
            "Antragsteller",
            "Betrag (EUR)",
            "Beleg vorhanden",
        ]
        sheet.append(excl_headers)
        _style_table_header(sheet, sheet.max_row, len(excl_headers))
        excl_start = sheet.max_row + 1
        for excl in report.excluded_approved_expenses:
            sheet.append(
                [
                    excl.expense_id,
                    excl.paid_date,
                    _safe_cell_value(excl.allocation_label),
                    _safe_cell_value(excl.cost_center_label),
                    _safe_cell_value(excl.description),
                    _safe_cell_value(excl.applicant_name),
                    float(excl.amount),
                    "Ja" if excl.has_receipt else "Nein",
                ]
            )
            current_row = sheet.max_row
            sheet.cell(current_row, 2).number_format = _DATE_FORMAT
            sheet.cell(current_row, 7).number_format = _MONEY_FORMAT
        excl_end = sheet.max_row
        sheet.append(
            [
                "Summe nachrichtlich",
                "",
                "",
                "",
                "",
                "",
                f"=SUM(G${excl_start}:G${excl_end})",
                "",
            ]
        )
        excl_total_row = sheet.max_row
        sheet.cell(excl_total_row, 7).number_format = _MONEY_FORMAT
        for col_idx in range(1, len(excl_headers) + 1):
            cell = sheet.cell(excl_total_row, col_idx)
            cell.font = Font(bold=True)
            cell.fill = _TOTAL_FILL

    _apply_column_widths(
        sheet,
        {1: 11, 2: 13, 3: 26, 4: 30, 5: 32, 6: 22, 7: 15, 8: 22, 9: 38},
    )
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:I{data_end_row}"
    _configure_landscape_printing(sheet)
    return data_end_row


def _write_income_sheet(workbook: Workbook, report: KjfpReport) -> tuple[int, int, int]:
    """Populate the ``Einnahmen`` sheet and return summary row indexes."""
    sheet = workbook.create_sheet("Einnahmen")
    headers = [
        "Name, Vorname",
        "Typ",
        "KJFP-Rolle",
        "Förderfähig (6–20 J.)",
        "Feste Gebühren Brutto (EUR)",
        "CampTower-Förderung (EUR)",
        "Feste Gebühren Soll (EUR)",
    ]
    sheet.append(headers)
    _style_table_header(sheet, 1, len(headers))

    if report.people:
        for row in report.people:
            sheet.append(
                [
                    _safe_cell_value(row.sort_name),
                    "Familienmitglied" if row.person_kind == "family_member" else "Hauptkonto",
                    _safe_cell_value(row.role_display),
                    "Ja" if row.is_eligible else "Nein",
                    float(row.fixed_fee_gross),
                    float(row.fixed_fee_subsidy),
                    float(row.fixed_fee_due),
                ]
            )
            current_row = sheet.max_row
            sheet.cell(current_row, 4).alignment = Alignment(horizontal="center")
            for col_idx in (5, 6, 7):
                sheet.cell(current_row, col_idx).number_format = _MONEY_FORMAT
        data_end_row = sheet.max_row
    else:
        sheet.append([None] * len(headers))
        data_end_row = sheet.max_row

    sheet.append([])

    sheet.append(
        [
            "Feste TN-Gebühren förderfähige TN",
            "",
            "",
            "",
            f'=SUMIF(D$2:D${data_end_row},"Ja",E$2:E${data_end_row})',
            f'=SUMIF(D$2:D${data_end_row},"Ja",F$2:F${data_end_row})',
            f'=SUMIF(D$2:D${data_end_row},"Ja",G$2:G${data_end_row})',
        ]
    )
    eligible_row = sheet.max_row
    for col_idx in range(1, len(headers) + 1):
        sheet.cell(eligible_row, col_idx).font = Font(bold=True)
        sheet.cell(eligible_row, col_idx).fill = _TOTAL_FILL
    for col_idx in (5, 6, 7):
        sheet.cell(eligible_row, col_idx).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Feste TN-Gebühren gesamt",
            "",
            "",
            "",
            f"=SUM(E$2:E${data_end_row})",
            f"=SUM(F$2:F${data_end_row})",
            f"=SUM(G$2:G${data_end_row})",
        ]
    )
    all_row = sheet.max_row
    for col_idx in (5, 6, 7):
        sheet.cell(all_row, col_idx).number_format = _MONEY_FORMAT

    sheet.append(["Spenden / sonstige Einnahmen", "", "", "", None, None, float(report.donations_total)])
    donations_row = sheet.max_row
    sheet.cell(donations_row, 7).number_format = _MONEY_FORMAT

    sheet.append(
        ["Nachrichtlich: Getränke (nicht in TN-Gebühr)", "", "", "", None, None, float(report.drinks_total_info)]
    )
    drinks_row = sheet.max_row
    sheet.cell(drinks_row, 7).number_format = _MONEY_FORMAT

    _apply_column_widths(
        sheet,
        {1: 28, 2: 18, 3: 18, 4: 20, 5: 25, 6: 24, 7: 24},
    )
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:G{data_end_row}"
    _configure_landscape_printing(sheet)
    return eligible_row, donations_row, drinks_row


def _write_checks_sheet(workbook: Workbook, report: KjfpReport) -> None:
    """Populate the ``Prüfprotokoll`` sheet with status checks and KJFP notes."""
    sheet = workbook.create_sheet("Prüfprotokoll")
    headers = ["Status", "Prüfpunkt", "Details"]
    sheet.append(headers)
    _style_table_header(sheet, 1, len(headers))

    for check in report.checks:
        label, fill_color, font_color = _CHECK_STATUS_LABELS.get(
            check.level,
            ("Info", "FFE7E6E6", "FF595959"),
        )
        sheet.append(
            [
                label,
                _safe_cell_value(check.title),
                _safe_cell_value(check.detail),
            ]
        )
        current_row = sheet.max_row
        status_cell = sheet.cell(current_row, 1)
        status_cell.fill = PatternFill("solid", fgColor=fill_color)
        status_cell.font = Font(bold=True, color=font_color)
        status_cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.cell(current_row, 3).alignment = Alignment(wrap_text=True, vertical="top")

    checks_end_row = sheet.max_row
    sheet.append([])
    sheet.append(["Hinweise zur KJFP-Berechnung (Pos. 1.1.3)"])
    notes_header_row = sheet.max_row
    sheet.cell(notes_header_row, 1).font = Font(bold=True)
    sheet.cell(notes_header_row, 1).fill = _SECTION_FILL

    notes = [
        (
            "Förderfähige Personen",
            "Alter 6 bis einschließlich 20 Jahre zu Lagerbeginn ohne Leitungs-/Mitarbeiterrolle (L/M/H).",
        ),
        (
            "Veranstaltungstage",
            "An- und Abreisetag zählen gemeinsam als 2 Tage (Übernachtungen + 1), begrenzt auf den Lagerzeitraum.",
        ),
        (
            "Maßnahmedauer",
            "Bis 4 Tage Freizeitmaßnahme; 5–21 Tage Kinder- und Jugenderholungsmaßnahme.",
        ),
        (
            "Einnahmen",
            "Angerechnet werden nur feste TN-Gebühren der förderfähigen Teilnehmenden sowie Spenden (ohne Getränke).",
        ),
        (
            "Zuschussgrenzen",
            "Minimum aus 90-%-Grenze (10 % Eigenanteil), 15,00 EUR je TN-Tag und ungedecktem Bedarf.",
        ),
    ]
    for topic, explanation in notes:
        sheet.append([topic, "", explanation])
        sheet.cell(sheet.max_row, 3).alignment = Alignment(wrap_text=True, vertical="top")

    _apply_column_widths(sheet, {1: 22, 2: 38, 3: 72})
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:C{checks_end_row}"
    _configure_landscape_printing(sheet)


def _write_overview_sheet(
    sheet: Any,
    report: KjfpReport,
    *,
    people_end_row: int,
    expense_end_row: int,
    income_eligible_row: int,
    income_donations_row: int,
    income_drinks_row: int,
) -> None:
    """Populate the first sheet ``Übersicht & Nachweis`` with dynamic formulas."""
    sheet.title = "Übersicht & Nachweis"

    sheet.append(["KJFP NRW (Pos. 1.1.3) – Kostennachweis & Zuschussberechnung"])
    sheet.cell(1, 1).font = Font(bold=True, size=13)
    sheet.append([])

    sheet.append(["1. Maßnahme & Teilnehmende", "", "", ""])
    sec1_row = sheet.max_row
    for col_idx in range(1, 5):
        cell = sheet.cell(sec1_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _SECTION_FILL

    camp = report.camp
    period_label = (
        f"{camp.starts_on:%d.%m.%Y} – {camp.ends_on:%d.%m.%Y}"
        if camp.starts_on is not None and camp.ends_on is not None
        else "Lagerzeitraum fehlt"
    )
    sheet.append(["Lager", _safe_cell_value(camp.name), "", ""])
    sheet.append(["Jahr", camp.year, "", ""])
    sheet.append(["Zeitraum", period_label, "", ""])
    sheet.append(["Maßnahmeart", report.measure_kind_label, "", ""])
    sheet.append(["Veranstaltungstage", report.measure_days, f"{report.camp_nights} Übernachtungen", ""])
    sheet.append(
        [
            "Förderfähige Teilnehmende (6–20 J.)",
            f'=COUNTIF(Teilnahmeliste!J$2:J${people_end_row},"Ja")',
            (
                f"Leiter/in (L): {report.leader_count}, "
                f"Mitarbeiter/in (M): {report.staff_count}, "
                f"Hospitant/in (H): {report.intern_count}"
            ),
            "",
        ]
    )
    eligible_count_row = sheet.max_row
    sheet.append(
        [
            "Förderfähige Teilnehmertage",
            f'=SUMIF(Teilnahmeliste!J$2:J${people_end_row},"Ja",Teilnahmeliste!I$2:I${people_end_row})',
            f"Max. möglich bei voller Anwesenheit: {report.max_possible_participant_days}",
            "",
        ]
    )
    days_row = sheet.max_row

    sheet.append(
        [
            "Durchschnittlicher TN-Beitrag (EUR)",
            None,
            "Feste Gebühren (Soll) je förderfähigem TN",
            "",
        ]
    )
    avg_fee_row = sheet.max_row
    sheet.cell(avg_fee_row, 2).number_format = _MONEY_FORMAT

    sheet.append([])
    sheet.append(["2. Förderfähige Ausgaben nach KJFP-Kostenarten", "", "", ""])
    sec2_row = sheet.max_row
    for col_idx in range(1, 5):
        cell = sheet.cell(sec2_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _SECTION_FILL

    sheet.append(["KJFP-Kategorie", "Betrag (EUR)", "Anzahl Ausgaben", "Belege vorhanden"])
    cat_header_row = sheet.max_row
    _style_table_header(sheet, cat_header_row, 4)

    cat_start_row = cat_header_row + 1
    for offset, summary in enumerate(report.category_summaries):
        row_idx = cat_start_row + offset
        sheet.append(
            [
                summary.label,
                f"=SUMIF(Belegliste!C$2:C${expense_end_row},A{row_idx},Belegliste!G$2:G${expense_end_row})",
                f"=COUNTIF(Belegliste!C$2:C${expense_end_row},A{row_idx})",
                f'=COUNTIFS(Belegliste!C$2:C${expense_end_row},A{row_idx},Belegliste!H$2:H${expense_end_row},"Ja")',
            ]
        )
        sheet.cell(row_idx, 2).number_format = _MONEY_FORMAT
    cat_end_row = sheet.max_row

    sheet.append(
        [
            "Summe förderfähige Ausgaben (Gesamtausgaben)",
            f"=SUM(B{cat_start_row}:B{cat_end_row})",
            f"=SUM(C{cat_start_row}:C{cat_end_row})",
            f"=SUM(D{cat_start_row}:D{cat_end_row})",
        ]
    )
    total_exp_row = sheet.max_row
    for col_idx in range(1, 5):
        cell = sheet.cell(total_exp_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _TOTAL_FILL
        cell.border = _TOP_THIN_BORDER
    sheet.cell(total_exp_row, 2).number_format = _MONEY_FORMAT

    sheet.append([])
    sheet.append(["3. Finanzierung & Zuschussberechnung", "", "", ""])
    sec3_row = sheet.max_row
    for col_idx in range(1, 5):
        cell = sheet.cell(sec3_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _SECTION_FILL

    sheet.append(["Position", "Betrag (EUR)", "Erläuterung", ""])
    fin_header_row = sheet.max_row
    _style_table_header(sheet, fin_header_row, 3)

    sheet.append(
        [
            "Eigenanteil (10 % der Gesamtausgaben)",
            f"=ROUND(MAX(0,B{total_exp_row})*0.1,2)",
            "Mindesteigenanteil gemäß KJFP NRW Pos. 1.1.3",
        ]
    )
    own_row = sheet.max_row
    sheet.cell(own_row, 2).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Maximalzuschuss 90-%-Grenze",
            f"=MAX(0,B{total_exp_row})-B{own_row}",
            "Förderfähige Gesamtausgaben abzüglich 10 % Eigenanteil",
        ]
    )
    max90_row = sheet.max_row
    sheet.cell(max90_row, 2).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Tagessatzdeckel (15,00 EUR / Teilnehmertag)",
            f"=B{days_row}*15",
            "Maximal 15,00 EUR je förderfähigem Teilnehmertag",
        ]
    )
    cap_row = sheet.max_row
    sheet.cell(cap_row, 2).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Feste Teilnahmebeiträge (förderfähige TN)",
            f"=Einnahmen!G{income_eligible_row}",
            "Ohne Getränke und ohne Spenden",
        ]
    )
    fees_row = sheet.max_row
    sheet.cell(fees_row, 2).number_format = _MONEY_FORMAT
    sheet.cell(avg_fee_row, 2).value = f"=IF(B{eligible_count_row}>0,ROUND(B{fees_row}/B{eligible_count_row},2),0)"

    sheet.append(
        [
            "Spenden / sonstige Einnahmen",
            f"=Einnahmen!G{income_donations_row}",
            "Angerechnete Spenden",
        ]
    )
    donations_row = sheet.max_row
    sheet.cell(donations_row, 2).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Weitere eingesetzte öffentliche Mittel (Kommune/Land)",
            0.0,
            "Editierbares Feld für manuelle Ergänzung",
        ]
    )
    other_pub_row = sheet.max_row
    sheet.cell(other_pub_row, 2).number_format = _MONEY_FORMAT
    sheet.cell(other_pub_row, 2).fill = _INPUT_FILL

    sheet.append(
        [
            "Summe berücksichtigte Einnahmen",
            f"=SUM(B{fees_row}:B{other_pub_row})",
            "TN-Beiträge + Spenden + weitere öffentliche Mittel",
        ]
    )
    income_row = sheet.max_row
    sheet.cell(income_row, 2).number_format = _MONEY_FORMAT
    sheet.cell(income_row, 1).font = Font(bold=True)
    sheet.cell(income_row, 2).font = Font(bold=True)

    sheet.append(
        [
            "Ungedeckter Bedarf",
            f"=MAX(0,MAX(0,B{total_exp_row})-B{income_row})",
            "Gesamtausgaben abzüglich berücksichtigter Einnahmen (mind. 0,00 EUR)",
        ]
    )
    uncovered_row = sheet.max_row
    sheet.cell(uncovered_row, 2).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Rechnerischer Höchstzuschuss (KJFP)",
            f"=MIN(B{max90_row},B{cap_row},B{uncovered_row})",
            "Minimum aus 90-%-Grenze, Tagessatzdeckel und ungedecktem Bedarf",
        ]
    )
    subsidy_row = sheet.max_row
    for col_idx in range(1, 4):
        cell = sheet.cell(subsidy_row, col_idx)
        cell.font = Font(bold=True)
        cell.fill = _HIGHLIGHT_FILL
        cell.border = _TOP_THIN_BORDER
    sheet.cell(subsidy_row, 2).number_format = _MONEY_FORMAT

    sheet.append(
        [
            "Nachrichtlich: Getränke-Einnahmen (nicht angerechnet)",
            f"=Einnahmen!G{income_drinks_row}",
            "Informativ; Getränke zählen nicht zu den festen TN-Beiträgen",
        ]
    )
    drinks_row = sheet.max_row
    sheet.cell(drinks_row, 2).number_format = _MONEY_FORMAT

    _apply_column_widths(sheet, {1: 48, 2: 20, 3: 56, 4: 18})
    sheet.freeze_panes = "A2"
    _configure_landscape_printing(sheet, title_rows="$1:$1")


def kjfp_workbook_bytes(report: KjfpReport) -> bytes:
    """Render the complete 5-sheet KJFP XLSX workbook for ``report``."""
    workbook = Workbook()
    workbook.iso_dates = True
    overview_sheet = workbook.active

    people_end_row = _write_participants_sheet(workbook, report)
    expense_end_row = _write_expenses_sheet(workbook, report)
    income_eligible_row, income_donations_row, income_drinks_row = _write_income_sheet(workbook, report)
    _write_checks_sheet(workbook, report)

    _write_overview_sheet(
        overview_sheet,
        report,
        people_end_row=people_end_row,
        expense_end_row=expense_end_row,
        income_eligible_row=income_eligible_row,
        income_donations_row=income_donations_row,
        income_drinks_row=income_drinks_row,
    )

    desired_order = [
        "Übersicht & Nachweis",
        "Teilnahmeliste",
        "Belegliste",
        "Einnahmen",
        "Prüfprotokoll",
    ]
    workbook._sheets = [workbook[name] for name in desired_order]

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def kjfp_workbook_response(camp: Camp) -> HttpResponse:
    """Build an attachment HTTP response containing ``kjfp-daten-<year>.xlsx``."""
    report = build_kjfp_report(camp)
    response = HttpResponse(kjfp_workbook_bytes(report), content_type=XLSX_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="kjfp-daten-{camp.year}.xlsx"'
    return response


def _build_bundle_readme(
    report: KjfpReport,
    *,
    workbook_filename: str,
    created_on: date,
    included_files: list[str],
    missing_entries: list[str],
) -> str:
    """Render UTF-8 ``README.txt`` summarizing the KJFP ZIP archive contents."""
    total_expenses_eur = _format_eur(report.total_eligible_expenses).replace("€", "EUR")
    max_subsidy_eur = _format_eur(report.estimated_max_kjfp_subsidy).replace("€", "EUR")
    lines = [
        f"KJFP-Exportpaket: {report.camp.name} ({report.camp.year})",
        f"Erstellt am: {created_on:%d.%m.%Y}",
        "",
        "Enthaltene Dateien:",
        (
            f"- {workbook_filename} "
            "(5 Arbeitsblätter: Übersicht & Nachweis, Teilnahmeliste, Belegliste, Einnahmen, Prüfprotokoll)"
        ),
        "- README.txt (diese Übersicht)",
        f"- Belege unter belege/: {len(included_files)} von {len(report.expenses)} förderfähigen Ausgaben",
        "",
        "Kennzahlen (Vorab-Berechnung):",
        f"- Maßnahmeart: {report.measure_kind_label} ({report.measure_days} Tage)",
        f"- Förderfähige Teilnehmende (6–20 J.): {report.eligible_participant_count}",
        f"- Förderfähige Teilnehmertage: {report.total_eligible_participant_days}",
        f"- Förderfähige Ausgaben: {total_expenses_eur}",
        f"- Rechnerischer Höchstzuschuss: {max_subsidy_eur}",
        "",
        "Enthaltene Belegdateien:",
    ]
    if included_files:
        lines.extend(f"- {archive_name}" for archive_name in included_files)
    else:
        lines.append("- Keine Belegdateien enthalten.")

    lines.extend(["", "Fehlende oder nicht lesbare Belege:"])
    if missing_entries:
        lines.extend(f"- {entry}" for entry in missing_entries)
    else:
        lines.append("- Keine.")

    return "\n".join(lines) + "\n"


def _reconcile_report_unreadable_receipts(report: KjfpReport, failed_expense_ids: set[int]) -> KjfpReport:
    """Update report metadata and plausibility checks when receipts fail to stream into the ZIP."""
    updated_expenses = tuple(
        replace(row, receipt_available=False) if row.expense_id in failed_expense_ids else row
        for row in report.expenses
    )
    updated_categories = tuple(
        replace(
            summary,
            receipt_count=sum(
                1 for row in updated_expenses if row.kjfp_category_key == summary.key and row.receipt_available
            ),
        )
        for summary in report.category_summaries
    )
    receipt_available_count = sum(1 for row in updated_expenses if row.receipt_available)
    receipt_missing_count = sum(1 for row in updated_expenses if not row.receipt_available)
    unreadable_receipts = tuple(
        f"{row.receipt_number}: {row.receipt_filename}"
        for row in updated_expenses
        if row.has_receipt and not row.receipt_available
    )
    checks = _build_checks(
        camp=report.camp,
        camp_nights=report.camp_nights,
        measure_days=report.measure_days,
        measure_kind_label=report.measure_kind_label,
        eligible_participant_count=report.eligible_participant_count,
        leader_count=report.leader_count,
        missing_birth_date_count=report.missing_birth_date_count,
        missing_postal_code_count=report.missing_postal_code_count,
        missing_gender_count=report.missing_gender_count,
        eligible_expense_count=len(updated_expenses),
        receipt_missing_count=receipt_missing_count,
        unreadable_receipts=unreadable_receipts,
        pending_expense_count=report.pending_expense_count,
        excluded_expense_count=len(report.excluded_approved_expenses),
        total_eligible_expenses=report.total_eligible_expenses,
        max_subsidy_90pct=report.max_subsidy_90pct,
        max_subsidy_daily_cap=report.max_subsidy_daily_cap,
        uncovered_need=report.uncovered_need,
        estimated_max_kjfp_subsidy=report.estimated_max_kjfp_subsidy,
    )
    return replace(
        report,
        expenses=updated_expenses,
        category_summaries=updated_categories,
        receipt_available_count=receipt_available_count,
        receipt_missing_count=receipt_missing_count,
        unreadable_receipts=unreadable_receipts,
        checks=checks,
    )


def _write_kjfp_bundle(report: KjfpReport, target_file: IO[bytes]) -> None:
    """Stream workbook, receipts, and ``README.txt`` into ``target_file`` with TOCTOU reconciliation."""
    workbook_filename = f"kjfp-daten-{report.camp.year}.xlsx"
    available_expense_ids = [row.expense_id for row in report.expenses if row.has_receipt and row.receipt_available]
    expenses_by_id: dict[int, Expense] = (
        Expense.objects.filter(camp=report.camp, pk__in=available_expense_ids).in_bulk()
        if available_expense_ids
        else {}
    )

    included_files: list[str] = []
    missing_entries: list[str] = []
    failed_expense_ids: set[int] = set()

    with ZipFile(target_file, mode="w", compression=ZIP_DEFLATED) as archive:
        for row in report.expenses:
            if not row.has_receipt:
                missing_entries.append(f"{row.receipt_number}: Kein Beleg hochgeladen")
                continue
            if not row.receipt_available:
                missing_entries.append(
                    f"{row.receipt_number}: {row.receipt_filename or 'Beleg'} (im Speicher nicht gefunden)"
                )
                continue

            expense = expenses_by_id.get(row.expense_id)
            if expense is None or not expense.receipt or not expense.receipt.name:
                failed_expense_ids.add(row.expense_id)
                missing_entries.append(
                    f"{row.receipt_number}: {row.receipt_filename or 'Beleg'} (Datensatz/Beleg nicht verfügbar)"
                )
                continue

            with tempfile.SpooledTemporaryFile(max_size=2 * 1024 * 1024) as staged_receipt:
                try:
                    with expense.receipt.storage.open(expense.receipt.name, "rb") as receipt_file:
                        shutil.copyfileobj(receipt_file, staged_receipt, length=65536)
                except (OSError, FileNotFoundError, SuspiciousOperation, ReceiptDecryptionError):
                    failed_expense_ids.add(row.expense_id)
                    logger.warning(
                        "kjfp_bundle_receipt_read_failed",
                        extra={"expense_id": row.expense_id},
                    )
                    missing_entries.append(
                        f"{row.receipt_number}: {row.receipt_filename or 'Beleg'} (Datei nicht lesbar)"
                    )
                    continue
                staged_receipt.seek(0)
                with archive.open(row.archive_filename, "w") as zip_entry:
                    shutil.copyfileobj(staged_receipt, zip_entry, length=65536)
                included_files.append(row.archive_filename)

        effective_report = (
            _reconcile_report_unreadable_receipts(report, failed_expense_ids) if failed_expense_ids else report
        )
        archive.writestr(workbook_filename, kjfp_workbook_bytes(effective_report))
        readme_text = _build_bundle_readme(
            effective_report,
            workbook_filename=workbook_filename,
            created_on=timezone.localdate(),
            included_files=included_files,
            missing_entries=missing_entries,
        )
        archive.writestr("README.txt", readme_text.encode("utf-8"))


def kjfp_bundle_bytes(report: KjfpReport) -> bytes:
    """Build the ZIP archive containing the KJFP workbook, receipts, and ``README.txt``."""
    buffer = BytesIO()
    _write_kjfp_bundle(report, buffer)
    return buffer.getvalue()


def kjfp_bundle_response(camp: Camp) -> FileResponse:
    """Stream an attachment HTTP response containing ``kjfp-paket-<year>.zip``."""
    report = build_kjfp_report(camp)
    spool = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024)
    try:
        _write_kjfp_bundle(report, spool)
        spool.seek(0)
    except Exception:
        spool.close()
        raise
    return FileResponse(
        spool,
        as_attachment=True,
        filename=f"kjfp-paket-{camp.year}.zip",
        content_type=ZIP_CONTENT_TYPE,
    )
