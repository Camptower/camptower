"""Read and append immutable revisions of non-secret runtime allocation limits."""

from __future__ import annotations

from decimal import Decimal, localcontext
from typing import Final

from django.conf import settings
from django.db import transaction

from .models import FirstAdminBootstrapLock, RuntimeLimits

LIMIT_FIELDS: Final = ("consent_bytes", "camp_bytes", "person_bytes", "receipt_count", "pending_count")
SETTING_NAMES: Final = (
    "CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES",
    "EXPENSE_RECEIPT_CAMP_QUOTA_BYTES",
    "EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES",
    "EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT",
    "KIOSK_EXPENSE_PENDING_REQUEST_LIMIT",
)
BYTE_FIELDS: Final = frozenset(LIMIT_FIELDS[:3])
MAX_BYTE_VALUE: Final = 2**63 - 1
MAX_COUNT_VALUE: Final = 2**31 - 1


class StaleLimits(Exception):
    """The submitted revision is no longer the current revision."""


def environment_limits() -> dict[str, int]:
    """Read only allowlisted deployment settings, including Django defaults."""
    return dict(zip(LIMIT_FIELDS, (getattr(settings, name) for name in SETTING_NAMES), strict=True))


def current_limits() -> RuntimeLimits:
    """Return the latest saved revision, or an unsaved environment snapshot."""
    latest = RuntimeLimits.objects.order_by("-pk").first()
    if latest is not None:
        return latest
    return RuntimeLimits(**environment_limits())


def mib_text(size: int) -> str:
    """Render even the largest PostgreSQL bigint without rounding a single byte."""
    with localcontext() as context:
        context.prec = 40
        return format(Decimal(size) / 1048576, "f")


def validated_values(values: dict[str, int]) -> dict[str, int]:
    if not isinstance(values, dict) or set(values) != set(LIMIT_FIELDS):
        raise ValueError("Exactly the supported runtime limit fields are required.")
    validated: dict[str, int] = {}
    for field in LIMIT_FIELDS:
        value = values[field]
        maximum = MAX_BYTE_VALUE if field in BYTE_FIELDS else MAX_COUNT_VALUE
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
            raise ValueError(f"{field} must be a positive integer no greater than {maximum}.")
        validated[field] = value
    return validated


def save_limits(*, values: dict[str, int], actor_id: int | None, source: str, expected_revision: int) -> RuntimeLimits:
    """Append a validated limit revision after serializing and checking its parent.

    Args:
        values: Exact supported limit field mapping.
        actor_id: Optional immutable numeric actor audit identifier.
        source: One of ``setup``, ``admin``, or ``import``.
        expected_revision: Current revision primary key, or zero when no row exists.

    Raises:
        StaleLimits: The currently saved revision differs from ``expected_revision``.
        ValueError: A field, source, actor, or revision is invalid.
    """
    validated = validated_values(values)
    if source not in RuntimeLimits.Source.values:
        raise ValueError("Unsupported runtime limit source.")
    if actor_id is not None and (isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id <= 0):
        raise ValueError("actor_id must be a positive integer or None.")
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0:
        raise ValueError("expected_revision must be a non-negative integer.")

    with transaction.atomic():
        FirstAdminBootstrapLock.objects.get_or_create(pk=1)
        FirstAdminBootstrapLock.objects.select_for_update().get(pk=1)
        latest = RuntimeLimits.objects.order_by("-pk").first()
        if (latest.pk if latest else 0) != expected_revision:
            raise StaleLimits
        return RuntimeLimits.objects.create(**validated, actor_id=actor_id, source=source)
