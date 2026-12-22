from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from django import template
from django.db.models import Q

from billing.feature_controls import feature_enabled
from billing.models import ConsentGuardianContact, ConsentSubmission, Expense
from billing.permissions import is_admin, is_editor, is_huebers, is_meal_manager

register = template.Library()

ZERO = Decimal("0.00")
TWOPLACES = Decimal("0.01")


@register.filter
def money_eur(value: Any) -> str:
    try:
        amount = Decimal(value or ZERO)
    except (InvalidOperation, TypeError, ValueError):
        amount = ZERO

    quantized = amount.quantize(TWOPLACES, rounding=ROUND_HALF_UP)
    formatted = format(quantized, ",.2f").replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} €"


@register.filter
def abs_value(value: Any) -> Decimal:
    try:
        amount = Decimal(value or ZERO)
    except (InvalidOperation, TypeError, ValueError):
        amount = ZERO
    return abs(amount)


@register.filter
def percent(value: Any) -> str:
    try:
        percentage = Decimal(value or 0) * Decimal("100")
    except (InvalidOperation, TypeError, ValueError):
        percentage = ZERO
    formatted = format(percentage.quantize(TWOPLACES, rounding=ROUND_HALF_UP), "f").rstrip("0").rstrip(".")
    return f"{formatted} %"


@register.filter
def can_manage_users(user: Any) -> bool:
    """Return whether a template user may access user management."""
    return is_admin(user)


@register.filter
def can_access_camp_downloads(user: Any) -> bool:
    """Match the editor-required permission of the camp downloads view."""
    return is_editor(user)


@register.filter
def can_manage_meals(user: Any) -> bool:
    """Return whether a template user may access meal overview and cutoff pages."""
    return is_meal_manager(user)


@register.filter
def is_huebers_user(user: Any) -> bool:
    """Return whether a template user has the Huebers-only role."""
    return is_huebers(user)


@register.filter
def kjfp_enabled(camp):
    return feature_enabled(camp, "kjfp")


@register.filter
def consent_enabled(camp):
    """Show operational rules links only for camps with consent enabled."""
    return feature_enabled(camp, "consent")


@register.simple_tag
def pending_camp_expense_count(camp, user, dashboard=None):
    if not is_editor(user):
        return 0
    dashboard_expenses = dashboard.get("expenses") if isinstance(dashboard, dict) else None
    if dashboard_expenses is not None:
        return dashboard_expenses["pending_count"]
    return camp.expenses.filter(status=Expense.Status.PENDING).count()


@register.simple_tag
def pending_camp_review_counts(camp, user):
    """Return metadata-only counts for an enabled, admin-visible camp review."""
    if camp is None or user is None or not is_admin(user) or not feature_enabled(camp, "consent"):
        return None

    from billing.consent_admin import camp_consent_review_submissions

    submissions = (
        camp_consent_review_submissions(camp).filter(is_current=True, status=ConsentSubmission.Status.SUBMITTED).count()
    )
    contacts = ConsentGuardianContact.objects.filter(
        Q(profile__participant__camp=camp) | Q(profile__family_member__guardian__camp=camp),
        status=ConsentGuardianContact.Status.PENDING,
    ).count()
    return {"submissions": submissions, "contacts": contacts, "total": submissions + contacts}
