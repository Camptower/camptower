"""Fresh-process tests for the production Django/Compose boundary."""

import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from django.test import Client

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://camp.example.test:8443"


def boot(checks: str = "", **overrides: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", "import config.settings as s\n" + checks],
        cwd=ROOT / "src",
        env={
            "PATH": os.environ["PATH"],
            "DJANGO_DEBUG": "0",
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(64),
            "DATABASE_URL": "postgres://example:example@db/example",
            "ACCOUNT_RECOVERY_PUBLIC_ORIGIN": ORIGIN,
            **overrides,
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_exact_https_defaults_without_implicit_integrations():
    result = boot("""
assert s.ALLOWED_HOSTS == ['camp.example.test']
assert s.CSRF_TRUSTED_ORIGINS == [s.ACCOUNT_RECOVERY_PUBLIC_ORIGIN]
assert s.MIDDLEWARE.count("config.middleware.InternalHealthProbeMiddleware") == 1
assert s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE and s.SECURE_SSL_REDIRECT
assert not getattr(s, 'SECURE_PROXY_SSL_HEADER', None)
assert not s.AUTHELIA_SSO_ENABLED and not s.WEB_PUSH_ENABLED and not s.PASSKEY_ENABLED
assert not s.PASSKEY_RP_ID and not s.PASSKEY_ORIGIN
""")
    assert result.returncode == 0, result.stderr


def test_passkey_derivation_only_after_opt_in():
    result = boot(
        """
assert s.PASSKEY_RP_ID == 'camp.example.test'
assert s.PASSKEY_ORIGIN == 'https://camp.example.test:8443'
""",
        PASSKEY_ENABLED="1",
        KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES="192.0.2.1,2001:db8::1",
    )
    assert result.returncode == 0, result.stderr


def test_legacy_explicit_configuration_keeps_its_own_boundaries():
    result = boot(
        """
assert s.ALLOWED_HOSTS == ['legacy.example.test','other.example.test']
assert s.CSRF_TRUSTED_ORIGINS == ['https://legacy.example.test']
assert s.PASSKEY_RP_ID == 'example.test'
assert s.PASSKEY_ORIGIN == 'https://legacy.example.test'
assert s.SECURE_PROXY_SSL_HEADER == ('HTTP_X_FORWARDED_PROTO', 'https')
assert s.SECURE_SSL_REDIRECT
""",
        DJANGO_ALLOWED_HOSTS="legacy.example.test,other.example.test",
        CSRF_TRUSTED_ORIGINS="https://legacy.example.test",
        DJANGO_HTTPS="1",
        DJANGO_TRUST_PROXY_SSL_HEADER="1",
        PASSKEY_ENABLED="1",
        PASSKEY_RP_ID="example.test",
        PASSKEY_ORIGIN="https://legacy.example.test",
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "http://localhost",
        "http://app.test",
        "https://.example.test",
        "https://*.example.test",
        "https://@example.test",
        "https://app.test:",
        "https://app.test:0",
        "https://app.test:65536",
        "https://ex\nample.test",
        "https://example.test/path",
        "https://example.test?",
        "https://example.test#",
        "https://127.0.0.1",
        "https://xn--.test",
        "https://example.test,example.org",
    ],
)
def test_cannot_derive_trust_from_invalid_origin(origin):
    assert "ImproperlyConfigured" in boot(ACCOUNT_RECOVERY_PUBLIC_ORIGIN=origin).stderr


@pytest.mark.parametrize(
    "invalid",
    [
        {"DJANGO_HTTPS": "0"},
        {"DJANGO_TRUST_PROXY_SSL_HEADER": "1"},
        {"KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES": "*"},
        {"KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES": "192.0.2.0/24"},
        {"PASSKEY_ENABLED": "1", "PASSKEY_RP_ID": "example.test"},
        {"PASSKEY_ENABLED": "1", "PASSKEY_ORIGIN": "https://other.example.test"},
        {"DJANGO_ALLOWED_HOSTS": " , "},
    ],
)
def test_inconsistent_derived_settings_fail_closed(invalid):
    assert "ImproperlyConfigured" in boot(**invalid).stderr


@pytest.mark.parametrize("path", ["docker-compose.yml", "deploy/docker-compose.example.yml"])
def test_managed_stack_requires_only_nine_distinct_inputs(path):
    import re

    content = (ROOT / path).read_text()
    required = set(re.findall(r"\$\{(\w+):\?", content))
    assert required == {
        "ACCOUNT_RECOVERY_PUBLIC_ORIGIN",
        "DATABASE_URL",
        "POSTGRES_PASSWORD",
        "DJANGO_SECRET_KEY",
        "UPDATE_AGENT_TOKEN",
        "PORTAINER_URL",
        "PORTAINER_API_KEY",
        "PORTAINER_ENDPOINT_ID",
        "PORTAINER_STACK_ID",
    }
    example = (ROOT / path).with_name(".env.example").read_text()
    assignments = set(re.findall(r"^(\w+)=", example, re.M))
    assert required <= assignments
    assert assignments - required <= {
        "PERSISTENCE_DIR",
        "APP_IMAGE",
        "BACKUP_ENCRYPTION_KEY",
        "KIOSK_ACCESS_TRUSTED_PROXY_ADDRESSES",
    }
    services = yaml.safe_load(content)["services"]
    for service in services.values():
        env = service.get("environment", {})
        if "DJANGO_SECRET_KEY" in env:
            assert env["DJANGO_ALLOWED_HOSTS"] == "${DJANGO_ALLOWED_HOSTS:-}"
    assert services["app"]["environment"]["DJANGO_HTTPS"] == "${DJANGO_HTTPS:-}"


@pytest.mark.django_db
@pytest.mark.parametrize("host", ["app:8000", "127.0.0.1:8000"])
def test_internal_probe_does_not_allow_internal_hosts_on_other_routes(settings, host):
    settings.ALLOWED_HOSTS = ["camp.example.test"]
    settings.SECURE_SSL_REDIRECT = True
    settings.MIDDLEWARE = ["config.middleware.InternalHealthProbeMiddleware", *settings.MIDDLEWARE]
    client = Client(HTTP_HOST=host)
    assert client.get("/healthz/").json() == {"status": "ok"}
    assert client.post("/healthz/").status_code == 400
    assert client.get("/healthz/?x").status_code == 400
    assert client.get("/setup/").status_code == 400
    assert client.get("/healthz/", HTTP_HOST="evil.test").status_code == 400
    assert client.get("/login/", HTTP_HOST="camp.example.test", HTTP_X_FORWARDED_PROTO="https").status_code == 301


def test_preprovisioned_push_keys_can_be_used_without_global_enable(tmp_path):
    from config.webpush_keys import ensure_webpush_key_files

    ensure_webpush_key_files({"WEB_PUSH_ENABLED": "1"}, tmp_path)
    result = boot(
        """
assert not s.WEB_PUSH_ENABLED
assert s.WEB_PUSH_VAPID_PUBLIC_KEY and s.WEB_PUSH_VAPID_PRIVATE_KEY
""",
        WEB_PUSH_KEY_DIR=str(tmp_path),
        WEB_PUSH_ALLOWED_ORIGINS="https://push.example.test",
    )
    assert result.returncode == 0, result.stderr
