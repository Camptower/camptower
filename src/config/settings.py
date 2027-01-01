import mimetypes
import os
import re
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from config.sso import validate_authelia_account_url, validate_authelia_email_header
from config.webpush_keys import WebPushKeyError, load_webpush_keys

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

DEBUG = os.getenv("DJANGO_DEBUG", "1") == "1"
LOCAL_TEST_INSTANCE = DEBUG and os.getenv("CAMPTOWER_LOCAL_TEST_INSTANCE") == "1"
LOCAL_TEST_LIVE_UI = LOCAL_TEST_INSTANCE and os.getenv("CAMPTOWER_LOCAL_TEST_LIVE_UI") == "1"
DATEV_EXPORT_CONFIG = os.getenv("DATEV_EXPORT_CONFIG", "")
FIRST_ADMIN_SETUP_TOKEN = os.getenv("FIRST_ADMIN_SETUP_TOKEN", "")
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-change-me")
if not DEBUG and (SECRET_KEY == "dev-only-change-me" or len(SECRET_KEY) < 50):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must contain at least 50 characters when DJANGO_DEBUG=0.")
SECRET_KEY_FALLBACKS = [key.strip() for key in os.getenv("DJANGO_SECRET_KEY_FALLBACKS", "").split(",") if key.strip()]
if not DEBUG and any(key == "dev-only-change-me" or len(key) < 50 for key in SECRET_KEY_FALLBACKS):
    raise ImproperlyConfigured(
        "Each DJANGO_SECRET_KEY_FALLBACKS entry must contain at least 50 characters when DJANGO_DEBUG=0."
    )

default_hosts = "localhost,127.0.0.1" if DEBUG else ""
ALLOWED_HOSTS = [host.strip() for host in os.getenv("DJANGO_ALLOWED_HOSTS", default_hosts).split(",") if host.strip()]
# Explicit hosts select the existing multi-host / development configuration.
_derive_public_settings = not DEBUG and not os.getenv("DJANGO_ALLOWED_HOSTS")
if not DEBUG and not _derive_public_settings and not ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be configured when DJANGO_DEBUG=0.")
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if origin.strip()]


def _validate_account_recovery_public_origin(value: str) -> str:
    """Return one exact public origin suitable for bearer recovery links."""
    origin = value.strip().rstrip("/")
    try:
        parts = urlsplit(origin)
    except ValueError as error:
        raise ImproperlyConfigured("ACCOUNT_RECOVERY_PUBLIC_ORIGIN is invalid.") from error
    if not origin or parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ImproperlyConfigured("ACCOUNT_RECOVERY_PUBLIC_ORIGIN must be an absolute HTTP(S) origin.")
    if parts.username or parts.password or parts.path or parts.query or parts.fragment:
        raise ImproperlyConfigured(
            "ACCOUNT_RECOVERY_PUBLIC_ORIGIN must be an exact origin without credentials or path."
        )
    try:
        port = parts.port
    except ValueError as error:
        raise ImproperlyConfigured("ACCOUNT_RECOVERY_PUBLIC_ORIGIN contains an invalid port.") from error
    if port is not None and not 1 <= port <= 65535:
        raise ImproperlyConfigured("ACCOUNT_RECOVERY_PUBLIC_ORIGIN contains an invalid port.")
    if parts.scheme != "https" and parts.hostname != "localhost":
        raise ImproperlyConfigured("ACCOUNT_RECOVERY_PUBLIC_ORIGIN must use HTTPS except on localhost.")
    return origin


ACCOUNT_RECOVERY_PUBLIC_ORIGIN = _validate_account_recovery_public_origin(
    os.getenv("ACCOUNT_RECOVERY_PUBLIC_ORIGIN", "http://localhost" if DEBUG else "")
)


def canonical_https_host(origin: str) -> str:
    """Accept one ASCII DNS host and optional port, never Django host patterns."""
    parts = urlsplit(origin)
    host = parts.hostname or ""
    labels = host.split(".")
    port = f":{parts.port}" if parts.port is not None else ""
    if (
        origin != f"https://{host}{port}"
        or len(host) > 253
        or len(labels) < 2
        or not labels[-1].isalpha()
        or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
    ):
        raise ImproperlyConfigured("Set one exact HTTPS DNS origin or configure DJANGO_ALLOWED_HOSTS explicitly.")
    return host


if _derive_public_settings:
    if os.environ["ACCOUNT_RECOVERY_PUBLIC_ORIGIN"] not in {
        ACCOUNT_RECOVERY_PUBLIC_ORIGIN,
        ACCOUNT_RECOVERY_PUBLIC_ORIGIN + "/",
    }:
        raise ImproperlyConfigured("Use an exact HTTPS origin.")
    ALLOWED_HOSTS = [canonical_https_host(ACCOUNT_RECOVERY_PUBLIC_ORIGIN)]
    if not CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS = [ACCOUNT_RECOVERY_PUBLIC_ORIGIN]
    if os.getenv("DJANGO_HTTPS") not in {None, "", "1"}:
        raise ImproperlyConfigured("The canonical public origin requires DJANGO_HTTPS=1.")
    if os.getenv("DJANGO_TRUST_PROXY_SSL_HEADER") == "1":
        raise ImproperlyConfigured("Use exact proxy IPs with the canonical origin, not unconditional header trust.")
    proxies = os.getenv("KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES")
    if proxies:
        try:
            for proxy in proxies.split(","):
                if "%" in proxy:
                    raise ValueError
                ip_address(proxy)
        except ValueError as error:
            raise ImproperlyConfigured("Configure only exact proxy IPs, separated by commas.") from error

HTTPS_ENABLED = _derive_public_settings or os.getenv("DJANGO_HTTPS") == "1"
SECURE_SSL_REDIRECT = HTTPS_ENABLED
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "config.views.csrf_failure"
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"
KIOSK_ACCESS_COOKIE_AGE = 30 * 24 * 60 * 60
KIOSK_ACCESS_MAX_ATTEMPTS = 5
KIOSK_ACCESS_ATTEMPT_WINDOW = 5 * 60
KIOSK_REGISTRATION_MAX_ATTEMPTS = 10
KIOSK_REGISTRATION_ATTEMPT_WINDOW = 15 * 60
KIOSK_PERSONAL_PIN_TARGET_MAX_ATTEMPTS = 3
KIOSK_PERSONAL_PIN_SOURCE_MAX_ATTEMPTS = 20
KIOSK_PERSONAL_PIN_ATTEMPT_WINDOW = 5 * 60
ACCOUNT_RECOVERY_MAX_REQUESTS = 5
ACCOUNT_RECOVERY_MAX_REQUESTS_PER_IDENTIFIER = ACCOUNT_RECOVERY_MAX_REQUESTS
ACCOUNT_RECOVERY_MAX_IDENTIFIER_BUCKETS = 10_000
ACCOUNT_RECOVERY_REQUEST_WINDOW_SECONDS = 15 * 60
ACCOUNT_RECOVERY_TIMEOUT_SECONDS = 60 * 60
EMAIL_DELIVERY_RETENTION_DAYS = max(1, int(os.getenv("EMAIL_DELIVERY_RETENTION_DAYS", "90")))
ACCOUNT_RECOVERY_REQUEST_TTL_HOURS = max(1, int(os.getenv("ACCOUNT_RECOVERY_REQUEST_TTL_HOURS", "24")))
KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES = frozenset(
    address.strip() for address in os.getenv("KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES", "").split(",") if address.strip()
)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "0")) if HTTPS_ENABLED else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = HTTPS_ENABLED and os.getenv("DJANGO_HSTS_INCLUDE_SUBDOMAINS", "0") == "1"
SECURE_HSTS_PRELOAD = HTTPS_ENABLED and os.getenv("DJANGO_HSTS_PRELOAD", "0") == "1"
if os.getenv("DJANGO_TRUST_PROXY_SSL_HEADER", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

AUTHELIA_SSO_ENABLED = os.getenv("AUTHELIA_SSO_ENABLED", "0") == "1"
_authelia_sso_email_header = os.getenv("AUTHELIA_SSO_EMAIL_HEADER", "Remote-Email")
AUTHELIA_SSO_EMAIL_HEADER = (
    validate_authelia_email_header(_authelia_sso_email_header)
    if AUTHELIA_SSO_ENABLED
    else _authelia_sso_email_header.strip()
)
AUTHELIA_SSO_ACCOUNT_URL = validate_authelia_account_url(
    os.getenv("AUTHELIA_SSO_ACCOUNT_URL", ""),
    allow_localhost_http=DEBUG,
)
ACCOUNT_EMAIL_CHANGE_TIMEOUT_SECONDS = 30 * 60
ACCOUNT_EMAIL_CHANGE_REAUTH_TTL_SECONDS = 5 * 60
ACCOUNT_EMAIL_CHANGE_MAX_REQUESTS = 5
ACCOUNT_EMAIL_CHANGE_REQUEST_WINDOW_SECONDS = 15 * 60
ACCOUNT_EMAIL_CHANGE_REAUTH_MAX_FAILURES = 5
ACCOUNT_EMAIL_CHANGE_REAUTH_WINDOW_SECONDS = 5 * 60

PASSKEY_ENABLED = os.getenv("PASSKEY_ENABLED", "0") == "1"
PASSKEY_RP_ID = os.getenv("PASSKEY_RP_ID", "").strip()
PASSKEY_RP_NAME = os.getenv("PASSKEY_RP_NAME", "Fliegerlager-Abrechnung").strip()
PASSKEY_ORIGIN = os.getenv("PASSKEY_ORIGIN", "").strip()
if _derive_public_settings and PASSKEY_ENABLED:
    if PASSKEY_RP_ID not in {"", ALLOWED_HOSTS[0]} or PASSKEY_ORIGIN not in {"", ACCOUNT_RECOVERY_PUBLIC_ORIGIN}:
        raise ImproperlyConfigured("Passkeys must use the exact canonical host and origin.")
    PASSKEY_RP_ID = ALLOWED_HOSTS[0]
    PASSKEY_ORIGIN = ACCOUNT_RECOVERY_PUBLIC_ORIGIN
PASSKEY_CHALLENGE_TTL_SECONDS = 300
PASSKEY_ANONYMOUS_SESSION_TTL_SECONDS = PASSKEY_CHALLENGE_TTL_SECONDS
PASSKEY_AUTHENTICATION_CLIENT_MAX_REQUESTS = 10
PASSKEY_AUTHENTICATION_GLOBAL_MAX_REQUESTS = 1_000
PASSKEY_AUTHENTICATION_REQUEST_WINDOW_SECONDS = 5 * 60

WEB_PUSH_ENABLED = os.getenv("WEB_PUSH_ENABLED", "0") == "1"
WEB_PUSH_KEY_DIR = Path(os.getenv("WEB_PUSH_KEY_DIR", "/run/secrets/webpush"))
WEB_PUSH_ALLOWED_ORIGINS = tuple(
    origin.strip() for origin in os.getenv("WEB_PUSH_ALLOWED_ORIGINS", "").split(",") if origin.strip()
)
try:
    _web_push_keys = (
        load_webpush_keys(os.environ, WEB_PUSH_KEY_DIR) if WEB_PUSH_ENABLED or WEB_PUSH_ALLOWED_ORIGINS else None
    )
except (WebPushKeyError, UnicodeError) as error:
    if WEB_PUSH_ENABLED:
        raise ImproperlyConfigured("Web Push key pair unavailable or invalid.") from error
    _web_push_keys = None
WEB_PUSH_VAPID_PUBLIC_KEY = _web_push_keys.public_key if _web_push_keys else ""
WEB_PUSH_VAPID_PRIVATE_KEY = _web_push_keys.private_key if _web_push_keys else ""
WEB_PUSH_VAPID_SUBJECT = os.getenv("WEB_PUSH_VAPID_SUBJECT", "mailto:admin@example.invalid").strip()
WEB_PUSH_WORKER_INTERVAL_SECONDS = int(os.getenv("WEB_PUSH_WORKER_INTERVAL_SECONDS", "60"))
if WEB_PUSH_ENABLED and not (WEB_PUSH_VAPID_PUBLIC_KEY and WEB_PUSH_VAPID_PRIVATE_KEY and WEB_PUSH_VAPID_SUBJECT):
    raise ImproperlyConfigured(
        "WEB_PUSH_VAPID_PUBLIC_KEY, WEB_PUSH_VAPID_PRIVATE_KEY and WEB_PUSH_VAPID_SUBJECT are required."
    )

DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700
CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES = int(os.getenv("CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES", str(512 * 1024 * 1024)))
if CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES <= 0:
    raise ImproperlyConfigured("CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES must be positive.")
EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = int(os.getenv("EXPENSE_RECEIPT_CAMP_QUOTA_BYTES", str(512 * 1024 * 1024)))
EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES = int(
    os.getenv("EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES", str(64 * 1024 * 1024))
)
EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT = int(os.getenv("EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT", "100"))
KIOSK_EXPENSE_PENDING_REQUEST_LIMIT = int(os.getenv("KIOSK_EXPENSE_PENDING_REQUEST_LIMIT", "25"))
for quota_setting_name in (
    "EXPENSE_RECEIPT_CAMP_QUOTA_BYTES",
    "EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES",
    "EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT",
    "KIOSK_EXPENSE_PENDING_REQUEST_LIMIT",
):
    if globals()[quota_setting_name] <= 0:
        raise ImproperlyConfigured(f"{quota_setting_name} must be positive.")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "billing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "billing.middleware.ConsentRequestBodyLimitMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "config.middleware.AutheliaSSOMiddleware",
    "billing.kiosk_access.KioskAccessMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
if _derive_public_settings:
    MIDDLEWARE.insert(0, "config.middleware.InternalHealthProbeMiddleware")
if LOCAL_TEST_LIVE_UI:
    MIDDLEWARE.insert(0, "config.middleware.LocalTestNoStoreMiddleware")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact_recovery_secrets": {"()": "config.gunicorn_logging.RecoverySecretFilter"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "filters": ["redact_recovery_secrets"]},
    },
    "loggers": {
        "django.request": {"handlers": ["console"], "propagate": False},
        "django.server": {"handlers": ["console"], "propagate": False},
        "django.security.csrf": {"handlers": ["console"], "propagate": False},
    },
}

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.optional_authentication_features",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


def _env_bool(name: str, default: bool = False) -> bool:
    """Parse a boolean environment flag with explicit truthy and falsy values."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean value (0/1 or true/false).")


# Unset in production. An explicitly empty list (or staging without a list)
# denies every recipient. Membership never rewrites an envelope address.
_mail_allowlist = os.getenv("CAMPTOWER_EMAIL_ALLOWLIST")
EMAIL_STAGING_ALLOWLIST = (
    tuple(item.strip().casefold() for item in (_mail_allowlist or "").split(",") if item.strip())
    if _env_bool("CAMPTOWER_EMAIL_STAGING") or _mail_allowlist is not None
    else None
)

DJANGO_DB_SSL_REQUIRE = _env_bool("DJANGO_DB_SSL_REQUIRE", False)
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
        conn_health_checks=True,
    )
}

# Apply a TLS minimum without overwriting stronger libpq modes from DATABASE_URL.
if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql" and DJANGO_DB_SSL_REQUIRE:
    database_options = DATABASES["default"].setdefault("OPTIONS", {})
    if database_options.get("sslmode") in (None, "disable", "allow", "prefer"):
        database_options["sslmode"] = "require"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

AUTHENTICATION_BACKENDS = [
    "billing.auth.EmailOrUsernameBackend",
    "billing.auth.AutheliaEmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]

LANGUAGE_CODE = "de-de"
LOCALE_PATHS = [BASE_DIR / "locale"]
FORMAT_MODULE_PATH = "config.formats"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

DATE_INPUT_FORMATS = [
    "%d.%m.%Y",
    "%d %m %Y",
    "%Y-%m-%d",
]

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []
# Match WhiteNoise when Django serves the offline fonts without an OS MIME database.
mimetypes.add_type("font/woff2", ".woff2")
# Static assets are served from the application origin. WhiteNoise defaults to a
# wildcard CORS header for CDN use, which is unnecessary here and weakens the
# same-origin policy enforced by SecurityHeadersMiddleware.
WHITENOISE_ALLOW_ALL_ORIGINS = False
if LOCAL_TEST_LIVE_UI:
    WHITENOISE_USE_FINDERS = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "camp-list"
LOGOUT_REDIRECT_URL = "login"

UPDATE_AGENT_URL = os.getenv("UPDATE_AGENT_URL", "").rstrip("/")
UPDATE_AGENT_TOKEN = os.getenv("UPDATE_AGENT_TOKEN", "")
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", str(ROOT_DIR / "backups")))
DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS = int(os.getenv("DAILY_SETTLEMENT_BACKUP_INTERVAL_SECONDS", "300"))
APP_VERSION = os.getenv("APP_VERSION", "development")
APP_REVISION = os.getenv("APP_REVISION", "unknown")
APP_BUILD_DATE = os.getenv("APP_BUILD_DATE", "unknown")
APP_CHANGE = os.getenv("APP_CHANGE", "Lokaler Entwicklungsstand")
