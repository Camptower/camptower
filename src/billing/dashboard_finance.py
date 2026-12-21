"""Read-only camp dashboard figures from the same statements as the account list."""

from decimal import Decimal
from typing import TypedDict

from .services import SettlementResult


class DashboardFinances(TypedDict):
    due: Decimal
    covered: Decimal
    open: Decimal
    open_count: int
    credit: Decimal
    percent: int


def dashboard_finances(statements: list[SettlementResult]) -> DashboardFinances:
    """Never use one person's credit to reduce someone else's outstanding balance."""
    zero = Decimal("0")
    debts = [result.balance for result in statements if result.balance > zero]
    credits = [-result.balance for result in statements if result.balance < zero]
    due = sum((result.total_due for result in statements), zero)
    outstanding = sum(debts, zero)
    covered = max(zero, due - outstanding)
    return {
        "due": due,
        "covered": covered,
        "open": outstanding,
        "open_count": len(debts),
        "credit": sum(credits, zero),
        "percent": int(covered * 100 / due) if due > 0 else 0,
    }
