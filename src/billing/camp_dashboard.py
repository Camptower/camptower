"""Read-only summaries for the camp administration dashboard."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .feature_controls import feature_states
from .models import Camp, Charge, Expense, MealSignup, Participant, ParticipantFamilyMember, Shift

ENROLLED_STATUSES = (
    Participant.Status.REGISTERED,
    Participant.Status.ACTIVE,
    Participant.Status.SETTLED,
)


def _phase(camp: Camp, today: date) -> dict[str, Any]:
    """Return the phase and inclusive day progress, leaving unknown dates explicit."""
    if camp.starts_on is None or camp.ends_on is None or camp.ends_on < camp.starts_on:
        return {"key": "unknown", "date": today, "days_until": None, "day_number": None, "total_days": None}
    if today < camp.starts_on:
        key = "pre"
        day_number = None
        days_until = (camp.starts_on - today).days
    elif today > camp.ends_on:
        key = "post"
        day_number = (camp.ends_on - camp.starts_on).days + 1
        days_until = None
    else:
        key = "live"
        day_number = (today - camp.starts_on).days + 1
        days_until = 0
    return {
        "key": key,
        "date": today,
        "days_until": days_until,
        "day_number": day_number,
        "total_days": (camp.ends_on - camp.starts_on).days + 1,
    }


def _date_range(start: date, count: int, end: date | None = None) -> list[date]:
    dates = [start + timedelta(days=offset) for offset in range(count)]
    return [day for day in dates if end is None or day <= end]


def _consent_counts(requirements: list[list[Any]]) -> dict[str, int | None] | None:
    """Count only required, currently published obligations; optional documents never alter completion."""
    required = [
        item for group in requirements for item in group if item.definition.required and item.status != "not_required"
    ]
    if not required:
        return None
    complete = sum(item.status == "approved" for item in required)
    return {
        "required_count": len(required),
        "complete_count": complete,
        "missing_count": len(required) - complete,
        "percent": complete * 100 // len(required),
    }


def _shift_data(camp: Camp, today: date, enabled: bool) -> dict[str, Any] | None:
    if not enabled:
        return None
    dates = _date_range(today, 7, camp.ends_on)
    if camp.starts_on is not None:
        dates = [day for day in dates if day >= camp.starts_on]
    all_remaining = Shift.objects.filter(camp=camp, date__gte=today)
    if camp.ends_on is not None:
        all_remaining = all_remaining.filter(date__lte=camp.ends_on)
    if camp.starts_on is not None:
        all_remaining = all_remaining.filter(date__gte=camp.starts_on)
    totals_rows = all_remaining.annotate(staffed_count=Count("assignments", distinct=True)).values(
        "date", "required_slots", "staffed_count"
    )
    by_day = {day: {"staffed": 0, "open": 0} for day in dates}
    totals = {"staffed": 0, "open": 0}
    for row in totals_rows:
        filled = row["staffed_count"]
        vacant = max(row["required_slots"] - filled, 0)
        totals["staffed"] += filled
        totals["open"] += vacant
        if row["date"] in by_day:
            by_day[row["date"]]["staffed"] += filled
            by_day[row["date"]]["open"] += vacant
    series = []
    for day, slots in by_day.items():
        staffed = slots["staffed"]
        needed = staffed + slots["open"]
        series.append(
            {
                "date": day,
                "staffed": staffed,
                "open": slots["open"],
                "staffed_percent": staffed * 100 // needed if needed else None,
            }
        )
    empty = {"staffed": 0, "open": 0}
    today_row = next((row for row in series if row["date"] == today), None)
    tomorrow = today + timedelta(days=1)
    tomorrow_row = next((row for row in series if row["date"] == tomorrow), None)
    return {
        "series": series,
        "totals": totals,
        "today": {key: today_row[key] for key in empty} if today_row else empty.copy(),
        "tomorrow": {key: tomorrow_row[key] for key in empty} if tomorrow_row else empty.copy(),
    }


def _meal_data(camp: Camp, phase: str, today: date, enabled: bool) -> dict[str, Any] | None:
    if not enabled or camp.starts_on is None or camp.ends_on is None:
        return None
    if phase == "pre":
        dates = _date_range(camp.starts_on, 3, camp.ends_on)
    elif phase == "live":
        tomorrow = today + timedelta(days=1)
        dates = [tomorrow] if camp.starts_on <= tomorrow <= camp.ends_on else []
    else:
        dates = []
    counts = {
        (row["meal_date"], row["meal"]): row["total"]
        for row in MealSignup.objects.filter(
            participant__camp=camp,
            meal_date__in=dates,
            status=MealSignup.Status.ACTIVE,
        )
        .values("meal_date", "meal")
        .annotate(total=Count("pk"))
    }
    return {
        "series": [
            {
                "date": day,
                "breakfast_count": counts.get((day, MealSignup.Meal.BREAKFAST), 0),
                "dinner_count": counts.get((day, MealSignup.Meal.DINNER), 0),
            }
            for day in dates
        ]
    }


def _kiosk_sales(camp: Camp, phase: str, today: date, features: dict[str, bool]) -> dict[str, Any] | None:
    if phase not in {"live", "post"} or not (features["drinks"] or features["meals"]):
        return None
    if phase == "post":
        if camp.ends_on is None:
            return None
        period_end = camp.ends_on
        period_start = period_end - timedelta(days=6)
        if camp.starts_on is not None:
            period_start = max(period_start, camp.starts_on)
    else:
        period_end = today
        period_start = today - timedelta(days=6)
        if camp.starts_on is not None:
            period_start = max(period_start, camp.starts_on)
    dates = _date_range(period_start, (period_end - period_start).days + 1, period_end)
    sale_kinds = []
    if features["drinks"]:
        sale_kinds.append(Charge.Kind.DRINK)
    if features["meals"]:
        sale_kinds.append(Charge.Kind.FOOD)
    sales = Charge.objects.filter(
        participant__camp=camp,
        kiosk_booked_by__isnull=False,
        deleted_at__isnull=True,
        kind__in=sale_kinds,
        occurred_on__range=(period_start, period_end),
    ).annotate(sale_amount=ExpressionWrapper(F("quantity") * F("unit_price"), output_field=DecimalField()))
    totals: dict[date, dict[str, Any]] = {day: {"count": 0, "amount": Decimal("0.00")} for day in dates}
    for row in sales.values("occurred_on").annotate(count=Count("pk"), amount=Sum("sale_amount")):
        day = row["occurred_on"]
        if day is not None:
            totals[day] = {"count": row["count"], "amount": row["amount"] or Decimal("0.00")}
    series = [{"date": day, **totals[day]} for day in dates]
    return {
        "period_start": period_start,
        "period_end": period_end,
        "count": sum(row["count"] for row in series),
        "amount": sum((row["amount"] for row in series), Decimal("0.00")),
        "series": series,
    }


def dashboard_data(camp: Camp, *, is_admin: bool) -> dict[str, Any]:
    """Build template-ready read-only camp dashboard metrics from current records.

    Disabled features and consent data unavailable to non-admins are represented by
    ``None``. Empty enabled metrics remain explicit zeroes or empty dated series.
    Kiosk sales include only non-deleted drink and food charges recorded as kiosk
    bookings, excluding donations and administrative/manual charges.
    """
    today = timezone.localdate()
    phase = _phase(camp, today)
    participants = Participant.objects.filter(camp=camp, status__in=ENROLLED_STATUSES)
    participants = participants.filter(archived_at__isnull=True)
    registration_dates = _date_range(today - timedelta(days=6), 7) if phase["key"] == "pre" else []
    registration_counts = {
        row["created_day"]: row["count"]
        for row in participants.filter(created_at__date__in=registration_dates)
        .values(created_day=TruncDate("created_at"))
        .annotate(count=Count("pk"))
    }
    features = feature_states(camp)
    expenses = (
        Expense.objects.filter(camp=camp, status=Expense.Status.PENDING).aggregate(
            pending_count=Count("pk"), pending_amount=Sum("amount")
        )
        if features["expenses"]
        else None
    )
    result: dict[str, Any] = {
        "phase": phase,
        "features": features,
        "participants": {
            "count": participants.count(),
            "registrations_7d": sum(registration_counts.values()),
            "registration_series": [
                {"date": day, "count": registration_counts.get(day, 0)} for day in registration_dates
            ],
        },
        "expenses": (
            {
                "pending_count": expenses["pending_count"],
                "pending_amount": expenses["pending_amount"] or Decimal("0.00"),
            }
            if expenses is not None
            else None
        ),
        "shifts": _shift_data(camp, today, features["shifts"] and phase["key"] in {"live", "unknown"}),
        "meals": _meal_data(camp, phase["key"], today, features["meals"]),
        "kiosk_sales": _kiosk_sales(camp, phase["key"], today, features),
        "consent": None,
    }
    if phase["key"] == "pre" and is_admin and features["consent"]:
        from .consent_requirements import get_consent_requirements_for_subjects

        subjects: list[Participant | ParticipantFamilyMember] = list(participants.select_related("camp"))
        subjects.extend(
            ParticipantFamilyMember.objects.filter(guardian__in=participants, is_active=True).select_related(
                "guardian__camp"
            )
        )
        requirements = get_consent_requirements_for_subjects(subjects)
        result["consent"] = _consent_counts(requirements)
    return result
