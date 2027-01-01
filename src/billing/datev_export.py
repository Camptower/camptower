"""Strict EXTF Buchungsstapel CSV serialization from the canonical finance extract."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from .finance_export import FINANCE_EXPORT_CURRENCY, FinanceExportData, FinanceExportRow
from .spreadsheet_security import safe_spreadsheet_cell

_DATEV_COLUMNS = (
    "Umsatz (ohne Soll/Haben-Kz)",
    "Soll/Haben-Kennzeichen",
    "WKZ Umsatz",
    "Kurs",
    "Basis-Umsatz",
    "WKZ Basis-Umsatz",
    "Konto",
    "Gegenkonto (ohne BU-Schlüssel)",
    "BU-Schlüssel",
    "Belegdatum",
    "Belegfeld 1",
    "Belegfeld 2",
    "Skonto",
    "Buchungstext",
    "Postensperre",
    "Diverse Adressnummer",
    "Geschäftspartnerbank",
    "Sachverhalt",
    "Zinssperre",
    "Beleglink",
    "Beleginfo - Art 1",
    "Beleginfo - Inhalt 1",
    "Beleginfo - Art 2",
    "Beleginfo - Inhalt 2",
    "Beleginfo - Art 3",
    "Beleginfo - Inhalt 3",
    "Beleginfo - Art 4",
    "Beleginfo - Inhalt 4",
    "Beleginfo - Art 5",
    "Beleginfo - Inhalt 5",
    "Beleginfo - Art 6",
    "Beleginfo - Inhalt 6",
    "Beleginfo - Art 7",
    "Beleginfo - Inhalt 7",
    "Beleginfo - Art 8",
    "Beleginfo - Inhalt 8",
    "KOST1 - Kostenstelle",
    "KOST2 - Kostenstelle",
    "Kost-Menge",
    "EU-Land u. UStID (Bestimmung)",
    "EU-Steuersatz (Bestimmung)",
    "Abw. Versteuerungsart",
    "Sachverhalt L+L",
    "Funktionsergänzung L+L",
    "BU 49 Hauptfunktionstyp",
    "BU 49 Hauptfunktionsnummer",
    "BU 49 Funktionsergänzung",
    "Zusatzinformation - Art 1",
    "Zusatzinformation- Inhalt 1",
    "Zusatzinformation - Art 2",
    "Zusatzinformation- Inhalt 2",
    "Zusatzinformation - Art 3",
    "Zusatzinformation- Inhalt 3",
    "Zusatzinformation - Art 4",
    "Zusatzinformation- Inhalt 4",
    "Zusatzinformation - Art 5",
    "Zusatzinformation- Inhalt 5",
    "Zusatzinformation - Art 6",
    "Zusatzinformation- Inhalt 6",
    "Zusatzinformation - Art 7",
    "Zusatzinformation- Inhalt 7",
    "Zusatzinformation - Art 8",
    "Zusatzinformation- Inhalt 8",
    "Zusatzinformation - Art 9",
    "Zusatzinformation- Inhalt 9",
    "Zusatzinformation - Art 10",
    "Zusatzinformation- Inhalt 10",
    "Zusatzinformation - Art 11",
    "Zusatzinformation- Inhalt 11",
    "Zusatzinformation - Art 12",
    "Zusatzinformation- Inhalt 12",
    "Zusatzinformation - Art 13",
    "Zusatzinformation- Inhalt 13",
    "Zusatzinformation - Art 14",
    "Zusatzinformation- Inhalt 14",
    "Zusatzinformation - Art 15",
    "Zusatzinformation- Inhalt 15",
    "Zusatzinformation - Art 16",
    "Zusatzinformation- Inhalt 16",
    "Zusatzinformation - Art 17",
    "Zusatzinformation- Inhalt 17",
    "Zusatzinformation - Art 18",
    "Zusatzinformation- Inhalt 18",
    "Zusatzinformation - Art 19",
    "Zusatzinformation- Inhalt 19",
    "Zusatzinformation - Art 20",
    "Zusatzinformation- Inhalt 20",
    "Stück",
    "Gewicht",
    "Zahlweise",
    "Forderungsart",
    "Veranlagungsjahr",
    "Zugeordnete Fälligkeit",
    "Skontotyp",
    "Auftragsnummer",
    "Buchungstyp",
    "USt-Schlüssel (Anzahlungen)",
    "EU-Land (Anzahlungen)",
    "Sachverhalt L+L (Anzahlungen)",
    "EU-Steuersatz (Anzahlungen)",
    "Erlöskonto (Anzahlungen)",
    "Herkunft-Kz",
    "Buchungs GUID",
    "KOST-Datum",
    "SEPA-Mandatsreferenz",
    "Skontosperre",
    "Gesellschaftername",
    "Beteiligtennummer",
    "Identifikationsnummer",
    "Zeichnernummer",
    "Postensperre bis",
    "Bezeichnung SoBil-Sachverhalt",
    "Kennzeichen SoBil-Buchung",
    "Festschreibung",
    "Leistungsdatum",
    "Datum Zuord. Steuerperiode",
    "Fälligkeit",
    "Generalumkehr (GU)",
    "Steuersatz",
    "Land",
    "Abrechnungsreferenz",
    "BVV-Position",
    "EU-Land u. UStID (Ursprung)",
    "EU-Steuersatz (Ursprung)",
    "Abw. Skontokonto",
)


class DatevExportError(ValueError):
    """An EXTF export could not be produced safely; errors are user-displayable."""

    def __init__(self, errors: tuple[str, ...] | list[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class DatevHeader:
    """Mandate-specific DATEV EXTF header values supplied by the organization."""

    consultant_number: str
    client_number: str
    fiscal_year_start: date
    account_length: int
    chart_of_accounts: str
    batch_name: str
    created_at: datetime
    currency: str


@dataclass(frozen=True)
class DatevPostingRule:
    """Explicit accounting mapping for one canonical row kind and category."""

    kind: str
    category: str
    account: str
    counter_account: str
    side: Literal["S", "H"]
    tax_key: str | None = None
    cost_center_selector: str | None = None
    kost1_sphere: str | None = None
    kost2_cost_center: str | None = None


@dataclass(frozen=True)
class DatevExportConfig:
    """Explicit header and posting mappings; no chart or tax defaults are inferred."""

    header: DatevHeader
    rules: tuple[DatevPostingRule, ...]


def validate_header(header: DatevHeader, data: FinanceExportData | None, errors: list[str]) -> None:
    """Check the mandate fields and, when exporting, the actual extract period."""
    currency = data.currency if data is not None else FINANCE_EXPORT_CURRENCY
    if not re.fullmatch(r"(?:[0-9]{4,6}|[0-9]{7})", header.consultant_number) or int(header.consultant_number) < 1001:
        errors.append("DATEV-Beraternummer muss 1001-9999999 (4-7 Stellen) sein")
    if not re.fullmatch(r"[0-9]{1,5}", header.client_number) or int(header.client_number) < 1:
        errors.append("DATEV-Mandantennummer muss 1-99999 sein")
    if header.account_length not in range(4, 9):
        errors.append("DATEV-Sachkontenlänge muss zwischen 4 und 8 liegen")
    if not re.fullmatch(r"(?:[0-9]{2}){1,2}", header.chart_of_accounts):
        errors.append("DATEV-Kontenrahmen muss aus zwei oder vier Ziffern bestehen")
    if not re.fullmatch(r"[A-Z]{3}", header.currency) or header.currency != currency:
        errors.append("DATEV-Währung muss ein dreistelliger ISO-Code sein und zum Export passen")
    if header.created_at.tzinfo is None:
        errors.append("DATEV-Erstellungszeitpunkt benötigt eine Zeitzone")
    if not re.fullmatch(r"[\w./ ][\w./ -]{0,29}", header.batch_name) or not header.batch_name.strip():
        errors.append("DATEV-Stapelname prüfen (1–30 Zeichen, Buchstaben, Ziffern, Leerzeichen, Punkt, / oder -)")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in header.batch_name):
        errors.append("DATEV-Stapelname enthält ein unzulässiges Steuerzeichen")
    dates: tuple[date, ...] = (header.fiscal_year_start, header.created_at)
    if data is not None:
        dates += (data.period_start, data.period_end)
    if any(not 2000 <= value.year <= 2099 for value in dates):
        errors.append("DATEV-Datumsangaben müssen zwischen 2000 und 2099 liegen.")
        return
    if data is None:
        return
    try:
        fiscal_year_end = date(
            header.fiscal_year_start.year + 1,
            header.fiscal_year_start.month,
            header.fiscal_year_start.day,
        )
    except ValueError:
        fiscal_year_end = date(header.fiscal_year_start.year + 1, 3, 1)
    if data.period_start < header.fiscal_year_start or data.period_end >= fiscal_year_end:
        errors.append("DATEV-Exportzeitraum muss innerhalb des konfigurierten Wirtschaftsjahres liegen")
    if data.period_start.year != data.period_end.year:
        errors.append("DATEV-Export am 31. Dezember trennen und je Kalenderjahr einen Buchungsstapel erstellen")
    if data.period_start > data.period_end:
        errors.append("Exportzeitraum: Beginn muss vor dem Ende liegen")


def validate_mapping(
    rule: DatevPostingRule, header: DatevHeader, errors: list[str], *, location: str, detail: str = ""
) -> None:
    """Validate a mapping independently of whether a posting currently uses it."""
    for label, account in (("account", rule.account), ("counter account", rule.counter_account)):
        if not re.fullmatch(r"[1-9][0-9]{0,8}", account) or len(account) > header.account_length + 1:
            errors.append(
                f"{location}{detail}: {label} muss eine positive DATEV-Kontonummer "
                "innerhalb der konfigurierten Länge sein"
            )
    if rule.account == rule.counter_account:
        errors.append(f"{location}{detail}: Konto und Gegenkonto müssen verschieden sein")
    if str(rule.side) not in ("S", "H"):
        errors.append(f"{location}{detail}: Soll/Haben muss S oder H sein")
    if rule.tax_key is not None and not re.fullmatch(r"[0-9]{4}", rule.tax_key):
        errors.append(f"{location}{detail}: expliziter DATEV-BU-Schlüssel muss vier Ziffern enthalten")
    for label, value in (("KOST1 sphere", rule.kost1_sphere), ("KOST2 cost center", rule.kost2_cost_center)):
        if value is not None and not re.fullmatch(r"[\w ]{1,36}", value, flags=re.UNICODE):
            errors.append(f"{location}: {label} muss 1-36 Buchstaben, Ziffern, Unterstriche oder Leerzeichen enthalten")
    if header.chart_of_accounts.lstrip("0") == "42":
        if not rule.kost1_sphere:
            errors.append(f"{location}: SKR42 verlangt eine explizite DATEV-Sphäre in KOST1")
        elif rule.kost1_sphere[0] not in "12349":
            errors.append(f"{location}: SKR42 KOST1 muss mit der konfigurierten Sphärenkennung 1-4 oder 9 beginnen")


def _validate_rule(rule: DatevPostingRule, header: DatevHeader, row: FinanceExportRow, errors: list[str]) -> None:
    validate_mapping(rule, header, errors, location=f"Zeile {row.id}", detail=f" ({row.kind}/{row.category})")
    if row.currency != header.currency:
        errors.append(
            f"Zeile {row.id} ({row.kind}/{row.category}): Währung stimmt nicht mit der DATEV-Konfiguration überein"
        )
    if row.amount == 0:
        errors.append(f"Zeile {row.id} ({row.kind}/{row.category}): DATEV akzeptiert keinen Betrag von null")
    if not row.amount.is_finite():
        errors.append(f"Zeile {row.id}: Betrag muss eine endliche Dezimalzahl sein")
    else:
        exponent = row.amount.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -2:
            errors.append(f"Zeile {row.id}: Betrag darf höchstens zwei Nachkommastellen haben")
    if row.amount.is_finite() and abs(row.amount) >= Decimal("10000000000"):
        errors.append(f"Zeile {row.id} ({row.kind}/{row.category}): Betrag überschreitet das DATEV-Feldlimit")
    if not row.reference or len(safe_spreadsheet_cell(row.reference)) > 210:
        errors.append(f"Zeile {row.id} ({row.kind}/{row.category}): Belegreferenz muss 1-210 Zeichen lang sein")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in row.reference):
        errors.append(f"Zeile {row.id}: Belegreferenz enthält ein unzulässiges Steuerzeichen")
    if len(safe_spreadsheet_cell(row.description)) > 60:
        errors.append(
            f"Zeile {row.id} ({row.kind}/{row.category}): Buchungstext überschreitet das DATEV-Limit von 60 Zeichen"
        )
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in row.description):
        errors.append(
            f"Zeile {row.id} ({row.kind}/{row.category}): Buchungstext enthält ein DATEV-unzulässiges Steuerzeichen"
        )


def _safe_belegfeld_reference(row: FinanceExportRow) -> str:
    """Return a DATEV-safe stable reference; original is retained as Beleginfo."""
    match = re.fullmatch(r"([A-Za-z])#([0-9]+)", row.reference)
    if match and len(row.reference) <= 36:
        return f"{match.group(1).upper()}-{match.group(2).zfill(5)}"
    if re.fullmatch(r"[A-Za-z0-9$&%*_/][A-Za-z0-9$&%*+/_-]{0,35}", row.reference):
        return row.reference
    prefix = {"income": "B", "expense": "A", "payment": "Z", "payout": "G", "correction": "K"}[row.kind]
    stable = re.sub(r"[^A-Za-z0-9_-]", "-", row.id)
    candidate = f"{prefix}-{stable}"
    if len(candidate) > 36:
        candidate = f"{prefix}-{hashlib.sha256(row.id.encode('utf-8')).hexdigest()[:16]}"
    return candidate


def _is_zero_payment_movement(row: FinanceExportRow) -> bool:
    """Identify zero-value payment records that DATEV cannot represent as postings."""
    if row.amount != 0:
        return False
    return row.kind == "payment" or (row.kind == "correction" and (row.related_id or "").startswith("payment:"))


def _csv_line(values: list[str | int | None], text_indexes: set[int]) -> str:
    cells = []
    for index, value in enumerate(values):
        if value is None:
            cells.append("")
        elif index in text_indexes:
            cells.append('"' + str(value).replace('"', '""') + '"')
        else:
            cells.append(str(value))
    return ";".join(cells) + "\r\n"


def serialize_datev_buchungsstapel(data: FinanceExportData, config: DatevExportConfig) -> bytes:
    """Serialize fully mapped rows as DATEV EXTF v700 Buchungsstapel bytes."""
    errors: list[str] = []
    header = config.header
    validate_header(header, data, errors)
    rows = tuple(row for row in data.rows if not _is_zero_payment_movement(row))
    if len(rows) > 99999:
        errors.append("DATEV-Buchungsstapel unterstützt höchstens 99.999 Buchungen je Datei")
    seen_ids: set[str] = set()
    resolved: list[tuple[FinanceExportRow, DatevPostingRule]] = []
    for row in rows:
        if row.id in seen_ids:
            errors.append(f"Doppelte Finanzzeilen-ID {row.id} ({row.kind}/{row.category})")
        seen_ids.add(row.id)
        if row.date < data.period_start or row.date > data.period_end:
            errors.append(f"Zeile {row.id}: Buchungsdatum liegt außerhalb des Exportzeitraums")
        matches = [
            rule
            for rule in config.rules
            if rule.kind == row.kind
            and rule.category == row.category
            and (rule.cost_center_selector is None or rule.cost_center_selector == row.cost_center)
        ]
        if not matches:
            errors.append(f"Zeile {row.id}: keine DATEV-Kontierung für {row.kind}/{row.category}")
        elif len(matches) > 1:
            errors.append(f"Zeile {row.id}: mehrdeutige DATEV-Kontierung für {row.kind}/{row.category}")
        else:
            rule = matches[0]
            _validate_rule(rule, header, row, errors)
            resolved.append((row, rule))
    if errors:
        raise DatevExportError(errors)

    created = header.created_at.strftime("%Y%m%d%H%M%S") + f"{header.created_at.microsecond // 1000:03d}"
    header_values: list[str | int | None] = [
        "EXTF",
        700,
        21,
        "Buchungsstapel",
        13,
        created,
        None,
        "RE",
        "",
        "",
        header.consultant_number,
        header.client_number,
        header.fiscal_year_start.strftime("%Y%m%d"),
        header.account_length,
        data.period_start.strftime("%Y%m%d"),
        data.period_end.strftime("%Y%m%d"),
        safe_spreadsheet_cell(header.batch_name),
        "",
        1,
        0,
        0,
        header.currency,
        None,
        "",
        None,
        None,
        header.chart_of_accounts,
        None,
        None,
        "",
        "",
    ]
    text_header_indexes = {0, 3, 7, 8, 9, 16, 17, 21, 23, 26, 29, 30}
    output = [_csv_line(header_values, text_header_indexes), _csv_line(list(_DATEV_COLUMNS), set(range(125)))]
    for row, rule in resolved:
        amount = abs(row.amount).quantize(Decimal("0.01"))
        side = rule.side if row.amount > 0 else ("H" if rule.side == "S" else "S")
        values: list[str | int | None] = [None] * 125
        values[0] = f"{amount:.2f}".replace(".", ",")
        values[1] = side
        values[6] = rule.account
        values[7] = rule.counter_account
        values[8] = rule.tax_key
        values[9] = row.date.strftime("%d%m")
        datev_reference = _safe_belegfeld_reference(row)
        values[10] = datev_reference
        if datev_reference != row.reference:
            values[20] = "CampTower-Beleg"
            values[21] = safe_spreadsheet_cell(row.reference)
        values[13] = safe_spreadsheet_cell(row.description)
        values[36] = rule.kost1_sphere
        values[37] = rule.kost2_cost_center
        output.append(_csv_line(values, {1, 8, 10, 13, 20, 21, 36, 37}))
    try:
        return "".join(output).encode("cp1252", errors="strict")
    except UnicodeEncodeError as exc:
        raise DatevExportError(
            [f"DATEV-Export enthält ein Zeichen, das Windows-1252 nicht unterstützt: {exc.reason}"]
        ) from exc
