"""Resolve installation policies without mutating Django settings or caching across worker passes."""

import re
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email

from config.webpush_keys import WebPushKeyError, WebPushKeys, validate_keys

from .models import OperatorPolicy
from .push_endpoints import configured_push_endpoint_policy


def latest(section: str) -> OperatorPolicy | None:
    """Return the latest explicit operator decision for this section only."""
    return OperatorPolicy.objects.filter(section=section).first()


def secure_origin() -> str:
    """Require the externally configured HTTPS origin and secure cookies for WebAuthn."""
    origin = settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN
    host = urlsplit(origin).hostname
    if not (
        origin.startswith("https://")
        and settings.HTTPS_ENABLED
        and settings.CSRF_COOKIE_SECURE
        and settings.SESSION_COOKIE_SECURE
        and host
        and host in settings.ALLOWED_HOSTS
    ):
        return ""
    return origin


def passkey_identity() -> tuple[str, str]:
    """Resolve only the exact external DNS identity. Never accept it from the database."""
    origin = secure_origin()
    host = urlsplit(origin).hostname or ""
    if not origin or settings.PASSKEY_RP_ID not in ("", host) or settings.PASSKEY_ORIGIN not in ("", origin):
        return "", ""
    try:
        from config.settings import canonical_https_host

        canonical_https_host(origin)
    except ImproperlyConfigured:
        return "", ""
    return host, origin


def fingerprint(*values: str) -> str:
    """Bind activation to public deployment attributes across restart and restore."""
    return sha256("\0".join(values).encode()).hexdigest()


@dataclass(frozen=True)
class PasskeyPolicy:
    enabled: bool
    rp_id: str
    rp_name: str
    origin: str


def passkey_policy() -> PasskeyPolicy:
    """Keep explicit legacy configuration until the first saved passkey decision."""
    row = latest("passkeys")
    if row is None:
        return PasskeyPolicy(
            settings.PASSKEY_ENABLED, settings.PASSKEY_RP_ID, settings.PASSKEY_RP_NAME, settings.PASSKEY_ORIGIN
        )
    host, origin = passkey_identity()
    enabled = bool(row.enabled and origin and row.binding == fingerprint(host, origin))
    return PasskeyPolicy(enabled, host, row.rp_name, origin)


def valid_contact(value: str) -> bool:
    """Restrict public VAPID contact data to a single mail address, without parameters."""
    if not re.fullmatch(r"mailto:[a-zA-Z0-9_.+-]+@[a-zA-Z0-9.-]+", value) or value.lower().endswith(".invalid"):
        return False
    try:
        validate_email(value[7:])
    except ValidationError:
        return False
    return True


def push_binding() -> str:
    """Verify the external pair and service allowlist, including on worker processes."""
    origins = configured_push_endpoint_policy().allowed_origins
    if not origins or not settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN.startswith("https://"):
        return ""
    try:
        keys = validate_keys(WebPushKeys(settings.WEB_PUSH_VAPID_PUBLIC_KEY, settings.WEB_PUSH_VAPID_PRIVATE_KEY))
    except WebPushKeyError:
        return ""
    return fingerprint(settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN, keys.public_key, *sorted(origins))


@dataclass(frozen=True)
class PushPolicy:
    enabled: bool
    subject: str
    interval: int
    revision: int


def push_policy() -> PushPolicy:
    """Fail closed on deployment drift; preserve existing unadopted settings."""
    row = latest("push")
    if row is None:
        return PushPolicy(
            settings.WEB_PUSH_ENABLED, settings.WEB_PUSH_VAPID_SUBJECT, settings.WEB_PUSH_WORKER_INTERVAL_SECONDS, 0
        )
    if not row.interval or not 15 <= row.interval <= 900:
        return PushPolicy(False, "", 60, row.pk)
    enabled = bool(
        row.enabled
        and valid_contact(row.subject)
        and row.binding
        and row.binding == push_binding()
        and (not row.provider or row.provider in configured_push_endpoint_policy().allowed_origins)
    )
    return PushPolicy(enabled, row.subject if enabled else "", row.interval, row.pk)


@dataclass(frozen=True)
class RetentionPolicy:
    email_days: int
    recovery_hours: int


def retention_policy() -> RetentionPolicy:
    """Supply both cleanup paths from one version, refusing out-of-bounds persisted cutoffs."""
    row = latest("retention")
    if row is None:
        return RetentionPolicy(settings.EMAIL_DELIVERY_RETENTION_DAYS, settings.ACCOUNT_RECOVERY_REQUEST_TTL_HOURS)
    if not (row.email_days and 7 <= row.email_days <= 365 and row.recovery_hours and 24 <= row.recovery_hours <= 72):
        raise ImproperlyConfigured("Invalid stored retention policy; cleanup stopped.")
    return RetentionPolicy(row.email_days, row.recovery_hours)


def backup_interval() -> int:
    """Return the polling interval, independent of the actual backup schedule."""
    row = latest("backup")
    if row is None:
        return int(settings.DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS)
    return row.interval if row.interval and 60 <= row.interval <= 3600 else 300
