from datetime import timedelta
from ipaddress import ip_address
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import CampKioskAccess, CampKioskRegistrationAttempt

KIOSK_PIN_FINGERPRINT_SESSION_KEY = "kiosk_pin_fingerprint"


def kiosk_pin_fingerprint(pin_hash: str) -> str:
    """Return a non-reversible, stable fingerprint for a stored personal PIN hash."""
    return salted_hmac("billing.kiosk-pin-session.v1", pin_hash, algorithm="sha256").hexdigest()


def kiosk_client_address(request: HttpRequest) -> str:
    """Resolve one client address across an explicitly trusted reverse proxy."""
    remote_address = request.META.get("REMOTE_ADDR", "")
    if not isinstance(remote_address, str):
        remote_address = ""
    if remote_address not in settings.KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES:
        return remote_address

    forwarded_address = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if not isinstance(forwarded_address, str):
        return remote_address
    try:
        return ip_address(forwarded_address.strip()).compressed
    except ValueError:
        # A trusted proxy must overwrite X-Forwarded-For with exactly one IP.
        return remote_address


def kiosk_client_key(request: HttpRequest) -> str:
    """Hash the resolved client address without retaining network data."""
    return salted_hmac(
        "billing.kiosk-access.client.v1",
        kiosk_client_address(request),
        algorithm="sha256",
    ).hexdigest()


def _kiosk_personal_pin_attempt_keys(client_key: str, target_token: str) -> tuple[str, str]:
    """Return opaque source and source-target rate-limit keys."""
    source_digest = salted_hmac(
        "billing.kiosk-personal-pin-source.v1",
        client_key,
        algorithm="sha256",
    ).hexdigest()
    target_digest = salted_hmac(
        "billing.kiosk-personal-pin-target.v1",
        f"{client_key}:{target_token}",
        algorithm="sha256",
    ).hexdigest()
    return f"kiosk-pin-source:{source_digest}", f"kiosk-pin-target:{target_digest}"


def _recent_attempts(values: Any, *, cutoff: float) -> list[float]:
    """Return well-formed timestamps inside the configured sliding window."""
    if not isinstance(values, list):
        return []
    return [
        float(value)
        for value in values
        if isinstance(value, (int, float)) and not isinstance(value, bool) and float(value) >= cutoff
    ]


def _personal_pin_limits(client_key: str, target_token: str, grant_key: str) -> dict[str, int]:
    """Keep the network limits independent of the optional signed camp grant."""
    limits = {}
    for source in (client_key, f"grant:{grant_key}") if grant_key else (client_key,):
        source_key, target_key = _kiosk_personal_pin_attempt_keys(source, target_token)
        limits[source_key] = settings.KIOSK_PERSONAL_PIN_SOURCE_MAX_ATTEMPTS
        limits[target_key] = settings.KIOSK_PERSONAL_PIN_TARGET_MAX_ATTEMPTS
    return limits


def reserve_kiosk_personal_pin_attempt(client_key: str, target_token: str, *, grant_key: str = "") -> float | None:
    """Reserve one source-bound PIN attempt, returning its marker when allowed."""
    from .models import LoginAttempt

    now = timezone.now()
    window_seconds = settings.KIOSK_PERSONAL_PIN_ATTEMPT_WINDOW
    cutoff = now.timestamp() - window_seconds
    limits = _personal_pin_limits(client_key, target_token, grant_key)
    LoginAttempt.objects.filter(
        client_key__startswith="kiosk-pin-",
        updated_at__lt=now - timedelta(seconds=window_seconds),
    ).delete()

    with transaction.atomic():
        # Use the same lock order as release. A concurrent success
        # can remove an empty row, so lock during the lookup itself.
        reservations = []
        for key, limit in sorted(limits.items()):
            attempt, _ = LoginAttempt.objects.select_for_update().get_or_create(client_key=key)
            recent = _recent_attempts(attempt.failure_timestamps, cutoff=cutoff)
            if len(recent) >= limit:
                # Discard any empty rows created before finding a full bucket.
                transaction.set_rollback(True)
                return None
            reservations.append((attempt, recent))

        marker = now.timestamp()
        for attempt, recent in reservations:
            attempt.failure_timestamps = [*recent, marker]
            attempt.save(update_fields=["failure_timestamps", "updated_at"])
        return marker


def release_kiosk_personal_pin_attempt(
    client_key: str, target_token: str, marker: float, *, grant_key: str = ""
) -> None:
    """Remove one successful PIN attempt from source and source-target buckets."""

    limits = _personal_pin_limits(client_key, target_token, grant_key)
    cutoff = timezone.now().timestamp() - settings.KIOSK_PERSONAL_PIN_ATTEMPT_WINDOW
    with transaction.atomic():
        for attempt in _locked_login_attempts(list(limits), create_missing=False):
            recent_attempts = _recent_attempts(attempt.failure_timestamps, cutoff=cutoff)
            if marker in recent_attempts:
                recent_attempts.remove(marker)
            if recent_attempts:
                attempt.failure_timestamps = recent_attempts
                attempt.save(update_fields=["failure_timestamps", "updated_at"])
            else:
                attempt.delete()


def consume_kiosk_registration_attempt(request: HttpRequest, access: CampKioskAccess) -> bool:
    """Consume one persistent self-registration attempt for a camp and client.

    Returns:
        ``True`` when the request is inside the configured limit, otherwise
        ``False`` without recording another attempt.
    """
    now = timezone.now()
    window_seconds = settings.KIOSK_REGISTRATION_ATTEMPT_WINDOW
    cutoff = now.timestamp() - window_seconds
    CampKioskRegistrationAttempt.objects.filter(updated_at__lt=now - timedelta(seconds=window_seconds)).delete()

    with transaction.atomic():
        attempt_state, _created = CampKioskRegistrationAttempt.objects.select_for_update().get_or_create(
            access=access,
            client_key=kiosk_client_key(request),
        )
        recent_attempts = _recent_attempts(attempt_state.attempt_timestamps, cutoff=cutoff)
        if len(recent_attempts) >= settings.KIOSK_REGISTRATION_MAX_ATTEMPTS:
            return False

        recent_attempts.append(now.timestamp())
        attempt_state.attempt_timestamps = recent_attempts
        attempt_state.save(update_fields=["attempt_timestamps", "updated_at"])
        return True


def login_user_key(username: str) -> str:
    """Hash a normalized username without retaining PII in rate-limit records."""
    normalized = username.strip().lower()
    if not normalized:
        return ""
    return salted_hmac(
        "billing.login-rate-limit.username.v1",
        normalized,
        algorithm="sha256",
    ).hexdigest()


def check_login_rate_limit(request: HttpRequest, username: str = "") -> bool:
    """Return True if the client source is allowed to attempt a login.

    ``username`` remains part of the public helper contract because callers also
    record identity-level failure signals, but those attacker-controlled signals
    must not prevent a clean source from presenting valid credentials.
    """
    from .models import LoginAttempt

    now = timezone.now()
    cutoff = now.timestamp() - 300  # 5 minutes window
    ip_key = f"ip:{kiosk_client_key(request)}"

    ip_attempt = LoginAttempt.objects.filter(client_key=ip_key).first()
    if ip_attempt:
        recent_ip_failures = _recent_attempts(ip_attempt.failure_timestamps, cutoff=cutoff)
        if len(recent_ip_failures) >= 5:
            return False

    return True


def consume_login_failure(request: HttpRequest, username: str = "") -> None:
    """Record a failed login attempt for the client IP and targeted username."""
    from .models import LoginAttempt

    now = timezone.now()
    cutoff = now.timestamp() - 300
    LoginAttempt.objects.filter(updated_at__lt=now - timedelta(seconds=300)).delete()

    keys_to_update = [f"ip:{kiosk_client_key(request)}"]
    if username:
        user_key_hash = login_user_key(username)
        if user_key_hash:
            keys_to_update.append(f"user:{user_key_hash}")

    with transaction.atomic():
        for attempt_state in _locked_login_attempts(keys_to_update):
            recent_failures = _recent_attempts(attempt_state.failure_timestamps, cutoff=cutoff)
            recent_failures.append(now.timestamp())
            attempt_state.failure_timestamps = recent_failures
            attempt_state.save(update_fields=["failure_timestamps", "updated_at"])


def is_login_locked_out(username: str) -> bool:
    """Return True if the specified username is currently locked out by rate limiting."""
    from .models import LoginAttempt

    if not username:
        return False
    user_key_hash = login_user_key(username)
    if not user_key_hash:
        return False
    user_key = f"user:{user_key_hash}"
    user_attempt = LoginAttempt.objects.filter(client_key=user_key).first()
    if user_attempt:
        cutoff = timezone.now().timestamp() - 300
        recent_failures = _recent_attempts(user_attempt.failure_timestamps, cutoff=cutoff)
        return len(recent_failures) >= 5
    return False


def clear_login_rate_limit(
    username: str = "",
    request: HttpRequest | None = None,
    *,
    additional_usernames: tuple[str, ...] = (),
) -> None:
    """Clear failed login rate-limit records for one or more identities and an optional request IP."""
    keys_to_clear = []
    for identity in (username, *additional_usernames):
        user_key_hash = login_user_key(identity)
        if user_key_hash:
            keys_to_clear.append(f"user:{user_key_hash}")

    if request:
        keys_to_clear.append(f"ip:{kiosk_client_key(request)}")
    with transaction.atomic():
        for attempt_state in _locked_login_attempts(keys_to_clear, create_missing=False):
            attempt_state.failure_timestamps = []
            attempt_state.save(update_fields=["failure_timestamps", "updated_at"])


def _locked_login_attempts(keys: list[str], *, create_missing: bool = True):
    """Create and lock distinct LoginAttempt rows in deterministic key order."""
    from .models import LoginAttempt

    attempts = []
    for key in sorted(set(keys)):
        if create_missing:
            LoginAttempt.objects.get_or_create(client_key=key)
        attempt = LoginAttempt.objects.select_for_update().filter(client_key=key).first()
        if attempt is not None:
            attempts.append(attempt)
    return attempts
