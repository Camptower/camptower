"""Purpose-bound email address binding for consent submission recipients."""

from __future__ import annotations

import hmac

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.crypto import salted_hmac


def consent_recipient_digest(email: str) -> str:
    """Return a keyed digest of one normalized consent recipient address."""
    normalized = email.strip().casefold()
    try:
        validate_email(normalized)
    except ValidationError as error:
        raise ValueError("Invalid consent recipient address.") from error
    return salted_hmac("billing.consent-submission-guardian-recipient.v1", normalized, algorithm="sha256").hexdigest()


def consent_recipient_matches(email: str, expected_digest: str | None) -> bool:
    """Check an address against a previously captured, purpose-bound digest."""
    if not expected_digest:
        return False
    try:
        candidate = consent_recipient_digest(email)
    except ValueError:
        return False
    return hmac.compare_digest(candidate, expected_digest)
