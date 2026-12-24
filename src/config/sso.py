import re
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

HTTP_HEADER_NAME_PATTERN = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_LOCALHOST_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1"})


def validate_authelia_email_header(value: str) -> str:
    """Return a trusted-header name after validating HTTP field-name syntax."""
    header_name = value.strip()
    if not header_name or HTTP_HEADER_NAME_PATTERN.fullmatch(header_name) is None:
        raise ImproperlyConfigured(
            "AUTHELIA_SSO_EMAIL_HEADER must be a non-empty valid HTTP header name when Authelia SSO is enabled."
        )
    return header_name


def validate_authelia_account_url(value: str, *, allow_localhost_http: bool = False) -> str:
    """Validate an optional external identity-provider account-management URL.

    Args:
        value: Raw environment or configuration value.
        allow_localhost_http: Allow plain ``http://`` only for ``localhost`` or ``127.0.0.1``.

    Returns:
        Empty string when unset/blank, otherwise the exact validated URL.

    Raises:
        ImproperlyConfigured: If the URL contains whitespace/control characters,
            credentials, a fragment, an invalid port, or a disallowed scheme/host.
    """
    if not value or not value.strip():
        return ""
    if "\\" in value or any(char.isspace() or ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        raise ImproperlyConfigured(
            "AUTHELIA_SSO_ACCOUNT_URL must not contain whitespace, backslashes, or control characters."
        )
    parts = urlsplit(value)
    if parts.scheme not in {"https", "http"} or not parts.hostname:
        raise ImproperlyConfigured("AUTHELIA_SSO_ACCOUNT_URL must be an absolute HTTP(S) URL with a valid hostname.")
    if parts.username is not None or parts.password is not None:
        raise ImproperlyConfigured("AUTHELIA_SSO_ACCOUNT_URL must not contain embedded credentials.")
    if parts.fragment or "#" in value:
        raise ImproperlyConfigured("AUTHELIA_SSO_ACCOUNT_URL must not contain a URL fragment.")
    try:
        port = parts.port
    except ValueError as error:
        raise ImproperlyConfigured("AUTHELIA_SSO_ACCOUNT_URL contains an invalid port.") from error
    if port is not None and not 1 <= port <= 65535:
        raise ImproperlyConfigured("AUTHELIA_SSO_ACCOUNT_URL contains an invalid port.")
    if parts.scheme == "http" and not (allow_localhost_http and parts.hostname in _LOCALHOST_HTTP_HOSTS):
        raise ImproperlyConfigured("AUTHELIA_SSO_ACCOUNT_URL must use HTTPS except on localhost when allowed.")
    return value
