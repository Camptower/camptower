"""KJFP NRW (Pos. 1.1.3) domain calculation and plausibility checks for a camp."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Literal

from django.core.exceptions import SuspiciousOperation, ValidationError
from django.core.files.storage import Storage
from django.utils import timezone

from .attendance import target_stay_for
from .models import (
    AttendanceDay,
    Camp,
    Charge,
    DrinkEntry,
    Expense,
    Participant,
    ParticipantFamilyMember,
    PriceRule,
)
from .services import (
    ZERO,
    build_settlement_line,
    default_charge_lines,
    family_camp_flat_lines,
    money,
)

KJFP_MIN_AGE = 6
KJFP_MAX_AGE_EXCLUSIVE = 21
KJFP_MIN_ELIGIBLE_PARTICIPANTS = 7
KJFP_OWN_CONTRIBUTION_RATE = Decimal("0.10")
KJFP_MAX_DAILY_SUBSIDY_EUR = Decimal("15.00")
KJFP_LEISURE_MAX_DAYS = 4
KJFP_MAX_MEASURE_DAYS = 21

KJFP_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("accommodation_food", "Unterkunft und Verpflegung"),
    ("leader_compensation", "Leiter/innen-Vergütung"),
    ("travel", "Fahrtkosten"),
    ("materials", "Verbrauchsmaterial"),
    ("rent_other", "Miete, Sonstiges"),
)

KJFP_CATEGORY_LABELS: dict[str, str] = dict(KJFP_CATEGORIES)

KJFP_CATEGORY_BY_COST_CENTER: dict[str, str] = {
    Expense.CostCenter.FOOD_BREAKFAST: "accommodation_food",
    Expense.CostCenter.FOOD_DINNER: "accommodation_food",
    Expense.CostCenter.FOOD_OTHER: "accommodation_food",
    Expense.CostCenter.LEADER_COMPENSATION: "leader_compensation",
    Expense.CostCenter.TRAVEL: "travel",
    Expense.CostCenter.MATERIALS: "materials",
    Expense.CostCenter.RENT_OTHER: "rent_other",
}

_ACTIVE_PARTICIPANT_STATUSES: tuple[str, ...] = (
    Participant.Status.REGISTERED,
    Participant.Status.ACTIVE,
    Participant.Status.SETTLED,
)

_FIXED_FEE_CHARGE_KINDS: frozenset[str] = frozenset(
    {
        Charge.Kind.CAMP_FLAT,
        Charge.Kind.FOOD,
        Charge.Kind.OTHER,
    }
)

_ALLOWED_RECEIPT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".heic",
        ".heif",
        ".gif",
        ".bmp",
        ".tif",
        ".tiff",
    }
)

_UMLAUT_REPLACEMENTS: dict[str, str] = {
    "ä": "ae",
    "ö": "oe",
    "ü": "ue",
    "Ä": "Ae",
    "Ö": "Oe",
    "Ü": "Ue",
    "ß": "ss",
}

_SLUG_SEPARATOR_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class KjfpPersonRow:
    """Represent one active participant or family member in the KJFP report."""

    index: int
    person_key: str
    last_name: str
    first_name: str
    full_name: str
    sort_name: str
    person_kind: str
    participant_id: int
    family_member_id: int | None
    kjfp_role: str
    role_display: str
    birth_date: date | None
    age_at_start: int | None
    postal_code: str
    gender: str
    present_nights: int
    eligible_days: int
    attendance_summary: str
    attendance_comments: tuple[str, ...]
    is_eligible_age: bool
    is_eligible: bool
    ineligible_reason: str
    fixed_fee_gross: Decimal
    fixed_fee_subsidy: Decimal
    fixed_fee_due: Decimal


@dataclass(frozen=True)
class KjfpExpenseRow:
    """Represent one approved cost-center expense included in the KJFP export."""

    receipt_number: str
    expense_id: int
    paid_date: date
    kjfp_category_key: str
    kjfp_category_label: str
    cost_center_code: str
    cost_center_label: str
    description: str
    applicant_name: str
    amount: Decimal
    has_receipt: bool
    receipt_available: bool
    receipt_filename: str
    archive_filename: str


@dataclass(frozen=True)
class KjfpExcludedExpenseRow:
    """Represent an approved expense excluded because it uses no KJFP cost center."""

    expense_id: int
    paid_date: date
    allocation_label: str
    cost_center_label: str
    description: str
    applicant_name: str
    amount: Decimal
    has_receipt: bool


@dataclass(frozen=True)
class KjfpCategorySummary:
    """Aggregate eligible expenses and available receipts for one KJFP category."""

    key: str
    label: str
    expense_count: int
    receipt_count: int
    amount: Decimal


@dataclass(frozen=True)
class KjfpCheckItem:
    """Represent one plausibility check entry in the KJFP pre-export validation."""

    level: Literal["ok", "warning", "muted"]
    code: str
    title: str
    detail: str


@dataclass(frozen=True)
class KjfpReport:
    """Complete KJFP NRW Pos. 1.1.3 report data for one camp."""

    camp: Camp
    measure_kind_label: str
    camp_nights: int
    measure_days: int
    people: tuple[KjfpPersonRow, ...]
    total_people_count: int
    eligible_participant_count: int
    leader_count: int
    staff_count: int
    intern_count: int
    total_eligible_participant_days: int
    max_possible_participant_days: int
    category_summaries: tuple[KjfpCategorySummary, ...]
    expenses: tuple[KjfpExpenseRow, ...]
    excluded_approved_expenses: tuple[KjfpExcludedExpenseRow, ...]
    pending_expense_count: int
    total_eligible_expenses: Decimal
    receipt_available_count: int
    receipt_missing_count: int
    eligible_fixed_fees_gross: Decimal
    eligible_fixed_fees_due: Decimal
    average_fee_per_eligible_participant: Decimal
    all_fixed_fees_due: Decimal
    donations_total: Decimal
    drinks_total_info: Decimal
    total_relevant_income: Decimal
    own_contribution_10pct: Decimal
    max_subsidy_90pct: Decimal
    max_subsidy_daily_cap: Decimal
    uncovered_need: Decimal
    estimated_max_kjfp_subsidy: Decimal
    checks: tuple[KjfpCheckItem, ...]
    missing_birth_date_count: int
    missing_postal_code_count: int
    missing_gender_count: int
    unreadable_receipts: tuple[str, ...]


def _measure_duration(camp: Camp) -> tuple[int, int, str]:
    """Return ``(camp_nights, measure_days, measure_kind_label)`` for ``camp``."""
    if camp.starts_on is None or camp.ends_on is None or camp.starts_on >= camp.ends_on:
        return 0, 0, "Lagerzeitraum fehlt oder ungültig"
    camp_nights = (camp.ends_on - camp.starts_on).days
    measure_days = camp_nights + 1
    if measure_days <= KJFP_LEISURE_MAX_DAYS:
        kind_label = "Freizeitmaßnahme (bis 4 Tage)"
    elif measure_days <= KJFP_MAX_MEASURE_DAYS:
        kind_label = "Kinder- und Jugenderholungsmaßnahme (5–21 Tage)"
    else:
        kind_label = "Maßnahme über 21 Tage (Förderfähige Dauer prüfen)"
    return camp_nights, measure_days, kind_label


def _format_eur(amount: Decimal) -> str:
    """Format a monetary Decimal with German thousands and comma separators."""
    quantized = money(amount)
    formatted = format(quantized, ",.2f").replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} €"


def _format_sort_name(last_name: str, first_name: str) -> str:
    """Format a person's name as ``Nachname, Vorname`` without stray separators."""
    last = last_name.strip()
    first = first_name.strip()
    if last and first:
        return f"{last}, {first}"
    return last or first


def _safe_age_on(person: Participant | ParticipantFamilyMember, reference_date: date | None) -> int | None:
    """Return age on ``reference_date``, or ``None`` when unavailable or invalid."""
    if reference_date is None or person.birth_date is None:
        return None
    try:
        return person.age_on(reference_date)
    except ValidationError:
        return None


def _resolve_stay_dates(person: Participant | ParticipantFamilyMember) -> tuple[date | None, date | None]:
    """Resolve arrival and departure dates, matching ``target_stay_for`` guardian fallback."""
    if isinstance(person, ParticipantFamilyMember):
        if person.arrival_date is not None and person.departure_date is not None:
            return person.arrival_date, person.departure_date
        return person.guardian.arrival_date, person.guardian.departure_date
    return person.arrival_date, person.departure_date


def _calculate_attendance_days(
    person: Participant | ParticipantFamilyMember,
    camp: Camp,
    camp_nights: int,
    measure_days: int,
    records: list[AttendanceDay],
) -> tuple[int, int, str, tuple[str, ...]]:
    """Compute ``(present_nights, eligible_days, summary, comments)`` clamped to camp dates."""
    if measure_days == 0 or camp.starts_on is None or camp.ends_on is None:
        return 0, 0, "Lagerzeitraum fehlt", ()

    if person.attendance_tracking_enabled:
        stay = target_stay_for(person, camp)
        if stay is not None:
            in_scope_records = [
                record
                for record in records
                if camp.starts_on <= record.date < camp.ends_on and stay[0] <= record.date < stay[1]
            ]
            present_night_dates = {record.date for record in in_scope_records if record.is_present}
            comments = tuple(comment for record in in_scope_records if (comment := (record.comment or "").strip()))
        else:
            arrival, departure = _resolve_stay_dates(person)
            if arrival is not None and departure is not None:
                # Stay dates exist but fell outside the camp window or were inverted.
                present_night_dates = set()
                comments = ()
            else:
                in_scope_records = [record for record in records if camp.starts_on <= record.date < camp.ends_on]
                present_night_dates = {record.date for record in in_scope_records if record.is_present}
                comments = tuple(comment for record in in_scope_records if (comment := (record.comment or "").strip()))
        calendar_days = {
            day
            for night in present_night_dates
            for day in (night, night + timedelta(days=1))
            if camp.starts_on <= day <= camp.ends_on
        }
        present_nights = len(present_night_dates)
        eligible_days = len(calendar_days)
    else:
        comments = ()
        if isinstance(person, Participant):
            recorded_actual_nights: int = person.actual_nights
        elif person.arrival_date is not None and person.departure_date is not None:
            recorded_actual_nights = 0
        else:
            recorded_actual_nights = person.guardian.actual_nights
        arrival, departure = _resolve_stay_dates(person)
        if arrival is not None and departure is not None:
            start_day = max(arrival, camp.starts_on)
            end_day = min(departure, camp.ends_on)
            window_nights = max((end_day - start_day).days, 0)
            if window_nights <= 0:
                present_nights = 0
                eligible_days = 0
            else:
                present_nights = (
                    min(recorded_actual_nights, window_nights) if recorded_actual_nights > 0 else window_nights
                )
                eligible_days = present_nights + 1 if present_nights > 0 else 0
        else:
            fallback_nights = recorded_actual_nights or person.booked_nights
            present_nights = min(max(fallback_nights, 0), camp_nights)
            eligible_days = present_nights + 1 if present_nights > 0 else 0

    if eligible_days >= measure_days:
        summary = "Durchgängig"
    elif eligible_days == 0:
        summary = "Abwesend"
    else:
        summary = f"Teilweise ({eligible_days}/{measure_days} Tage)"
    return present_nights, eligible_days, summary, comments


def _ineligible_reason(
    *,
    kjfp_role: str,
    role_display: str,
    birth_date: date | None,
    age_at_start: int | None,
    camp_starts_on: date | None,
    measure_days: int,
    eligible_days: int,
) -> str:
    """Return a clear German explanation when a person is not KJFP-eligible."""
    if kjfp_role:
        return f"KJFP-Rolle: {role_display}"
    if birth_date is None:
        return "Geburtsdatum fehlt"
    if camp_starts_on is None:
        return "Lagerbeginn fehlt"
    if age_at_start is None:
        return "Geburtsdatum liegt nach Lagerbeginn"
    if age_at_start < KJFP_MIN_AGE:
        return f"Alter unter {KJFP_MIN_AGE} Jahren ({age_at_start} J.)"
    if age_at_start >= KJFP_MAX_AGE_EXCLUSIVE:
        return f"Alter ab {KJFP_MAX_AGE_EXCLUSIVE} Jahren ({age_at_start} J.)"
    if measure_days == 0:
        return "Lagerzeitraum fehlt oder ungültig"
    if eligible_days <= 0:
        return "Keine anrechenbaren Tage"
    return ""


def _safe_basename(raw_name: str) -> str:
    """Return a safe single path component with traversal segments stripped."""
    normalized = raw_name.replace("\\", "/")
    basename = PurePosixPath(normalized).name
    if basename in {"", ".", ".."}:
        return "beleg"
    return basename


def _ascii_slug(text: str, *, max_length: int = 48) -> str:
    """Normalize arbitrary text into a lowercase ASCII filename slug."""
    replaced = text
    for src, target in _UMLAUT_REPLACEMENTS.items():
        replaced = replaced.replace(src, target)
    ascii_text = unicodedata.normalize("NFKD", replaced).encode("ascii", "ignore").decode("ascii").lower()
    slug = _SLUG_SEPARATOR_RE.sub("-", ascii_text).strip("-")
    if len(slug) > max_length:
        slug = slug[:max_length].rstrip("-")
    return slug


def _build_archive_filename(
    *,
    receipt_number: str,
    paid_date: date,
    description: str,
    receipt_basename: str,
) -> str:
    """Build a sanitized ZIP path under ``belege/`` without directory traversal."""
    stem = Path(receipt_basename).stem
    raw_ext = Path(receipt_basename).suffix.lower()
    ext = raw_ext if raw_ext in _ALLOWED_RECEIPT_EXTENSIONS else ""
    slug = _ascii_slug(description) or _ascii_slug(stem) or "beleg"
    return f"belege/{receipt_number}_{paid_date:%Y-%m-%d}_{slug}{ext}"


def _normalize_storage_path(raw_name: str) -> str:
    """Normalize storage-relative paths while preserving explicit traversal segments."""
    normalized = raw_name.replace("\\", "/")
    if ".." in PurePosixPath(normalized).parts:
        return normalized
    return PurePosixPath(normalized).as_posix().lstrip("/")


def _find_available_receipts(expenses: list[Expense]) -> set[str]:
    """Batch-check receipt file presence using ``storage.listdir`` with safe fallbacks."""
    receipt_locations: dict[tuple[int, str], tuple[Storage, set[tuple[str, str]]]] = {}
    for expense in expenses:
        receipt_name = (expense.receipt.name or "") if expense.receipt else ""
        if not receipt_name:
            continue
        normalized_name = _normalize_storage_path(receipt_name)
        parent = PurePosixPath(normalized_name).parent.as_posix()
        storage = expense.receipt.storage
        bucket_key = (id(storage), parent)
        entry = receipt_locations.get(bucket_key)
        candidate = (receipt_name, normalized_name)
        if entry is None:
            receipt_locations[bucket_key] = (storage, {candidate})
        else:
            entry[1].add(candidate)

    available_receipts: set[str] = set()
    for (_storage_id, receipt_location), (storage, candidates) in receipt_locations.items():
        try:
            _, filenames = storage.listdir(receipt_location)
        except SuspiciousOperation:
            continue
        except (NotImplementedError, OSError):
            for original_name, _normalized_name in candidates:
                try:
                    if storage.exists(original_name):
                        available_receipts.add(original_name)
                except (OSError, SuspiciousOperation):
                    continue
        else:
            prefix = "" if receipt_location == "." else f"{receipt_location}/"
            listed_paths = {_normalize_storage_path(f"{prefix}{filename}") for filename in filenames}
            for original_name, normalized_name in candidates:
                if normalized_name in listed_paths:
                    available_receipts.add(original_name)
    return available_receipts


def _build_checks(
    *,
    camp: Camp,
    camp_nights: int,
    measure_days: int,
    measure_kind_label: str,
    eligible_participant_count: int,
    leader_count: int,
    missing_birth_date_count: int,
    missing_postal_code_count: int,
    missing_gender_count: int,
    eligible_expense_count: int,
    receipt_missing_count: int,
    unreadable_receipts: tuple[str, ...],
    pending_expense_count: int,
    excluded_expense_count: int,
    total_eligible_expenses: Decimal,
    max_subsidy_90pct: Decimal,
    max_subsidy_daily_cap: Decimal,
    uncovered_need: Decimal,
    estimated_max_kjfp_subsidy: Decimal,
) -> tuple[KjfpCheckItem, ...]:
    """Build deterministic German plausibility checks for the KJFP report."""
    checks: list[KjfpCheckItem] = []

    if measure_days == 0 or camp.starts_on is None or camp.ends_on is None:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="camp_period",
                title="Lagerzeitraum unvollständig oder ungültig",
                detail=(
                    "Für die KJFP-Berechnung müssen Beginn und Ende des Lagers gültig gepflegt sein (Beginn vor Ende)."
                ),
            )
        )
        checks.append(
            KjfpCheckItem(
                level="muted",
                code="measure_duration",
                title="Maßnahmedauer nicht prüfbar",
                detail="Ohne gültigen Lagerzeitraum kann die Dauer der Maßnahme nicht geprüft werden.",
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="camp_period",
                title="Lagerzeitraum gültig",
                detail=(
                    f"{camp.starts_on:%d.%m.%Y} bis {camp.ends_on:%d.%m.%Y} "
                    f"({measure_days} Tage, {camp_nights} Nächte)."
                ),
            )
        )
        if measure_days > KJFP_MAX_MEASURE_DAYS:
            checks.append(
                KjfpCheckItem(
                    level="warning",
                    code="measure_duration",
                    title="Maßnahmedauer über 21 Tagen",
                    detail=(
                        f"Die berechnete Dauer beträgt {measure_days} Tage. "
                        f"Nach KJFP NRW Pos. 1.1.3 sind maximal {KJFP_MAX_MEASURE_DAYS} Veranstaltungstage förderfähig."
                    ),
                )
            )
        else:
            checks.append(
                KjfpCheckItem(
                    level="ok",
                    code="measure_duration",
                    title="Maßnahmedauer im Förderrahmen",
                    detail=f"{measure_days} Veranstaltungstage ({measure_kind_label}).",
                )
            )

    if eligible_participant_count >= KJFP_MIN_ELIGIBLE_PARTICIPANTS:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="min_eligible_participants",
                title="Mindestteilnehmerzahl erreicht",
                detail=(
                    f"{eligible_participant_count} förderfähige Teilnehmer/innen "
                    f"(6–20 Jahre, mindestens {KJFP_MIN_ELIGIBLE_PARTICIPANTS} erforderlich)."
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="min_eligible_participants",
                title="Mindestteilnehmerzahl unterschritten",
                detail=(
                    f"Aktuell nur {eligible_participant_count} förderfähige Teilnehmer/innen "
                    f"(6–20 Jahre); erforderlich sind mindestens {KJFP_MIN_ELIGIBLE_PARTICIPANTS}."
                ),
            )
        )

    if leader_count >= 1:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="leader_present",
                title="Leitungsperson vorhanden",
                detail=f"{leader_count} Person(en) mit KJFP-Rolle Leiter/in (L) erfasst.",
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="leader_present",
                title="Keine Leitungsperson (L) markiert",
                detail="Es ist keine Person mit KJFP-Rolle Leiter/in (L) eingetragen.",
            )
        )

    if missing_birth_date_count > 0:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="missing_birth_date",
                title="Fehlende Geburtsdaten",
                detail=(
                    f"Bei {missing_birth_date_count} Person(en) ohne Leitungs-/Mitarbeiterrolle fehlt das "
                    "Geburtsdatum; die Altersgrenze (6–20 Jahre) ist daher nicht prüfbar."
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="missing_birth_date",
                title="Geburtsdaten vollständig",
                detail="Für alle Teilnehmer/innen ohne Leitungsrolle liegt ein Geburtsdatum vor.",
            )
        )

    if missing_postal_code_count > 0:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="missing_postal_code",
                title="Fehlende Postleitzahlen (PLZ)",
                detail=f"Bei {missing_postal_code_count} förderfähigen Teilnehmer/innen fehlt die PLZ.",
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="missing_postal_code",
                title="Postleitzahlen vollständig",
                detail="Alle förderfähigen Teilnehmer/innen haben eine PLZ hinterlegt.",
            )
        )

    if missing_gender_count > 0:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="missing_gender",
                title="Fehlende Geschlechtsangaben",
                detail=(
                    f"Bei {missing_gender_count} förderfähigen Teilnehmer/innen fehlt die Geschlechtsangabe (m/w/d)."
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="missing_gender",
                title="Geschlechtsangaben vollständig",
                detail="Alle förderfähigen Teilnehmer/innen haben eine Geschlechtsangabe (m/w/d).",
            )
        )

    if eligible_expense_count == 0:
        checks.append(
            KjfpCheckItem(
                level="muted",
                code="receipts_complete",
                title="Keine KJFP-Ausgaben vorhanden",
                detail="Es liegen noch keine genehmigten Kostenstellen-Ausgaben in KJFP-Kategorien vor.",
            )
        )
    elif receipt_missing_count > 0:
        unreadable_note = f" Datei fehlt im Speicher: {', '.join(unreadable_receipts)}." if unreadable_receipts else ""
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="receipts_complete",
                title="Fehlende oder nicht verfügbare Belege",
                detail=(
                    f"{receipt_missing_count} von {eligible_expense_count} KJFP-Ausgaben haben keinen "
                    f"verfügbaren Beleg.{unreadable_note}"
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="receipts_complete",
                title="Alle KJFP-Belege vorhanden",
                detail=f"Für alle {eligible_expense_count} förderfähigen Ausgaben liegt ein abrufbarer Beleg vor.",
            )
        )

    if pending_expense_count > 0:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="pending_expenses",
                title="Ausstehende Auslagen prüfen",
                detail=(
                    f"Es gibt noch {pending_expense_count} nicht genehmigte Auslage(n), "
                    "die im KJFP-Export noch nicht enthalten sind."
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="pending_expenses",
                title="Keine offenen Auslagen",
                detail="Es liegen keine ausstehenden Auslagen vor.",
            )
        )

    if excluded_expense_count > 0:
        checks.append(
            KjfpCheckItem(
                level="muted",
                code="excluded_expenses",
                title="Genehmigte Ausgaben außerhalb von KJFP-Kostenstellen",
                detail=(
                    f"{excluded_expense_count} genehmigte Ausgabe(n) ohne KJFP-Kostenstelle "
                    "(z. B. Umlage) sind im KJFP-Nachweis nicht berücksichtigt."
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="excluded_expenses",
                title="Alle genehmigten Ausgaben zugeordnet",
                detail="Alle genehmigten Ausgaben sind einer KJFP-Kostenstelle zugeordnet.",
            )
        )

    if total_eligible_expenses <= ZERO:
        checks.append(
            KjfpCheckItem(
                level="muted",
                code="funding_balance",
                title="Noch keine Finanzierungsrechnung",
                detail="Ohne förderfähige Ausgaben fällt kein ungedeckter Zuschussbedarf an.",
            )
        )
    elif uncovered_need == ZERO:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="funding_balance",
                title="Überfinanzierung / kein ungedeckter Bedarf",
                detail=(
                    "Die berücksichtigten Einnahmen (TN-Gebühren und Spenden) decken die förderfähigen "
                    "Ausgaben vollständig; der rechnerische KJFP-Zuschuss beträgt 0,00 €."
                ),
            )
        )
    elif estimated_max_kjfp_subsidy < max_subsidy_90pct:
        checks.append(
            KjfpCheckItem(
                level="warning",
                code="funding_balance",
                title="Höchstzuschuss unter 90-%-Grenze gekappt",
                detail=(
                    f"Rechnerischer Höchstzuschuss {_format_eur(estimated_max_kjfp_subsidy)} liegt unter der "
                    f"90-%-Grenze ({_format_eur(max_subsidy_90pct)}; "
                    f"Tagessatzdeckel: {_format_eur(max_subsidy_daily_cap)}, "
                    f"ungedeckter Bedarf: {_format_eur(uncovered_need)})."
                ),
            )
        )
    else:
        checks.append(
            KjfpCheckItem(
                level="ok",
                code="funding_balance",
                title="Finanzierungsrahmen plausibel",
                detail=(
                    f"Ungedeckter Bedarf ({_format_eur(uncovered_need)}) und Tagessatzdeckel "
                    f"({_format_eur(max_subsidy_daily_cap)}) tragen die "
                    f"90-%-Grenze ({_format_eur(max_subsidy_90pct)})."
                ),
            )
        )

    return tuple(checks)


def build_kjfp_report(camp: Camp) -> KjfpReport:
    """Compute the complete KJFP NRW Pos. 1.1.3 report for ``camp`` with bounded queries."""
    camp_nights, measure_days, measure_kind_label = _measure_duration(camp)

    participants = list(
        Participant.objects.filter(
            camp=camp,
            archived_at__isnull=True,
            status__in=_ACTIVE_PARTICIPANT_STATUSES,
        )
        .select_related("camp", "tariff_group")
        .order_by("last_name", "first_name", "pk")
    )
    participants_by_id: dict[int, Participant] = {participant.pk: participant for participant in participants}

    family_members = list(
        ParticipantFamilyMember.objects.filter(
            guardian__camp=camp,
            guardian__archived_at__isnull=True,
            guardian__status__in=_ACTIVE_PARTICIPANT_STATUSES,
            is_active=True,
        )
        .select_related("guardian__camp")
        .order_by("last_name", "first_name", "pk")
    )
    members_by_id: dict[int, ParticipantFamilyMember] = {}
    members_by_guardian: dict[int, list[ParticipantFamilyMember]] = {}
    for member in family_members:
        guardian = participants_by_id.get(member.guardian_id)
        if guardian is not None:
            member.guardian = guardian
        members_by_id[member.pk] = member
        members_by_guardian.setdefault(member.guardian_id, []).append(member)

    attendance_records = list(AttendanceDay.objects.filter(participant__camp=camp).order_by("date", "pk"))
    participant_attendance: dict[int, list[AttendanceDay]] = {}
    member_attendance: dict[int, list[AttendanceDay]] = {}
    for record in attendance_records:
        if record.family_member_id is not None:
            member_attendance.setdefault(record.family_member_id, []).append(record)
        else:
            participant_attendance.setdefault(record.participant_id, []).append(record)

    for participant in participants:
        participant.prefetched_attendance_days = participant_attendance.get(participant.pk, [])  # type: ignore[attr-defined]
    for member in family_members:
        member.prefetched_attendance_days = member_attendance.get(member.pk, [])  # type: ignore[attr-defined]

    default_rules = list(PriceRule.objects.filter(camp=camp, is_default=True).order_by("pk"))

    fee_totals: dict[tuple[str, int], list[Decimal]] = {}

    def _add_fee(person_key: tuple[str, int], gross: Decimal, subsidy: Decimal, due: Decimal) -> None:
        acc = fee_totals.get(person_key)
        if acc is None:
            fee_totals[person_key] = [gross, subsidy, due]
        else:
            acc[0] += gross
            acc[1] += subsidy
            acc[2] += due

    for participant in participants:
        for line in default_charge_lines(participant, default_rules):
            _add_fee(("participant", participant.pk), line.gross_total, line.subsidy_amount, line.total)
        for member in members_by_guardian.get(participant.pk, ()):
            for line in family_camp_flat_lines(participant, [member], default_rules):
                _add_fee(("family_member", member.pk), line.gross_total, line.subsidy_amount, line.total)

    charges = list(
        Charge.objects.filter(
            participant__camp=camp,
            participant__archived_at__isnull=True,
            participant__status__in=_ACTIVE_PARTICIPANT_STATUSES,
            deleted_at__isnull=True,
        )
        .select_related("participant", "family_member")
        .order_by("created_at", "pk")
    )
    donations_total = ZERO
    drinks_charge_total = ZERO
    for charge in charges:
        if charge.kind == Charge.Kind.DONATION:
            donations_total += money(charge.quantity * charge.unit_price)
        elif charge.kind == Charge.Kind.DRINK:
            drinks_charge_total += money(charge.quantity * charge.unit_price)
        elif charge.kind in _FIXED_FEE_CHARGE_KINDS:
            if charge.family_member_id is not None:
                target_member = members_by_id.get(charge.family_member_id)
                if target_member is None:
                    continue
                target_key = ("family_member", target_member.pk)
                guardian = participants_by_id.get(target_member.guardian_id, charge.participant)
                line = build_settlement_line(
                    label=charge.description,
                    quantity=money(charge.quantity),
                    unit_price=charge.unit_price,
                    source=f"charge:{charge.pk}",
                    subsidy_rate=charge.foerdersatz,
                    participant=guardian,
                    family_member=target_member,
                )
            else:
                target_participant = participants_by_id.get(charge.participant_id)
                if target_participant is None:
                    continue
                target_key = ("participant", target_participant.pk)
                line = build_settlement_line(
                    label=charge.description,
                    quantity=money(charge.quantity),
                    unit_price=charge.unit_price,
                    source=f"charge:{charge.pk}",
                    subsidy_rate=charge.foerdersatz,
                    participant=target_participant,
                )
            _add_fee(target_key, line.gross_total, line.subsidy_amount, line.total)

    drink_entries = list(
        DrinkEntry.objects.filter(
            participant__camp=camp,
            participant__archived_at__isnull=True,
            participant__status__in=_ACTIVE_PARTICIPANT_STATUSES,
        ).only("id", "quantity", "unit_price")
    )
    drinks_legacy_total = sum((money(entry.total) for entry in drink_entries), ZERO)
    drinks_total_info = money(drinks_legacy_total + drinks_charge_total)
    donations_total = money(donations_total)

    raw_people: list[tuple[str, Participant | ParticipantFamilyMember]] = [
        ("participant", participant) for participant in participants
    ] + [("family_member", member) for member in family_members]
    raw_people.sort(
        key=lambda item: (
            item[1].last_name.casefold(),
            item[1].first_name.casefold(),
            0 if item[0] == "participant" else 1,
            item[1].pk,
        )
    )

    people_rows: list[KjfpPersonRow] = []
    for index, (person_kind, person) in enumerate(raw_people, start=1):
        if isinstance(person, ParticipantFamilyMember):
            participant_id = person.guardian_id
            family_member_id: int | None = person.pk
            records = member_attendance.get(person.pk, [])
            person_key_str = f"family:{person.pk}"
            fee_key = ("family_member", person.pk)
        else:
            participant_id = person.pk
            family_member_id = None
            records = participant_attendance.get(person.pk, [])
            person_key_str = f"participant:{person.pk}"
            fee_key = ("participant", person.pk)

        present_nights, eligible_days, attendance_summary, attendance_comments = _calculate_attendance_days(
            person,
            camp,
            camp_nights,
            measure_days,
            records,
        )
        age_at_start = _safe_age_on(person, camp.starts_on)
        is_eligible_age = age_at_start is not None and KJFP_MIN_AGE <= age_at_start < KJFP_MAX_AGE_EXCLUSIVE
        kjfp_role = person.kjfp_role or ""
        role_display = person.get_kjfp_role_display() or "Teilnehmer/in"
        is_eligible = (kjfp_role == "") and is_eligible_age and (eligible_days > 0)
        ineligible_reason = (
            ""
            if is_eligible
            else _ineligible_reason(
                kjfp_role=kjfp_role,
                role_display=role_display,
                birth_date=person.birth_date,
                age_at_start=age_at_start,
                camp_starts_on=camp.starts_on,
                measure_days=measure_days,
                eligible_days=eligible_days,
            )
        )
        gross_sum, subsidy_sum, due_sum = fee_totals.get(fee_key, [ZERO, ZERO, ZERO])
        people_rows.append(
            KjfpPersonRow(
                index=index,
                person_key=person_key_str,
                last_name=person.last_name,
                first_name=person.first_name,
                full_name=person.full_name,
                sort_name=_format_sort_name(person.last_name, person.first_name),
                person_kind=person_kind,
                participant_id=participant_id,
                family_member_id=family_member_id,
                kjfp_role=kjfp_role,
                role_display=role_display,
                birth_date=person.birth_date,
                age_at_start=age_at_start,
                postal_code=(person.postal_code or "").strip(),
                gender=person.gender or "",
                present_nights=present_nights,
                eligible_days=eligible_days,
                attendance_summary=attendance_summary,
                attendance_comments=attendance_comments,
                is_eligible_age=is_eligible_age,
                is_eligible=is_eligible,
                ineligible_reason=ineligible_reason,
                fixed_fee_gross=money(gross_sum),
                fixed_fee_subsidy=money(subsidy_sum),
                fixed_fee_due=money(due_sum),
            )
        )

    eligible_people = [row for row in people_rows if row.is_eligible]
    eligible_participant_count = len(eligible_people)
    leader_count = sum(1 for row in people_rows if row.kjfp_role == "L")
    staff_count = sum(1 for row in people_rows if row.kjfp_role == "M")
    intern_count = sum(1 for row in people_rows if row.kjfp_role == "H")
    total_eligible_participant_days = sum(row.eligible_days for row in eligible_people)
    max_possible_participant_days = eligible_participant_count * measure_days

    missing_birth_date_count = sum(1 for row in people_rows if row.kjfp_role == "" and row.birth_date is None)
    missing_postal_code_count = sum(1 for row in people_rows if row.is_eligible and not row.postal_code)
    missing_gender_count = sum(1 for row in people_rows if row.is_eligible and not row.gender)

    eligible_fixed_fees_gross = money(sum((row.fixed_fee_gross for row in eligible_people), ZERO))
    eligible_fixed_fees_due = money(sum((row.fixed_fee_due for row in eligible_people), ZERO))
    all_fixed_fees_due = money(sum((row.fixed_fee_due for row in people_rows), ZERO))
    average_fee_per_eligible_participant = (
        money(eligible_fixed_fees_due / eligible_participant_count) if eligible_participant_count > 0 else ZERO
    )

    camp_expenses = list(Expense.objects.filter(camp=camp).select_related("participant").order_by("pk"))
    pending_expense_count = 0
    raw_eligible_expenses: list[tuple[date, Expense]] = []
    raw_excluded_expenses: list[tuple[date, Expense]] = []

    for expense in camp_expenses:
        if expense.status == Expense.Status.PENDING:
            pending_expense_count += 1
            continue
        if expense.status != Expense.Status.APPROVED:
            continue
        paid_date = expense.paid_on or timezone.localdate(expense.created_at)
        if (
            expense.allocation_method == Expense.AllocationMethod.COST_CENTER
            and expense.cost_center in KJFP_CATEGORY_BY_COST_CENTER
        ):
            raw_eligible_expenses.append((paid_date, expense))
        else:
            raw_excluded_expenses.append((paid_date, expense))

    raw_eligible_expenses.sort(key=lambda item: (item[0], item[1].pk))
    raw_excluded_expenses.sort(key=lambda item: (item[0], item[1].pk))

    available_receipts = _find_available_receipts([expense for _paid, expense in raw_eligible_expenses])

    expense_rows: list[KjfpExpenseRow] = []
    unreadable_receipts: list[str] = []
    for index, (paid_date, expense) in enumerate(raw_eligible_expenses, start=1):
        receipt_number = f"B{index:03d}"
        category_key = KJFP_CATEGORY_BY_COST_CENTER[expense.cost_center]
        category_label = KJFP_CATEGORY_LABELS[category_key]
        raw_receipt_name = (expense.receipt.name or "") if expense.receipt else ""
        has_receipt = bool(raw_receipt_name)
        receipt_available = bool(has_receipt and raw_receipt_name in available_receipts)
        receipt_filename = _safe_basename(raw_receipt_name) if has_receipt else ""
        archive_filename = (
            _build_archive_filename(
                receipt_number=receipt_number,
                paid_date=paid_date,
                description=expense.description,
                receipt_basename=receipt_filename,
            )
            if has_receipt
            else ""
        )
        if has_receipt and not receipt_available:
            unreadable_receipts.append(f"{receipt_number}: {receipt_filename}")

        expense_rows.append(
            KjfpExpenseRow(
                receipt_number=receipt_number,
                expense_id=expense.pk,
                paid_date=paid_date,
                kjfp_category_key=category_key,
                kjfp_category_label=category_label,
                cost_center_code=expense.cost_center,
                cost_center_label=expense.get_cost_center_display() or expense.cost_center,
                description=expense.description,
                applicant_name=expense.participant.full_name if expense.participant else "Unbekannt",
                amount=money(expense.amount),
                has_receipt=has_receipt,
                receipt_available=receipt_available,
                receipt_filename=receipt_filename,
                archive_filename=archive_filename,
            )
        )

    # Custom centers have no KJFP category. Retain the camp's label even after deactivation.
    excluded_codes = {expense.cost_center for _, expense in raw_excluded_expenses if expense.cost_center}
    custom_labels = dict(camp.custom_cost_centers.filter(code__in=excluded_codes).values_list("code", "name"))
    excluded_rows = [
        KjfpExcludedExpenseRow(
            expense_id=expense.pk,
            paid_date=paid_date,
            allocation_label=expense.get_allocation_method_display(),
            cost_center_label=custom_labels.get(expense.cost_center)
            or expense.get_cost_center_display()
            or "Ohne Kostenstelle",
            description=expense.description,
            applicant_name=expense.participant.full_name if expense.participant else "Unbekannt",
            amount=money(expense.amount),
            has_receipt=bool(expense.receipt and expense.receipt.name),
        )
        for paid_date, expense in raw_excluded_expenses
    ]

    category_summaries = tuple(
        KjfpCategorySummary(
            key=category_key,
            label=category_label,
            expense_count=sum(1 for row in expense_rows if row.kjfp_category_key == category_key),
            receipt_count=sum(
                1 for row in expense_rows if row.kjfp_category_key == category_key and row.receipt_available
            ),
            amount=money(sum((row.amount for row in expense_rows if row.kjfp_category_key == category_key), ZERO)),
        )
        for category_key, category_label in KJFP_CATEGORIES
    )

    total_eligible_expenses = money(sum((row.amount for row in expense_rows), ZERO))
    receipt_available_count = sum(1 for row in expense_rows if row.receipt_available)
    receipt_missing_count = sum(1 for row in expense_rows if not row.receipt_available)

    effective_expenses = max(ZERO, total_eligible_expenses)
    own_contribution_10pct = money(effective_expenses * KJFP_OWN_CONTRIBUTION_RATE)
    max_subsidy_90pct = money(effective_expenses - own_contribution_10pct)
    max_subsidy_daily_cap = money(Decimal(total_eligible_participant_days) * KJFP_MAX_DAILY_SUBSIDY_EUR)
    total_relevant_income = money(eligible_fixed_fees_due + donations_total)
    uncovered_need = max(ZERO, money(effective_expenses - total_relevant_income))
    estimated_max_kjfp_subsidy = max(ZERO, min(max_subsidy_90pct, max_subsidy_daily_cap, uncovered_need))

    unreadable_receipts_tuple = tuple(unreadable_receipts)
    checks = _build_checks(
        camp=camp,
        camp_nights=camp_nights,
        measure_days=measure_days,
        measure_kind_label=measure_kind_label,
        eligible_participant_count=eligible_participant_count,
        leader_count=leader_count,
        missing_birth_date_count=missing_birth_date_count,
        missing_postal_code_count=missing_postal_code_count,
        missing_gender_count=missing_gender_count,
        eligible_expense_count=len(expense_rows),
        receipt_missing_count=receipt_missing_count,
        unreadable_receipts=unreadable_receipts_tuple,
        pending_expense_count=pending_expense_count,
        excluded_expense_count=len(excluded_rows),
        total_eligible_expenses=total_eligible_expenses,
        max_subsidy_90pct=max_subsidy_90pct,
        max_subsidy_daily_cap=max_subsidy_daily_cap,
        uncovered_need=uncovered_need,
        estimated_max_kjfp_subsidy=estimated_max_kjfp_subsidy,
    )

    return KjfpReport(
        camp=camp,
        measure_kind_label=measure_kind_label,
        camp_nights=camp_nights,
        measure_days=measure_days,
        people=tuple(people_rows),
        total_people_count=len(people_rows),
        eligible_participant_count=eligible_participant_count,
        leader_count=leader_count,
        staff_count=staff_count,
        intern_count=intern_count,
        total_eligible_participant_days=total_eligible_participant_days,
        max_possible_participant_days=max_possible_participant_days,
        category_summaries=category_summaries,
        expenses=tuple(expense_rows),
        excluded_approved_expenses=tuple(excluded_rows),
        pending_expense_count=pending_expense_count,
        total_eligible_expenses=total_eligible_expenses,
        receipt_available_count=receipt_available_count,
        receipt_missing_count=receipt_missing_count,
        eligible_fixed_fees_gross=eligible_fixed_fees_gross,
        eligible_fixed_fees_due=eligible_fixed_fees_due,
        average_fee_per_eligible_participant=average_fee_per_eligible_participant,
        all_fixed_fees_due=all_fixed_fees_due,
        donations_total=donations_total,
        drinks_total_info=drinks_total_info,
        total_relevant_income=total_relevant_income,
        own_contribution_10pct=own_contribution_10pct,
        max_subsidy_90pct=max_subsidy_90pct,
        max_subsidy_daily_cap=max_subsidy_daily_cap,
        uncovered_need=uncovered_need,
        estimated_max_kjfp_subsidy=estimated_max_kjfp_subsidy,
        checks=checks,
        missing_birth_date_count=missing_birth_date_count,
        missing_postal_code_count=missing_postal_code_count,
        missing_gender_count=missing_gender_count,
        unreadable_receipts=unreadable_receipts_tuple,
    )
