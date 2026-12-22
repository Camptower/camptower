from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.utils import timezone

from billing.feature_controls import feature_enabled
from billing.models import Charge, Expense, MealSignup, Shift, ShiftAssignment
from tests.factories import CampFactory, ChargeFactory, ExpenseFactory, ParticipantFactory


@pytest.mark.django_db
def test_dashboard_reports_phase_participants_expenses_and_actual_kiosk_sales():
    from billing.camp_dashboard import dashboard_data

    today = timezone.localdate()
    camp = CampFactory(starts_on=today - timedelta(days=3), ends_on=today + timedelta(days=4))
    active = ParticipantFactory(camp=camp, status="active")
    ParticipantFactory(camp=camp, status="registered")
    ParticipantFactory(camp=camp, status="pending_approval")
    ParticipantFactory(camp=camp, status="cancelled")
    ExpenseFactory(participant=active, camp=camp, amount=Decimal("12.50"), status=Expense.Status.PENDING)
    ExpenseFactory(participant=active, camp=camp, amount=Decimal("4.00"), status=Expense.Status.APPROVED)
    ChargeFactory(
        participant=active,
        kind=Charge.Kind.DRINK,
        quantity=Decimal("2.00"),
        unit_price=Decimal("1.25"),
        occurred_on=today,
        kiosk_booked_by=active,
    )
    ChargeFactory(participant=active, occurred_on=today, kiosk_booked_by=None)
    ChargeFactory(participant=active, occurred_on=today - timedelta(days=8), kiosk_booked_by=active)

    data = dashboard_data(camp, is_admin=True)

    assert data["phase"] == {
        "key": "live",
        "date": today,
        "days_until": 0,
        "day_number": 4,
        "total_days": 8,
    }
    assert data["participants"]["count"] == 2
    assert data["expenses"] == {"pending_count": 1, "pending_amount": Decimal("12.50")}
    assert data["kiosk_sales"]["count"] == 1
    assert data["kiosk_sales"]["amount"] == Decimal("2.50")
    assert data["kiosk_sales"]["series"][-1] == {"date": today, "count": 1, "amount": Decimal("2.50")}


@pytest.mark.django_db
def test_dashboard_gates_features_and_builds_real_shift_and_meal_series():
    from billing.camp_dashboard import dashboard_data

    today = timezone.localdate()
    camp = CampFactory(starts_on=today, ends_on=today + timedelta(days=8))
    person = ParticipantFactory(camp=camp)
    shift = Shift.objects.create(camp=camp, name="Aufbau", date=today, required_slots=2)
    ShiftAssignment.objects.create(shift=shift, participant=person)
    MealSignup.objects.create(
        participant=person,
        meal_date=today + timedelta(days=1),
        meal=MealSignup.Meal.BREAKFAST,
        variant=MealSignup.Variant.NORMAL,
    )

    live = dashboard_data(camp, is_admin=True)
    assert live["shifts"]["series"][0] == {"date": today, "staffed": 1, "open": 1, "staffed_percent": 50}
    assert live["shifts"]["today"] == {"staffed": 1, "open": 1}
    assert live["meals"]["series"] == [{"date": today + timedelta(days=1), "breakfast_count": 1, "dinner_count": 0}]

    camp.feature_overrides.create(feature_id="shifts", enabled=False)
    camp.feature_overrides.create(feature_id="meals", enabled=False)
    disabled = dashboard_data(camp, is_admin=False)
    assert disabled["shifts"] is None
    assert disabled["meals"] is None
    assert disabled["consent"] is None
    assert not feature_enabled(camp, "meals")


@pytest.mark.django_db
def test_dashboard_missing_camp_dates_are_unknown_not_zero():
    from billing.camp_dashboard import dashboard_data

    data = dashboard_data(CampFactory(starts_on=None, ends_on=None), is_admin=True)

    assert data["phase"] == {
        "key": "unknown",
        "date": timezone.localdate(),
        "days_until": None,
        "day_number": None,
        "total_days": None,
    }
    assert data["meals"] is None
    assert data["kiosk_sales"] is None


def test_consent_summary_excludes_optional_documents_from_required_completion():
    from billing.camp_dashboard import _consent_counts

    required_approved = SimpleNamespace(definition=SimpleNamespace(required=True), status="approved")
    required_submitted = SimpleNamespace(definition=SimpleNamespace(required=True), status="submitted")
    optional_approved = SimpleNamespace(definition=SimpleNamespace(required=False), status="approved")

    assert _consent_counts([[required_approved, required_submitted, optional_approved]]) == {
        "required_count": 2,
        "complete_count": 1,
        "missing_count": 1,
        "percent": 50,
    }
    assert _consent_counts([[optional_approved]]) is None
