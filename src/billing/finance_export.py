"""Period-scoped, privacy-conscious finance workbook source data.

This export is a transaction ledger, not a balance sheet or accounting system.
Settlement lines describe current calculated receivables; cash movements and
approved expenses remain separate rows so a user can reconcile them without
counting payments as new income.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any, Literal

from django.db.models import Prefetch, Q
from django.utils import timezone
from openpyxl import Workbook

from .models import (
    BookingAuditLog,
    Camp,
    Charge,
    CreditPayout,
    DrinkEntry,
    Expense,
    ExpenseAllocation,
    KioskActionAuditLog,
    MealSignup,
    Payment,
    PaymentAuditLog,
)
from .services import (
    build_settlement_line,
    calculate_camp_settlements,
    charge_audit_snapshot,
    money,
    payment_audit_snapshot,
)
from .spreadsheet_security import safe_spreadsheet_cell

FINANCE_EXPORT_SCHEMA_VERSION = "1.0"
FINANCE_EXPORT_CURRENCY = "EUR"
FinanceRowKind = Literal["income", "expense", "payment", "payout", "correction"]


@dataclass(frozen=True)
class FinanceExportRow:
    """One stable, source-linked finance movement, signed from camp perspective."""

    id: str
    kind: FinanceRowKind
    date: date
    description: str
    amount: Decimal
    currency: str
    reference: str
    related_id: str | None = None
    cost_center: str = ""
    category: str = ""


@dataclass(frozen=True)
class FinanceExportData:
    """Versioned canonical rows used by the workbook and DATEV adapters."""

    schema_version: str
    currency: str
    camp_id: int
    period_start: date
    period_end: date
    rows: tuple[FinanceExportRow, ...]
    totals: dict[str, Decimal]


def _row_date(value: date | None, *, fallback: date | None, label: str) -> date:
    resolved = value or fallback
    if resolved is None:
        raise ValueError(f"Für {label} fehlt ein Buchungsdatum; das Lager hat kein Enddatum.")
    return resolved


def _within_period(value: date, start: date, end: date) -> bool:
    return start <= value <= end


def _money(value: Decimal) -> Decimal:
    return money(Decimal(value))


def _same_charge_state(left: object, right: object) -> bool:
    """Compare stable booking fields, ignoring display metadata absent in old audits."""
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False
    display_keys = {"family_member", "position_report_description"}
    return {key: value for key, value in left.items() if key not in display_keys} == {
        key: value for key, value in right.items() if key not in display_keys
    }


def _next_charge_state(event: BookingAuditLog, previous: dict[str, Any]) -> dict[str, Any]:
    """Carry proven label provenance across legacy audit snapshots without modifying them."""
    snapshot = event.after
    if isinstance(snapshot, dict) and "position_report_description" not in snapshot:
        if snapshot.get("description") == previous.get("description"):
            if "position_report_description" in previous:
                return {**snapshot, "position_report_description": previous["position_report_description"]}
        elif event.action == BookingAuditLog.Action.UPDATED:
            # In the old format only the administrative editor recorded
            # description changes. New kiosk edits record their canonical label.
            return {**snapshot, "position_report_description": None}
    return snapshot


def _finance_charge_label(charge: Charge, snapshot: dict[str, Any], current: dict[str, Any]) -> str:
    """Use a non-identifying system label, never guess a renamed historical family identity."""
    label = snapshot.get("description")
    error = f"Buchungsbeschreibung für {charge.booking_reference}: kanonischen Text prüfen."
    if not isinstance(label, str):
        raise ValueError(error)
    provenance = "position_report_description"
    if provenance in snapshot:
        canonical = snapshot[provenance]
        if canonical is None:
            return label  # Explicitly entered free text; not a generated suffix.
    elif snapshot.get("description") == current.get("description") and current.get(provenance) is not None:
        # The exact same persisted description still has its generated label.
        canonical = current[provenance]
    else:
        kiosk_origin = bool(
            charge.kiosk_booked_by_id or charge.meal_signups.all() or charge.kiosk_action_audit_logs.all()
        )
        # A non-family QUICK_BOOKED audit is created only for a linked target.
        # Its immutable provenance survives clearing the nullable actor relation.
        linked_creations = [
            audit
            for audit in charge.kiosk_action_audit_logs.all()
            if audit.action == KioskActionAuditLog.Action.QUICK_BOOKED and audit.target_family_member_id is None
        ]
        linked_participant = bool(linked_creations) or (
            charge.kiosk_booked_by_id is not None and charge.kiosk_booked_by_id != charge.participant_id
        )
        if not kiosk_origin or (
            "family_member" not in snapshot and charge.family_member_id is None and not linked_participant
        ):
            return label
        if " für " not in label:
            return label
        # Legacy audits have no canonical field. Accept only the exact machine
        # suffix with the immutable name from that historical snapshot. A
        # current mutable family name cannot establish a historical label.
        historical_name = snapshot.get("family_member")
        if snapshot is not current and isinstance(historical_name, str) and historical_name:
            suffix = " für " + historical_name
            if label.endswith(suffix) and len(label) > len(suffix):
                return label[: -len(suffix)]
        # For legacy linked-participant quick bookings, the dedicated creation
        # audit retains a non-mutable target name and financial source state.
        # Never substitute the participant's current name for historical proof.
        if snapshot is not current and linked_participant and charge.family_member_id is None:
            expected = {
                key: value for key, value in snapshot.items() if key not in {"description", "family_member", provenance}
            }
            for audit in linked_creations:
                if (
                    audit.target_participant_id == charge.participant_id
                    and audit.actor_participant_id != charge.participant_id
                    and audit.camp_id == charge.participant.camp_id
                    and audit.after == {**expected, "deleted_at": None}
                    and audit.target_display_name_snapshot
                ):
                    suffix = " für " + audit.target_display_name_snapshot
                    if label.endswith(suffix) and label[: -len(suffix)].endswith(" (Kiosk)"):
                        return label[: -len(suffix)]
        raise ValueError(error)
    if isinstance(canonical, str) and canonical and (label == canonical or label.startswith(canonical + " für ")):
        return canonical
    raise ValueError(error)


def _kiosk_deletions(charge: Charge, events: list[BookingAuditLog]) -> list[KioskActionAuditLog]:
    """Retain meal cancellations consumed by restores, as well as a current cancellation."""
    audits = [
        audit
        for audit in charge.kiosk_action_audit_logs.all()
        if audit.action != KioskActionAuditLog.Action.QUICK_BOOKED
    ]
    signups = list(charge.meal_signups.all())
    if not signups:
        return [audit for audit in audits if audit.action != KioskActionAuditLog.Action.MEAL_BOOKED]
    if len(signups) != 1:
        raise ValueError(f"Kiosk-Audit für {charge.booking_reference} prüfen.")
    signup = signups[0]
    # An ordinary meal rebooking replaces the current signup/charge. Its earlier
    # cancellations do not belong to the remaining ledger unless an admin
    # restoration explicitly consumed one. Only the last unsuperseded
    # retraction preceding that restoration can supply its missing transition.
    candidates: list[KioskActionAuditLog] = []
    pending: list[KioskActionAuditLog] = []
    timeline: list[BookingAuditLog | KioskActionAuditLog] = [*events, *audits]
    for event in sorted(timeline, key=lambda item: (item.created_at, item.pk)):
        if isinstance(event, KioskActionAuditLog):
            if event.action == KioskActionAuditLog.Action.MEAL_RETRACTED:
                pending.append(event)
            elif event.action == KioskActionAuditLog.Action.MEAL_BOOKED:
                pending.clear()
            else:
                raise ValueError(f"Kiosk-Audit für {charge.booking_reference} prüfen.")
        else:
            if event.action == BookingAuditLog.Action.RESTORED and pending:
                # A recorded self-service deletion time may refer to a later
                # cancellation, not to an older superseded partner retraction.
                if isinstance(event.before, dict) and "deleted_at" in event.before:
                    matching = [
                        audit
                        for audit in pending
                        if isinstance(audit.after, dict)
                        and isinstance(audit.after.get("charge"), dict)
                        and audit.after["charge"].get("deleted_at") == event.before["deleted_at"]
                    ]
                else:
                    matching = pending
                if len(matching) > 1:
                    raise ValueError(f"Kiosk-Audit für {charge.booking_reference} prüfen.")
                candidates.extend(matching)
            pending.clear()
    if signup.status == MealSignup.Status.RETRACTED and signup.retracted_at is not None:
        current = [audit for audit in pending if audit.created_at >= signup.retracted_at]
        if len(current) > 1:
            raise ValueError(f"Kiosk-Audit für {charge.booking_reference} prüfen.")
        candidates.extend(current)

    return candidates


def _supported_kiosk_charge(charge: Charge, deleted_at: datetime, *, historical: bool = False) -> bool:
    signups = list(charge.meal_signups.all())
    if not signups:
        return charge.kind in {Charge.Kind.DRINK, Charge.Kind.FOOD} and charge.kiosk_booked_by_id is not None
    signup = signups[0]
    return (
        charge.kind == Charge.Kind.FOOD
        and signup.participant_id == charge.participant_id
        and signup.family_member_id == charge.family_member_id
        and (
            historical
            or (
                signup.status == MealSignup.Status.RETRACTED
                and signup.retracted_at is not None
                and signup.retracted_at <= deleted_at
            )
        )
    )


def _kiosk_deletion_time(charge: Charge, audit: KioskActionAuditLog, state: dict[str, Any]) -> datetime:
    """Check the kiosk snapshot against the financial state at the time of cancellation."""
    error = f"Kiosk-Audit für {charge.booking_reference} prüfen."
    meal = bool(charge.meal_signups.all())
    expected_action = KioskActionAuditLog.Action.MEAL_RETRACTED if meal else KioskActionAuditLog.Action.QUICK_CANCELLED
    if (
        audit.action != expected_action
        or audit.camp_id != charge.participant.camp_id
        or audit.target_participant_id != charge.participant_id
        or audit.target_family_member_id != charge.family_member_id
    ):
        raise ValueError(error)
    before, after = audit.before, audit.after
    retracted_at = None
    if meal:
        signup = charge.meal_signups.all()[0]
        if (
            not isinstance(before, dict)
            or not isinstance(after, dict)
            or before.get("status") != MealSignup.Status.ACTIVE
            or after.get("status") != MealSignup.Status.RETRACTED
            or signup.participant_id != charge.participant_id
            or signup.family_member_id != charge.family_member_id
            or charge.kind != Charge.Kind.FOOD
            or any(
                snapshot.get("meal_date") != signup.meal_date.isoformat() or snapshot.get("meal") != signup.meal
                for snapshot in (before, after)
            )
        ):
            raise ValueError(error)
        try:
            retracted_at = datetime.fromisoformat(after["retracted_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(error) from exc
        if timezone.is_naive(retracted_at):
            raise ValueError(error)
        before, after = before.get("charge"), after.get("charge")
    # kiosk_charge_audit_snapshot deliberately omits the two display fields.
    expected = {
        k: v for k, v in state.items() if k not in {"description", "family_member", "position_report_description"}
    }
    if not isinstance(after, dict) or before != {**expected, "deleted_at": None}:
        raise ValueError(error)
    try:
        deleted_at = datetime.fromisoformat(after["deleted_at"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(error) from exc
    if (
        timezone.is_naive(deleted_at)
        or deleted_at > audit.created_at
        or after != {**expected, "deleted_at": deleted_at.isoformat()}
        or (retracted_at > deleted_at if retracted_at is not None else not _supported_kiosk_charge(charge, deleted_at))
    ):
        raise ValueError(error)
    return deleted_at


def _document_rows(camp: Camp) -> list[FinanceExportRow]:
    """Expand source documents exactly once, including reversals on their local event date."""
    rows: list[FinanceExportRow] = []
    charges = (
        Charge.objects.filter(participant__camp=camp)
        .select_related("participant__camp", "participant__tariff_group", "family_member")
        .prefetch_related(
            "audit_logs",
            "meal_signups",
            Prefetch(
                "kiosk_action_audit_logs",
                queryset=KioskActionAuditLog.objects.filter(
                    action__in=[
                        KioskActionAuditLog.Action.QUICK_BOOKED,
                        KioskActionAuditLog.Action.QUICK_CANCELLED,
                        KioskActionAuditLog.Action.MEAL_RETRACTED,
                        KioskActionAuditLog.Action.MEAL_BOOKED,
                    ]
                ),
            ),
        )
    )
    for charge in charges:
        events = sorted(charge.audit_logs.all(), key=lambda event: (event.created_at, event.pk))
        current = charge_audit_snapshot(charge)
        initial: dict[str, Any] = events[0].before if events else current
        if events and events[0].action == BookingAuditLog.Action.RESTORED and isinstance(initial, dict):
            initial = {key: value for key, value in initial.items() if key != "deleted_at"}
        try:
            day = (
                date.fromisoformat(initial["occurred_on"])
                if initial.get("occurred_on")
                else timezone.localdate(charge.created_at)
            )
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError(f"Buchungsdatum für {charge.booking_reference} prüfen.") from exc
        original = f"charge:{charge.pk}"
        entries = [(original, day, initial, 1, "")]
        active = True
        state = initial
        kiosk_deleted_at = None
        self_cancel_id = f"kiosk-cancel:{charge.pk}"
        active_since = charge.created_at
        timeline: list[BookingAuditLog | KioskActionAuditLog] = [*events, *_kiosk_deletions(charge, events)]
        for event in sorted(timeline, key=lambda item: (item.created_at, item.pk)):
            if isinstance(event, KioskActionAuditLog):
                if not active:
                    raise ValueError(f"Kiosk-Audit für {charge.booking_reference} prüfen.")
                kiosk_deleted_at = _kiosk_deletion_time(charge, event, state)
                entries.append((f"kiosk-audit:{event.pk}", timezone.localdate(kiosk_deleted_at), state, -1, "Storno "))
                active = False
                continue
            day = timezone.localdate(event.created_at)
            prefix = f"booking-audit:{event.pk}"
            if event.action not in BookingAuditLog.Action.values:
                raise ValueError(f"Buchungs-Audit für {charge.booking_reference} prüfen.")
            if event.action != BookingAuditLog.Action.RESTORED:
                if not active or not _same_charge_state(event.before, state):
                    raise ValueError(f"Buchungs-Audit für {charge.booking_reference} prüfen.")
                entries.append((prefix + ":reverse", day, state, -1, "Storno "))
                active = False
            elif active and isinstance(event.before, dict) and "deleted_at" in event.before:
                # Self-service quick cancellations have no partner audit. The admin restore
                # snapshot preserves their timestamp so replay can record the missing reversal.
                error = f"Buchungs-Audit für {charge.booking_reference} prüfen."
                try:
                    deleted_at = datetime.fromisoformat(event.before["deleted_at"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(error) from exc
                state_before_delete = {key: value for key, value in event.before.items() if key != "deleted_at"}
                if (
                    timezone.is_naive(deleted_at)
                    or not active_since <= deleted_at <= event.created_at
                    or not _same_charge_state(state_before_delete, state)
                    or (not charge.meal_signups.all() and charge.kiosk_booked_by_id != charge.participant_id)
                    or not _supported_kiosk_charge(charge, deleted_at, historical=True)
                ):
                    raise ValueError(error)
                entries.append((self_cancel_id, timezone.localdate(deleted_at), state, -1, "Storno "))
                # Keep an already exported cancellation ID stable after restoration.
                self_cancel_id = f"kiosk-cancel:{charge.pk}:after:{event.pk}"
                active = False
            if event.action != BookingAuditLog.Action.DELETED:
                if active or not isinstance(event.after, dict) or not event.after:
                    raise ValueError(f"Buchungs-Audit für {charge.booking_reference} prüfen.")
                kiosk_deleted_at = None
                active_since = event.created_at
                state = _next_charge_state(event, state)
                entries.append((prefix + ":apply", day, state, 1, "Korrektur "))
                active = True
        if kiosk_deleted_at is not None and (kiosk_deleted_at != charge.deleted_at or charge.deleted_by_id is not None):
            raise ValueError(f"Kiosk-Audit für {charge.booking_reference} prüfen.")
        # A self-service cancellation intentionally has no partner audit.
        if (
            active
            and charge.deleted_at is not None
            and charge.deleted_by_id is None
            and charge.kiosk_booked_by_id == charge.participant_id
            and _supported_kiosk_charge(charge, charge.deleted_at)
        ):
            entries.append((self_cancel_id, timezone.localdate(charge.deleted_at), state, -1, "Storno "))
            active = False
        if active != (charge.deleted_at is None) or not _same_charge_state(state, current):
            raise ValueError(f"Buchungs-Audit für {charge.booking_reference} unvollständig.")
        for key, day, snapshot, sign, prefix in entries:
            label = _finance_charge_label(charge, snapshot, current)
            try:
                line = build_settlement_line(
                    label=label,
                    quantity=Decimal(snapshot["quantity"]),
                    unit_price=Decimal(snapshot["unit_price"]),
                    source=original,
                    subsidy_rate=Decimal(snapshot["foerdersatz"]),
                    participant=charge.participant,
                    family_member=charge.family_member,
                )
                category = "charge:" + snapshot["kind"]
            except (TypeError, KeyError, InvalidOperation, ValueError) as exc:
                raise ValueError(f"Buchungs-Audit für {charge.booking_reference} prüfen.") from exc
            if line.total:
                rows.append(
                    FinanceExportRow(
                        key,
                        "income",
                        day,
                        prefix + line.label,
                        sign * line.total,
                        "EUR",
                        charge.booking_reference,
                        original if prefix else None,
                        category=category,
                    )
                )

    # The settlement rounds per drink/price/subsidy group. Cumulative differences
    # preserve the same cent total when a group spans several export periods.
    groups: dict[tuple[Any, ...], tuple[int, Decimal]] = {}
    drinks = (
        DrinkEntry.objects.filter(participant__camp=camp)
        .select_related("participant__camp", "participant__tariff_group")
        .order_by("booked_at", "pk")
    )
    for entry in drinks:
        group = (entry.participant_id, entry.drink, entry.unit_price, entry.foerdersatz)
        quantity, previous = groups.get(group, (0, Decimal("0")))
        quantity += entry.quantity
        line = build_settlement_line(
            label=entry.get_drink_display(),
            quantity=Decimal(quantity),
            unit_price=entry.unit_price,
            source=f"drink:{entry.drink}",
            subsidy_rate=entry.foerdersatz,
            participant=entry.participant,
        )
        groups[group] = quantity, line.total
        if line.total != previous:
            rows.append(
                FinanceExportRow(
                    f"drink:{entry.pk}",
                    "income",
                    timezone.localdate(entry.booked_at),
                    line.label,
                    line.total - previous,
                    "EUR",
                    f"D#{entry.pk:05d}",
                    category=line.source,
                )
            )
    return rows


def _payment_state(payment: Payment, snapshot: object, error: str) -> tuple[Decimal, date, str]:
    """Decode only the immutable financial values needed by the export."""
    try:
        if not isinstance(snapshot, dict):
            raise ValueError
        if "payment_reference" in snapshot and snapshot["payment_reference"] != payment.payment_reference:
            raise ValueError
        if not isinstance(snapshot["amount"], str) or not isinstance(snapshot["paid_on"], str):
            raise ValueError
        amount = Decimal(snapshot["amount"])
        if (
            not amount.is_finite()
            or not 0 <= amount <= Decimal("99999999.99")
            or snapshot["amount"] != str(_money(amount))
        ):
            raise ValueError
        paid_on = date.fromisoformat(snapshot["paid_on"])
        if snapshot["paid_on"] != paid_on.isoformat():
            raise ValueError
        method = snapshot["method"]
        if not isinstance(method, str) or len(method) > 80:
            raise ValueError
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise ValueError(error) from exc
    return amount, paid_on, method


def _payment_rows(camp: Camp) -> list[FinanceExportRow]:
    """Replay immutable payment changes, keeping the original receipt and signed corrections."""
    rows: list[FinanceExportRow] = []
    # Historical ownership must agree with the camp being exported, including
    # a payment moved away from this camp. Never silently omit the old ledger.
    ownership_error = "Zahlungs-Audit K#{:05d}: Lagerübergreifende Zuordnung prüfen und Zahlung manuell abstimmen."
    ownership_scope = Q(participant__camp=camp) | Q(before__camp_id=str(camp.pk)) | Q(after__camp_id=str(camp.pk))
    ownership_conflict = (
        PaymentAuditLog.objects.filter(
            (ownership_scope & ~Q(payment__participant__camp=camp))
            | (Q(payment__participant__camp=camp) & ~Q(participant__camp=camp))
        )
        .order_by("pk")
        .values_list("pk", flat=True)
        .first()
    )
    if ownership_conflict is not None:
        raise ValueError(ownership_error.format(ownership_conflict))
    payments = Payment.objects.filter(participant__camp=camp).prefetch_related("audit_logs").order_by("paid_on", "pk")
    for payment in payments:
        error = f"Zahlungs-Audit {payment.payment_reference} prüfen. Betrag, Buchungstag oder Zahlungsart ungültig."
        events = sorted(payment.audit_logs.all(), key=lambda event: (event.created_at, event.pk))
        current = _payment_state(payment, payment_audit_snapshot(payment), error)
        state = _payment_state(payment, events[0].before, error) if events else current
        amount, paid_on, method = state
        original = f"payment:{payment.pk}"
        rows.append(
            FinanceExportRow(
                original,
                "payment",
                paid_on,
                "Zahlung",
                amount,
                "EUR",
                payment.payment_reference,
                str(payment.pk),
                category=method,
            )
        )
        active = True

        def correction(
            event: PaymentAuditLog,
            values: tuple[Decimal, date, str],
            sign: int,
            label: str,
            related_id: str,
            suffix: str = "",
        ) -> None:
            rows.append(
                FinanceExportRow(
                    f"payment-audit:{event.pk}{suffix}",
                    "correction",
                    timezone.localdate(event.created_at),
                    label,
                    sign * values[0],
                    "EUR",
                    f"K#{event.pk:05d}",
                    related_id,
                    category=values[2],
                )
            )

        for event in events:
            if event.action not in PaymentAuditLog.Action.values:
                raise ValueError(error)
            if event.action == PaymentAuditLog.Action.UPDATED:
                # The new format contains explicit ownership on each side.
                # This also catches a transfer out and back, where the final
                # participant's current camp alone would conceal the move.
                if (
                    not isinstance(event.before, dict)
                    or not isinstance(event.after, dict)
                    or event.before.get("participant_id") != str(event.participant_id)
                    or any(
                        snapshot.get("camp_id") != str(camp.pk)
                        or not isinstance(snapshot.get("participant_id"), str)
                        or not snapshot["participant_id"].isdecimal()
                        for snapshot in (event.before, event.after)
                    )
                ):
                    raise ValueError(ownership_error.format(event.pk))
                before = _payment_state(payment, event.before, error)
                after = _payment_state(payment, event.after, error)
                if not active or before != state:
                    raise ValueError(error)
                if before != after:
                    correction(event, before, -1, "Zahlung korrigiert (Storno)", original, ":reverse")
                    correction(event, after, 1, "Zahlung korrigiert", original, ":apply")
                state = after
            elif event.action == PaymentAuditLog.Action.DELETED:
                if not active or _payment_state(payment, event.before, error) != state:
                    raise ValueError(error)
                correction(event, state, -1, "Zahlung gelöscht", original)
                active = False
            else:
                if active:
                    raise ValueError(error)
                state = _payment_state(payment, event.after, error)
                correction(event, state, 1, "Zahlung wiederhergestellt", original)
                active = True
        if active != (payment.deleted_at is None) or state != current:
            raise ValueError(f"Zahlungs-Audit {payment.payment_reference} unvollständig. Zahlungshistorie prüfen.")
    return rows


def build_finance_export_data(*, camp: Camp, period_start: date, period_end: date) -> FinanceExportData:
    """Build deterministic camp and period scoped booking and cash movements.

    Current settlement lines are included using the app's existing calculation
    rules. Lines without a source date, including generated default and family
    charges, use ``camp.ends_on`` as an explicit current-state reporting date.
    No participant names, contact details, payment notes, or receipt URLs are
    exported. Audited payments retain the original dated source row and
    signed corrections at each immutable edit, deletion and restoration date.

    Raises:
        ValueError: If period bounds are invalid or a generated settlement line
            has no effective date because the camp has no end date.
    """
    if not isinstance(period_start, date) or not isinstance(period_end, date):
        raise ValueError("Der Exportzeitraum benötigt gültige Datumswerte.")
    if period_start > period_end:
        raise ValueError("Der Exportzeitraum beginnt nach seinem Enddatum.")
    if camp.pk is None:
        raise ValueError("Für einen nicht gespeicherten Lagerdatensatz ist kein Export möglich.")

    if PaymentAuditLog.objects.filter(participant__camp=camp, payment__isnull=True).exists():
        raise ValueError("Zahlungs-Audit ohne zugehörige Zahlung. Bitte die Daten prüfen.")
    if BookingAuditLog.objects.filter(participant__camp=camp, charge__isnull=True).exists():
        raise ValueError("Buchungs-Audit ohne zugehörige Buchung. Bitte die Daten prüfen.")
    rows: list[FinanceExportRow] = []
    approved_expenses = {
        expense.pk: expense
        for expense in Expense.objects.filter(camp=camp, status=Expense.Status.APPROVED).order_by("pk")
    }
    allocations = ExpenseAllocation.objects.filter(expense_id__in=approved_expenses, participant__camp=camp)
    for allocation in allocations:
        expense = approved_expenses[allocation.expense_id]
        day = expense.paid_on or timezone.localdate(expense.approved_at or expense.created_at)
        if period_start <= day <= period_end and allocation.amount:
            rows.append(
                FinanceExportRow(
                    f"allocation:{allocation.pk}",
                    "income",
                    day,
                    "Umlage " + expense.description,
                    allocation.amount,
                    "EUR",
                    f"U#{allocation.pk:05d}",
                    f"expense:{expense.pk}",
                    expense.cost_center,
                    "expense_allocation",
                )
            )
    for settlement in calculate_camp_settlements(camp):
        for line in settlement.lines:
            # Only automatic fees have no source document. The other lines are
            # expanded separately to preserve individual dates and corrections.
            if not line.is_automatic or not line.total:
                continue
            day = _row_date(line.occurred_on, fallback=camp.ends_on, label=line.source)
            if not period_start <= day <= period_end:
                continue
            category = line.source
            if category.startswith("price_rule:family:"):
                category = "price_rule:" + category.split(":")[2]
            key = f"income:{settlement.participant.pk}:{line.source}"
            rows.append(
                FinanceExportRow(
                    key,
                    "income",
                    day,
                    line.label,
                    line.total,
                    "EUR",
                    key,
                    f"participant:{settlement.participant.pk}",
                    category=category,
                )
            )

    rows.extend(row for row in _document_rows(camp) if period_start <= row.date <= period_end)

    for expense in approved_expenses.values():
        effective_date = _row_date(
            expense.paid_on,
            fallback=timezone.localdate(expense.approved_at)
            if expense.approved_at
            else timezone.localdate(expense.created_at),
            label=f"Auslage A#{expense.pk:05d}",
        )
        if not _within_period(effective_date, period_start, period_end):
            continue
        rows.append(
            FinanceExportRow(
                id=f"expense:{expense.pk}",
                kind="expense",
                date=effective_date,
                description=expense.description,
                amount=-_money(expense.amount),
                currency=FINANCE_EXPORT_CURRENCY,
                reference=f"A#{expense.pk:05d}",
                related_id=str(expense.pk),
                cost_center=expense.cost_center,
                category=expense.category,
            )
        )

    rows.extend(row for row in _payment_rows(camp) if period_start <= row.date <= period_end)

    payouts = CreditPayout.objects.filter(participant__camp=camp).order_by("created_at", "pk")
    for payout in payouts:
        effective_date = timezone.localdate(payout.created_at)
        if not _within_period(effective_date, period_start, period_end):
            continue
        rows.append(
            FinanceExportRow(
                id=f"payout:{payout.pk}",
                kind="payout",
                date=effective_date,
                description="Guthaben ausgezahlt",
                amount=-_money(payout.amount),
                currency=FINANCE_EXPORT_CURRENCY,
                reference=payout.external_reference or f"G#{payout.pk:05d}",
                related_id=str(payout.pk),
                category=payout.method,
            )
        )

    rows.sort(key=lambda row: (row.date, row.kind, row.id))
    totals_by_kind: dict[str, Decimal] = defaultdict(Decimal)
    for row in rows:
        totals_by_kind[row.kind] += row.amount
    totals = {kind: _money(totals_by_kind[kind]) for kind in sorted(totals_by_kind)}
    totals["net_cash"] = _money(totals_by_kind["payment"] + totals_by_kind["payout"] + totals_by_kind["correction"])
    return FinanceExportData(
        schema_version=FINANCE_EXPORT_SCHEMA_VERSION,
        currency=FINANCE_EXPORT_CURRENCY,
        camp_id=camp.pk,
        period_start=period_start,
        period_end=period_end,
        rows=tuple(rows),
        totals=totals,
    )


def finance_workbook_bytes(data: FinanceExportData) -> bytes:
    """Render canonical export data as a deterministic, formula-safe XLSX."""
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summen"
    summary.column_dimensions["A"].width = 32
    summary.column_dimensions["B"].width = 20
    summary.column_dimensions["C"].width = 14
    summary.append(["CampTower Finanzexport", ""])
    summary.append(["Schema", safe_spreadsheet_cell(data.schema_version)])
    summary.append(["Lager-ID", data.camp_id])
    summary.append(["Zeitraum von", data.period_start.isoformat()])
    summary.append(["Zeitraum bis", data.period_end.isoformat()])
    summary.append(["Währung", data.currency])
    summary.append(["Art", "Summe", "Währung"])
    labels = {
        "income": "Einnahmen / Forderungen",
        "expense": "Ausgaben",
        "payment": "Zahlungseingänge",
        "payout": "Guthabenauszahlungen",
        "correction": "Korrekturen",
        "net_cash": "Netto-Zahlungsbewegung",
    }
    for kind, amount in data.totals.items():
        summary.append([labels.get(kind, safe_spreadsheet_cell(kind)), amount, data.currency])

        summary.cell(summary.max_row, 2).number_format = "#,##0.00"
    detail = workbook.create_sheet("Buchungen")
    detail.append(
        [
            "ID",
            "Art",
            "Datum",
            "Beschreibung",
            "Betrag",
            "Währung",
            "Belegreferenz",
            "Verknüpft mit",
            "Kostenstelle",
            "Kategorie",
        ]
    )
    for row in data.rows:
        detail.append(
            [
                safe_spreadsheet_cell(row.id),
                safe_spreadsheet_cell(row.kind),
                row.date.isoformat(),
                safe_spreadsheet_cell(row.description),
                row.amount,
                row.currency,
                safe_spreadsheet_cell(row.reference),
                safe_spreadsheet_cell(row.related_id or ""),
                safe_spreadsheet_cell(row.cost_center),
                safe_spreadsheet_cell(row.category),
            ]
        )
        detail.cell(detail.max_row, 5).number_format = "#,##0.00;[Red]-#,##0.00"
    detail.freeze_panes = "A2"
    detail.auto_filter.ref = detail.dimensions
    for column, width in {
        "A": 42,
        "B": 18,
        "C": 14,
        "D": 48,
        "E": 18,
        "F": 12,
        "G": 32,
        "H": 38,
        "I": 28,
        "J": 26,
    }.items():
        detail.column_dimensions[column].width = width
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
