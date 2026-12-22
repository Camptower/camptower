"""Scale small, server-rendered charts without scripts or inline style attributes."""

from decimal import Decimal
from typing import Any

from django import template

from .billing_format import money_eur

register = template.Library()


@register.filter
def chart_money(value: Decimal) -> str:
    """Keep cents when meaningful and attach the currency to its value."""
    return money_eur(value).replace(",00 €", " €").replace(" €", "\N{NO-BREAK SPACE}€")


@register.simple_tag
def plot(series: list[dict[str, Any]], field: str, second: str = "") -> list[dict[str, Any]]:
    """One equally spaced column per date, with a common zero baseline."""
    if not series:
        return []
    maximum = max((max(entry[field], entry.get(second, 0)) for entry in series), default=0) or 1
    columns = []
    for index, entry in enumerate(series):
        height = round(entry[field] * 100 / maximum)
        columns.append(
            {
                **entry,
                "x": round((index + 0.5) * 1000 / len(series)),
                "y": 100 - height,
                "height": height,
                "other_height": round(entry.get(second, 0) * 100 / maximum),
            }
        )
    return columns
