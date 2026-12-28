"""Strict TDD contract tests for self-service login email change (Issue #784)."""

from __future__ import annotations

import json
import re
import smtplib
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from django.contrib.auth import SESSION_KEY, authenticate
from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import get_connection
from django.core.mail.backends.base import BaseEmailBackend
from django.db import IntegrityError, transaction
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from billing.account_recovery import send_due_account_recovery_requests
from billing.email_delivery import send_due_email_deliveries
from billing.models import (
    AccountRecoveryToken,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
    PasskeyCredential,
    UserProfile,
)
from billing.permissions import ADMIN_GROUP
from billing.retention import cleanup_sensitive_records
from config.gunicorn_logging import redact_recovery_secrets
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db

CONFIRM_LINK_RE = re.compile(r"(/account/email/confirm/[^/\s?#]+/)")
PASSKEY_SETTINGS = override_settings(
    PASSKEY_ENABLED=True,
    PASSKEY_RP_ID="localhost",
    PASSKEY_RP_NAME="CampTower Test",
    PASSKEY_ORIGIN="http://localhost:8000",
    PASSKEY_CHALLENGE_TTL_SECONDS=300,
)
SSO_SETTINGS = override_settings(
    AUTHELIA_SSO_ENABLED=True,
    AUTHELIA_SSO_EMAIL_HEADER="Remote-Email",
    AUTHELIA_SSO_ACCOUNT_URL="https://auth.example.test/account",
)


class _FailingEmailBackend(BaseEmailBackend):
    """Minimal Django mail backend raising a configured SMTP or socket error."""

    def __init__(self, error: Exception, **kwargs):
        super().__init__(**kwargs)
        self.error = error
        self.calls = 0

    def send_messages(self, email_messages):
        self.calls += 1
        raise self.error


def _enable_smtp() -> EmailConfiguration:
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_name = "CampTower"
    configuration.from_email = "noreply@example.test"
    configuration.save()
    return configuration


def _disable_smtp() -> None:
    configuration = EmailConfiguration.load()
    configuration.enabled = False
    configuration.save(update_fields=["enabled", "updated_at"])


@pytest.fixture(autouse=True)
def _default_smtp_enabled(db) -> None:
    _enable_smtp()


def _create_passkey(user: User, *, credential_id: bytes = b"cred-mara-001", name: str = "Testkey") -> PasskeyCredential:
    return PasskeyCredential.objects.create(
        user=user,
        name=name,
        credential_id=credential_id,
        public_key=b"synthetic-public-key",
        sign_count=1,
        transports=["internal"],
        device_type="single_device",
        backed_up=False,
    )


def _fake_verified_assertion(credential_id: bytes, *, new_sign_count: int = 2) -> SimpleNamespace:
    return SimpleNamespace(
        credential_id=credential_id,
        new_sign_count=new_sign_count,
        credential_device_type=SimpleNamespace(value="single_device"),
        credential_backed_up=False,
    )


def _deliver_outbox(*, expected_sent: int | None = None, expected_failed: int | None = None):
    connection = get_connection("django.core.mail.backends.locmem.EmailBackend")
    result = send_due_email_deliveries(connection=connection)
    if expected_sent is not None:
        assert result.sent == expected_sent
    if expected_failed is not None:
        assert result.failed == expected_failed
    return result


def _extract_confirm_path(message_body: str) -> str:
    match = CONFIRM_LINK_RE.search(message_body)
    assert match is not None, f"No confirmation link found in email body: {message_body!r}"
    return match.group(1)


def _extract_token(confirm_path: str) -> str:
    return confirm_path.rstrip("/").rsplit("/", 1)[-1]


def _request_change_and_activate(client: Client, user: User, new_email: str, *, password: str = "mara-pass-123"):
    """Create a change request via HTTP and activate it via the mail outbox worker."""
    response = client.post(
        reverse("account-email-change"),
        {"new_email": new_email, "current_password": password},
    )
    assert response.status_code == 302
    assert urlsplit(response["Location"]).path == reverse("account-email-change")
    mail.outbox.clear()
    _deliver_outbox(expected_sent=1, expected_failed=0)
    assert len(mail.outbox) == 1
    confirm_path = _extract_confirm_path(mail.outbox[0].body)
    return confirm_path, _extract_token(confirm_path)


# ---------------------------------------------------------------------------
# 1. Settings & SSO URL validator
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_url", "allow_localhost_http", "expected"),
    [
        ("", False, ""),
        ("   ", False, ""),
        ("https://auth.example.test/account", False, "https://auth.example.test/account"),
        ("http://localhost:9091/settings", True, "http://localhost:9091/settings"),
    ],
)
def test_validate_authelia_account_url_accepts_valid_values(raw_url, allow_localhost_http, expected):
    from config.sso import validate_authelia_account_url

    assert validate_authelia_account_url(raw_url, allow_localhost_http=allow_localhost_http) == expected


@pytest.mark.parametrize(
    ("bad_url", "allow_localhost_http"),
    [
        ("http://localhost:9091/settings", False),
        ("http://auth.example.test/account", False),
        ("http://auth.example.test/account", True),
        ("javascript:alert(1)", False),
        ("https://user:pass@auth.example.test/account", False),
        ("https://auth.example.test/account#fragment", False),
        ("https://auth.example.test/account\n", False),
        ("https://auth.example.test/my account", False),
        ("\thttps://auth.example.test/account", False),
        ("https://auth.example.test/account\x00", False),
        ("https://auth.example.test\\account", False),
    ],
)
def test_validate_authelia_account_url_rejects_unsafe_values(bad_url, allow_localhost_http):
    from config.sso import validate_authelia_account_url

    with pytest.raises(ImproperlyConfigured):
        validate_authelia_account_url(bad_url, allow_localhost_http=allow_localhost_http)


def test_settings_exposes_authelia_sso_account_url_default(settings):
    assert hasattr(settings, "AUTHELIA_SSO_ACCOUNT_URL")
    assert settings.AUTHELIA_SSO_ACCOUNT_URL == ""


# ---------------------------------------------------------------------------
# 2. Fail-closed Authelia / SSO & eligibility checks
# ---------------------------------------------------------------------------


@SSO_SETTINGS
def test_managed_login_email_denial_has_safe_return_and_keeps_json_and_token_headers(client):
    from billing.models import LoginEmailChangeRequest

    user = UserFactory()
    client.force_login(user)
    for url in (reverse("account-email-change"), reverse("account-email-change-confirm", args=["nicht-weitergeben"])):
        response = client.get(url)
        assert response.status_code == 403
        html = response.content.decode()
        assert "für dieses Konto nicht verfügbar" in html
        assert f'href="{reverse("own-profile")}"' in html
        assert "nicht-weitergeben" not in html
        assert "no-store" in response["Cache-Control"]
    assert response["Referrer-Policy"] == "strict-origin"
    api = client.post(reverse("account-email-change-passkey-options"))
    assert api.status_code == 403
    assert api["Content-Type"] == "application/json"
    assert b"<html" not in api.content
    assert not LoginEmailChangeRequest.objects.exists()


@SSO_SETTINGS
def test_authelia_sso_enabled_blocks_eligibility_and_all_endpoints_with_idp_link(client):
    from billing.login_email_change import login_email_change_eligibility

    user = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(user)

    eligibility = login_email_change_eligibility(user, session=client.session)
    assert eligibility.allowed is False
    assert eligibility.reason == "authelia_sso_enabled"
    assert eligibility.external_managed is True

    profile = client.get(reverse("own-profile"))
    assert profile.status_code == 200
    assert b"https://auth.example.test/account" in profile.content
    assert b'href="/account/email/"' not in profile.content

    assert client.get(reverse("account-email-change")).status_code == 403
    assert (
        client.post(
            reverse("account-email-change"),
            {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
        ).status_code
        == 403
    )
    assert client.post(reverse("account-email-change-cancel")).status_code == 403
    assert client.post(reverse("account-email-change-passkey-options")).status_code == 403
    assert (
        client.post(
            reverse("account-email-change-passkey-verify"),
            data=json.dumps({"id": "abc"}),
            content_type="application/json",
        ).status_code
        == 403
    )
    assert client.get(reverse("account-email-change-confirm", kwargs={"token": "synthetic-token"})).status_code == 403
    assert client.post(reverse("account-email-change-confirm", kwargs={"token": "synthetic-token"})).status_code == 403

    user.refresh_from_db()
    assert user.email == "mara.muster@example.test"


@override_settings(
    AUTHELIA_SSO_ENABLED=True,
    AUTHELIA_SSO_EMAIL_HEADER="Remote-Email",
    AUTHELIA_SSO_ACCOUNT_URL="",
)
def test_authelia_sso_enabled_without_account_url_shows_generic_guidance_without_broken_link(client):
    user = UserFactory(username="sso-generic", email="sso.muster@example.test", password="sso-pass-123")
    client.force_login(user)

    profile = client.get(reverse("own-profile"))
    assert profile.status_code == 200
    body = profile.content.decode()
    assert "Identitätsanbieter" in body or "Authelia" in body or "SSO" in body
    assert 'href=""' not in body
    assert 'href="/account/email/"' not in body


@override_settings(
    AUTHELIA_SSO_ENABLED=True,
    AUTHELIA_SSO_EMAIL_HEADER="Remote-Email",
    AUTHELIA_SSO_ACCOUNT_URL="https://auth.example.test/account",
)
def test_authelia_middleware_marks_external_identity_managed_and_persists_after_sso_disabled(client, settings):
    from billing.login_email_change import login_email_change_eligibility

    user = UserFactory(username="sso-user", email="sso.muster@example.test", password="sso-pass-123")
    response = client.get(reverse("camp-list"), headers={"Remote-Email": "sso.muster@example.test"})
    assert response.status_code == 200
    profile = UserProfile.objects.get(user=user)
    assert profile.external_identity_managed is True

    # Even if Authelia SSO is later disabled globally, the user remains permanently blocked locally.
    settings.AUTHELIA_SSO_ENABLED = False
    client.force_login(user, backend="billing.auth.EmailOrUsernameBackend")
    eligibility = login_email_change_eligibility(user, session=client.session)
    assert eligibility.allowed is False
    assert eligibility.external_managed is True

    assert client.get(reverse("own-profile")).status_code == 200
    assert b'href="/account/email/"' not in client.get(reverse("own-profile")).content
    assert client.get(reverse("account-email-change")).status_code == 403
    assert (
        client.post(
            reverse("account-email-change"),
            {"new_email": "sso.neu@example.test", "current_password": "sso-pass-123"},
        ).status_code
        == 403
    )
    assert client.post(reverse("account-email-change-passkey-options")).status_code == 403
    assert client.get(reverse("account-email-change-confirm", kwargs={"token": "synthetic-token"})).status_code == 403


def test_authelia_session_backend_blocks_eligibility():
    from billing.login_email_change import login_email_change_eligibility

    user = UserFactory(username="mara-sso", email="mara.muster@example.test", password="mara-pass-123")
    session = {"_auth_user_backend": "billing.auth.AutheliaEmailBackend"}

    eligibility = login_email_change_eligibility(user, session=session)
    assert eligibility.allowed is False
    assert eligibility.reason == "authelia_session"
    assert eligibility.external_managed is True


def test_inactive_user_is_rejected():
    from billing.login_email_change import login_email_change_eligibility

    user = UserFactory(username="inactive-mara", email="mara.muster@example.test", is_active=False)
    eligibility = login_email_change_eligibility(user, session={})
    assert eligibility.allowed is False


@override_settings(PASSKEY_ENABLED=False)
def test_local_account_without_usable_password_or_passkey_is_blocked(client):
    from billing.login_email_change import login_email_change_eligibility

    user = UserFactory(username="no-factor", email="mara.muster@example.test")
    user.set_unusable_password()
    user.save(update_fields=["password"])
    _create_passkey(user, credential_id=b"cred-disabled-pk")
    client.force_login(user)

    eligibility = login_email_change_eligibility(user, session=client.session)
    assert eligibility.allowed is False
    assert eligibility.reason == "no_local_factor"
    assert client.get(reverse("account-email-change")).status_code == 403
    assert client.post(reverse("account-email-change"), {"new_email": "mara.neu@example.test"}).status_code == 403


def test_unusable_smtp_configuration_blocks_request_and_creates_no_token(client):
    from billing.login_email_change import login_email_change_eligibility
    from billing.models import LoginEmailChangeRequest

    _disable_smtp()
    user = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(user)

    eligibility = login_email_change_eligibility(user, session=client.session)
    assert eligibility.allowed is False
    assert eligibility.reason == "email_delivery_unavailable"

    response = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    assert response.status_code in {400, 403, 503}
    assert not LoginEmailChangeRequest.objects.exists()


# ---------------------------------------------------------------------------
# 3. Re-authentication (password & passkey fresh factor)
# ---------------------------------------------------------------------------


def test_missing_or_wrong_current_password_is_rejected_without_creating_request(client):
    from billing.models import LoginEmailChangeRequest

    user = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(user)

    missing = client.post(reverse("account-email-change"), {"new_email": "mara.neu@example.test"})
    assert missing.status_code == 200
    assert not LoginEmailChangeRequest.objects.exists()

    wrong = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "wrong-password"},
    )
    assert wrong.status_code == 200
    assert not LoginEmailChangeRequest.objects.exists()
    user.refresh_from_db()
    assert user.email == "mara.muster@example.test"


def test_login_email_request_keeps_factor_on_request_and_credentials_out_of_logs(client, caplog):
    password = "synthetic-reauth-marker-784"
    user = UserFactory(username="mara", email="mara.muster@example.test", password=password)
    client.force_login(user)
    with caplog.at_level("INFO", logger="billing.login_email_change"):
        response = client.post(
            reverse("account-email-change"),
            {"new_email": "mara.neu@example.test", "current_password": password},
        )

    assert response.status_code == 302
    (event,) = [record for record in caplog.records if record.getMessage() == "login_email_change_requested"]
    assert event.user_id == user.pk
    assert event.event == "login_email_change_requested"
    assert "reauth_method" not in vars(event)
    assert user.login_email_change_requests.get().reauth_method == "password"
    for record in caplog.records:
        assert password not in repr(vars(record))


def test_repeated_wrong_passwords_trigger_persistent_429_rate_limit(client):
    from billing.models import LoginEmailChangeRequest

    user = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(user)

    for _ in range(5):
        resp = client.post(
            reverse("account-email-change"),
            {"new_email": "mara.neu@example.test", "current_password": "wrong-password"},
        )
        assert resp.status_code == 200

    blocked = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1
    assert not LoginEmailChangeRequest.objects.exists()


@PASSKEY_SETTINGS
def test_passkey_reauthentication_options_and_single_use_proof_lifecycle():
    from webauthn.helpers import bytes_to_base64url

    from billing.passkeys import (
        PasskeyCeremonyError,
        begin_passkey_reauthentication,
        finish_passkey_reauthentication,
    )

    mara = UserFactory(username="mara", email="mara.muster@example.test")
    other = UserFactory(username="other", email="other@example.test")
    mara_cred = _create_passkey(mara, credential_id=b"cred-mara-111", name="Mara Key")
    other_cred = _create_passkey(other, credential_id=b"cred-other-222", name="Other Key")

    session: dict = {}
    raw_options = begin_passkey_reauthentication(mara, session)
    options = json.loads(raw_options)
    assert "passkey_reauth_challenge" in session
    assert options["userVerification"] == "required"
    allowed_ids = [item["id"] for item in options["allowCredentials"]]
    assert allowed_ids == [bytes_to_base64url(bytes(mara_cred.credential_id))]
    assert bytes_to_base64url(bytes(other_cred.credential_id)) not in allowed_ids

    # Cross-user credential must be rejected even if crypto mock would accept it.
    with patch(
        "billing.passkeys.verify_authentication_response",
        return_value=_fake_verified_assertion(bytes(other_cred.credential_id)),
    ):
        with pytest.raises(PasskeyCeremonyError):
            finish_passkey_reauthentication(
                mara,
                session,
                {"id": bytes_to_base64url(bytes(other_cred.credential_id))},
            )

    # Fresh ceremony with Mara's own credential succeeds and records a 300s proof.
    begin_passkey_reauthentication(mara, session)
    with patch(
        "billing.passkeys.verify_authentication_response",
        return_value=_fake_verified_assertion(bytes(mara_cred.credential_id), new_sign_count=5),
    ):
        finish_passkey_reauthentication(
            mara,
            session,
            {"id": bytes_to_base64url(bytes(mara_cred.credential_id))},
        )
    proof = session["login_email_change_reauth"]
    assert proof["user_id"] == mara.pk
    assert "passkey_reauth_challenge" not in session
    mara_cred.refresh_from_db()
    assert mara_cred.sign_count == 5


@PASSKEY_SETTINGS
def test_passkey_only_account_succeeds_via_passkey_reauth_and_rejects_replay_expiry_cross_user(client):
    from webauthn.helpers import bytes_to_base64url

    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara-pk", email="mara.muster@example.test")
    mara.set_unusable_password()
    mara.save(update_fields=["password"])
    mara_cred = _create_passkey(mara, credential_id=b"cred-mara-only")
    other = UserFactory(username="other-pk", email="other@example.test")

    client.force_login(mara)
    opts_resp = client.post(reverse("account-email-change-passkey-options"))
    assert opts_resp.status_code == 200
    opts_payload = opts_resp.json()
    assert opts_payload["userVerification"] == "required"

    with patch(
        "billing.passkeys.verify_authentication_response",
        return_value=_fake_verified_assertion(bytes(mara_cred.credential_id)),
    ):
        verify_resp = client.post(
            reverse("account-email-change-passkey-verify"),
            data=json.dumps({"id": bytes_to_base64url(bytes(mara_cred.credential_id))}),
            content_type="application/json",
        )
    assert verify_resp.status_code == 200
    assert "login_email_change_reauth" in client.session

    # First submission consumes the proof and succeeds.
    submit = client.post(reverse("account-email-change"), {"new_email": "mara.neu@example.test"})
    assert submit.status_code == 302
    assert LoginEmailChangeRequest.objects.get(user=mara, new_email="mara.neu@example.test").reauth_method == "passkey"
    assert "login_email_change_reauth" not in client.session

    # Replaying without fresh proof is rejected.
    replay = client.post(reverse("account-email-change"), {"new_email": "mara.neu2@example.test"})
    assert replay.status_code == 200
    assert not LoginEmailChangeRequest.objects.filter(user=mara, new_email="mara.neu2@example.test").exists()

    # Expired proof (> 300s old) is rejected.
    session = client.session
    session["login_email_change_reauth"] = {
        "user_id": mara.pk,
        "method": "passkey",
        "verified_at": int(timezone.now().timestamp()) - 301,
    }
    session.save()
    expired = client.post(reverse("account-email-change"), {"new_email": "mara.exp@example.test"})
    assert expired.status_code == 200
    assert not LoginEmailChangeRequest.objects.filter(user=mara, new_email="mara.exp@example.test").exists()

    # Cross-user proof is rejected.
    session = client.session
    session["login_email_change_reauth"] = {
        "user_id": other.pk,
        "method": "passkey",
        "verified_at": int(timezone.now().timestamp()),
    }
    session.save()
    cross = client.post(reverse("account-email-change"), {"new_email": "mara.cross@example.test"})
    assert cross.status_code == 200
    assert not LoginEmailChangeRequest.objects.filter(user=mara, new_email="mara.cross@example.test").exists()


# ---------------------------------------------------------------------------
# 4. Request creation, normalization, conflicts & competing requests
# ---------------------------------------------------------------------------


def test_profile_preserves_no_email_input_and_links_to_email_change_page(client):
    user = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(user)

    profile = client.get(reverse("own-profile"))
    assert profile.status_code == 200
    assert b'name="email"' not in profile.content
    assert b"mara.muster@example.test" in profile.content
    assert reverse("account-email-change").encode() in profile.content


def test_url_routes_match_contract():
    assert reverse("account-email-change") == "/account/email/"
    assert reverse("account-email-change-cancel") == "/account/email/cancel/"
    assert reverse("account-email-change-passkey-options") == "/account/email/reauth/passkey/options/"
    assert reverse("account-email-change-passkey-verify") == "/account/email/reauth/passkey/verify/"
    assert reverse("account-email-change-confirm", kwargs={"token": "tok"}) == "/account/email/confirm/tok/"


def test_email_normalization_and_same_address_rejection(client):
    from billing.models import LoginEmailChangeRequest

    user = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(user)

    same = client.post(
        reverse("account-email-change"),
        {"new_email": "  MARA.Muster@example.test  ", "current_password": "mara-pass-123"},
    )
    assert same.status_code == 200
    assert not LoginEmailChangeRequest.objects.exists()

    ok = client.post(
        reverse("account-email-change"),
        {"new_email": "  Mara.Neu@EXAMPLE.test  ", "current_password": "mara-pass-123"},
    )
    assert ok.status_code == 302
    req = LoginEmailChangeRequest.objects.get(user=user)
    assert req.new_email == "mara.neu@example.test"


@pytest.mark.parametrize(
    "other_kwargs",
    [
        {"username": "other-user", "email": "Mara.Neu@example.test"},
        {"username": "mara.neu@EXAMPLE.test", "email": "other@example.test"},
    ],
)
def test_case_insensitive_conflict_against_other_user_email_or_username_rejected_at_request(client, other_kwargs):
    from billing.models import LoginEmailChangeRequest

    UserFactory(**other_kwargs)
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)

    resp = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    assert resp.status_code == 200
    assert not LoginEmailChangeRequest.objects.exists()


@pytest.mark.parametrize("conflict_field", ["email", "username"])
def test_conflict_introduced_between_request_and_confirm_fails_closed(client, conflict_field):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    other = UserFactory(username="other", email="other@example.test")
    client.force_login(mara)

    confirm_path, _token = _request_change_and_activate(client, mara, "mara.neu@example.test")
    setattr(other, conflict_field, "MARA.NEU@example.test")
    other.save(update_fields=[conflict_field])

    resp = client.post(confirm_path)
    assert resp.status_code == 400
    mara.refresh_from_db()
    other.refresh_from_db()
    assert mara.email == "mara.muster@example.test"
    assert getattr(other, conflict_field) == "MARA.NEU@example.test"


def test_competing_requests_supersede_previous_and_db_enforces_single_active_per_user(client):
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)

    first_confirm_path, _ = _request_change_and_activate(client, mara, "mara.first@example.test")
    first_req = LoginEmailChangeRequest.objects.get(user=mara, new_email="mara.first@example.test")

    second_confirm_path, _ = _request_change_and_activate(client, mara, "mara.second@example.test")
    first_req.refresh_from_db()
    assert first_req.cancelled_at is not None
    assert first_req.token_digest is None

    # Older token no longer works.
    assert client.post(first_confirm_path).status_code == 400
    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"

    # DB partial unique constraint prevents a second active row for the same user.
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            LoginEmailChangeRequest.objects.create(
                user=mara,
                previous_email=mara.email,
                new_email="mara.dup@example.test",
                account_state_fingerprint="fp-dup",
            )

    # Newer request still confirms cleanly.
    assert client.post(second_confirm_path).status_code == 302
    mara.refresh_from_db()
    assert mara.email == "mara.second@example.test"


def test_explicit_cancel_invalidates_pending_request_and_keeps_old_email(client):
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)

    confirm_path, _ = _request_change_and_activate(client, mara, "mara.neu@example.test")
    cancel = client.post(reverse("account-email-change-cancel"))
    assert cancel.status_code == 302

    req = LoginEmailChangeRequest.objects.get(user=mara)
    assert req.cancelled_at is not None
    assert req.token_digest is None
    assert client.post(confirm_path).status_code == 400
    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"


def test_request_rate_limit_hits_429_after_five_requests_in_15_minutes(client):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)

    for idx in range(5):
        resp = client.post(
            reverse("account-email-change"),
            {"new_email": f"mara.{idx}@example.test", "current_password": "mara-pass-123"},
        )
        assert resp.status_code == 302

    blocked = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.6@example.test", "current_password": "mara-pass-123"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1


# ---------------------------------------------------------------------------
# 5. Mail outbox, failed delivery & privacy isolation
# ---------------------------------------------------------------------------


def test_outbox_stores_placeholder_and_no_raw_token_before_activation(client):
    from billing.login_email_change import LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)

    resp = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    assert resp.status_code == 302

    req = LoginEmailChangeRequest.objects.get(user=mara)
    assert req.token_digest is None
    batch = EmailBatch.objects.get(kind=EmailBatch.Kind.EMAIL_CHANGE)
    delivery = EmailDelivery.objects.get(batch=batch, login_email_change=req)
    assert delivery.recipient_email == "mara.neu@example.test"
    assert LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER in delivery.body_text
    assert LOGIN_EMAIL_CHANGE_TOKEN_PLACEHOLDER in batch.body

    mail.outbox.clear()
    _deliver_outbox(expected_sent=1, expected_failed=0)
    raw_token = _extract_token(_extract_confirm_path(mail.outbox[0].body))

    req.refresh_from_db()
    delivery.refresh_from_db()
    batch.refresh_from_db()
    assert req.token_digest is not None
    assert req.token_digest != raw_token
    assert raw_token not in delivery.body_text
    assert raw_token not in batch.body


def test_transient_smtp_4xx_retries_delivery_with_backoff_and_keeps_email(client):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    delivery = EmailDelivery.objects.get(batch__kind=EmailBatch.Kind.EMAIL_CHANGE)
    before = timezone.now()

    backend = _FailingEmailBackend(smtplib.SMTPResponseException(450, b"Temporary failure"))
    result = send_due_email_deliveries(connection=backend)
    assert result.retried == 1
    assert result.failed == 0

    delivery.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.PENDING
    assert delivery.next_attempt_at > before
    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"


def test_permanent_smtp_5xx_fails_delivery_invalidates_request_and_hints_profile(client):
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    req = LoginEmailChangeRequest.objects.get(user=mara)
    delivery = EmailDelivery.objects.get(login_email_change=req)

    backend = _FailingEmailBackend(smtplib.SMTPResponseException(550, b"Mailbox unavailable"))
    result = send_due_email_deliveries(connection=backend)
    assert result.failed == 1

    delivery.refresh_from_db()
    req.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.FAILED
    assert req.token_digest is None
    assert req.cancelled_at is not None
    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"

    profile = client.get(reverse("own-profile"))
    assert profile.status_code == 200
    body = profile.content.decode()
    assert "fehlgeschlagen" in body.lower() or "nicht zugestellt" in body.lower()


def test_ambiguous_error_after_token_activation_marks_delivery_failed_without_retry(client):
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    req = LoginEmailChangeRequest.objects.get(user=mara)
    delivery = EmailDelivery.objects.get(login_email_change=req)

    backend = _FailingEmailBackend(OSError("Connection dropped after DATA"))
    result = send_due_email_deliveries(connection=backend)
    assert result.failed == 1
    assert result.retried == 0

    delivery.refresh_from_db()
    req.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.FAILED
    assert req.token_digest is not None  # Activated before ambiguous socket drop.


def test_admin_email_views_exclude_email_change_batches_and_deliveries(client):
    admin = UserFactory(username="admin-mail", email="admin@example.test", is_staff=True, is_superuser=True)
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    batch = EmailBatch.objects.get(kind=EmailBatch.Kind.EMAIL_CHANGE)
    delivery = EmailDelivery.objects.get(batch=batch)
    delivery.status = EmailDelivery.Status.FAILED
    delivery.save(update_fields=["status", "updated_at"])

    client.force_login(admin)
    settings_page = client.get(reverse("email-settings"))
    assert settings_page.status_code == 200
    assert batch not in settings_page.context["recent_batches"]
    assert b"mara.neu@example.test" not in settings_page.content

    assert client.get(reverse("email-batch-detail", kwargs={"batch_id": batch.pk})).status_code == 404
    assert client.post(reverse("email-delivery-retry", kwargs={"delivery_id": delivery.pk})).status_code == 404


def test_retention_cleanup_deletes_terminal_requests_and_orphan_batches_only():
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test")
    now = timezone.now()

    active_req = LoginEmailChangeRequest.objects.create(
        user=mara,
        previous_email=mara.email,
        new_email="active@example.test",
        account_state_fingerprint="fp-active",
        expires_at=now - timedelta(hours=1),
    )
    active_batch = EmailBatch.objects.create(
        kind=EmailBatch.Kind.EMAIL_CHANGE,
        subject="Confirm active",
        body="Body",
    )
    EmailDelivery.objects.create(
        batch=active_batch,
        login_email_change=active_req,
        recipient_email="active@example.test",
        dedupe_key="email-change:active",
        subject="Confirm active",
        body_text="Body",
        status=EmailDelivery.Status.PENDING,
    )

    expired_req = LoginEmailChangeRequest.objects.create(
        user=UserFactory(username="exp", email="exp@example.test"),
        previous_email="exp@example.test",
        new_email="exp.neu@example.test",
        account_state_fingerprint="fp-exp",
        expires_at=now - timedelta(hours=2),
    )
    expired_batch = EmailBatch.objects.create(
        kind=EmailBatch.Kind.EMAIL_CHANGE,
        subject="Confirm expired",
        body="Body",
    )
    EmailDelivery.objects.create(
        batch=expired_batch,
        login_email_change=expired_req,
        recipient_email="exp.neu@example.test",
        dedupe_key="email-change:exp",
        subject="Confirm expired",
        body_text="Body",
        status=EmailDelivery.Status.SENT,
    )

    orphan_batch = EmailBatch.objects.create(
        kind=EmailBatch.Kind.EMAIL_CHANGE,
        subject="Orphan",
        body="Body",
    )

    cleanup_sensitive_records(now=now, include_sessions=False)

    assert LoginEmailChangeRequest.objects.filter(pk=active_req.pk).exists()
    assert not LoginEmailChangeRequest.objects.filter(pk=expired_req.pk).exists()
    assert not EmailBatch.objects.filter(pk=orphan_batch.pk).exists()
    assert not EmailBatch.objects.filter(pk=expired_batch.pk).exists()


# ---------------------------------------------------------------------------
# 6. Token confirmation, replay, expiry, CSRF, log redaction, session, roles & recovery
# ---------------------------------------------------------------------------


def test_confirmation_headers_and_get_never_mutates(client):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    confirm_path, _ = _request_change_and_activate(client, mara, "mara.neu@example.test")

    for path in (confirm_path, reverse("account-email-change-confirm", kwargs={"token": "invalid-tok"})):
        resp = client.get(path)
        assert resp.headers.get("Cache-Control") == "no-store"
        assert resp.headers.get("Referrer-Policy") == "strict-origin"

    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"


def test_confirmation_post_requires_csrf_token(client):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    confirm_path, _ = _request_change_and_activate(client, mara, "mara.neu@example.test")

    csrf_client = Client(enforce_csrf_checks=True)
    resp = csrf_client.post(confirm_path)
    assert resp.status_code == 403
    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"


def test_invalid_expired_used_cancelled_and_stale_fingerprint_tokens_return_400(client, settings):
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)

    # Invalid token
    bad = client.post(reverse("account-email-change-confirm", kwargs={"token": "does-not-exist"}))
    assert bad.status_code == 400
    assert bad.headers.get("Cache-Control") == "no-store"
    assert bad.headers.get("Referrer-Policy") == "strict-origin"

    # Expired token
    exp_path, _ = _request_change_and_activate(client, mara, "mara.exp@example.test")
    req = LoginEmailChangeRequest.objects.get(user=mara, new_email="mara.exp@example.test")
    req.expires_at = timezone.now() - timedelta(seconds=1)
    req.save(update_fields=["expires_at", "updated_at"])
    assert client.post(exp_path).status_code == 400

    # Stale account_state_fingerprint after password change
    fp_path, _ = _request_change_and_activate(client, mara, "mara.fp@example.test")
    mara.set_password("new-password-456")
    mara.save(update_fields=["password"])
    assert client.post(fp_path).status_code == 400
    mara.refresh_from_db()
    assert mara.email == "mara.muster@example.test"

    # Used token (replay); direct set_password invalidates the session auth hash.
    client.force_login(mara)
    ok_path, _ = _request_change_and_activate(client, mara, "mara.ok@example.test", password="new-password-456")
    assert client.post(ok_path).status_code == 302
    assert client.post(ok_path).status_code == 400


def test_logged_in_different_user_cannot_confirm_or_consume_token(client):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    other = UserFactory(username="other", email="other@example.test", password="other-pass-123")
    client.force_login(mara)
    confirm_path, _ = _request_change_and_activate(client, mara, "mara.neu@example.test")

    client.force_login(other)
    wrong_user = client.post(confirm_path)
    assert wrong_user.status_code in {400, 403}
    mara.refresh_from_db()
    other.refresh_from_db()
    assert mara.email == "mara.muster@example.test"
    assert other.email == "other@example.test"

    # Target user can still confirm afterwards.
    client.force_login(mara)
    ok = client.post(confirm_path)
    assert ok.status_code == 302
    mara.refresh_from_db()
    assert mara.email == "mara.neu@example.test"


def test_guest_cannot_confirm_after_account_becomes_externally_managed(client):
    from billing.models import LoginEmailChangeRequest

    user = UserFactory(email="bisher@example.test", password="mara-pass-123")
    client.force_login(user)
    path, token = _request_change_and_activate(client, user, "neu@example.test")
    client.logout()
    UserProfile.objects.update_or_create(user=user, defaults={"external_identity_managed": True})
    before = LoginEmailChangeRequest.objects.values().get(user=user)
    deliveries = EmailDelivery.objects.count()

    response = client.post(path)
    assert response.status_code == 403
    assert response["Referrer-Policy"] == "strict-origin"
    assert "no-store" in response["Cache-Control"]
    html = response.content.decode()
    assert f'href="{reverse("login")}"' in html
    assert token not in html and user.email not in html and "neu@example.test" not in html
    assert LoginEmailChangeRequest.objects.values().get(user=user) == before
    assert EmailDelivery.objects.count() == deliveries
    user.refresh_from_db()
    assert user.email == "bisher@example.test"


def test_unauthenticated_confirm_redirects_to_login_and_switches_email(client):
    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    confirm_path, _ = _request_change_and_activate(client, mara, "mara.neu@example.test")

    client.logout()
    resp = client.post(confirm_path)
    assert resp.status_code == 302
    assert urlsplit(resp["Location"]).path == reverse("login")
    mara.refresh_from_db()
    assert mara.email == "mara.neu@example.test"


def test_authenticated_confirm_cycles_session_preserves_privileges_notifies_old_email_and_invalidates_recovery(client):
    group = Group.objects.create(name=ADMIN_GROUP)
    mara = UserFactory(
        username="mara",
        email="mara.muster@example.test",
        password="mara-pass-123",
        is_staff=True,
        is_superuser=False,
    )
    mara.groups.add(group)
    cred = _create_passkey(mara, credential_id=b"cred-keep-me")
    original_password_hash = mara.password

    # Queue a pending password-recovery token for the old email.
    client.post(reverse("account-recovery-request"), {"identifier": "mara.muster@example.test"})
    assert send_due_account_recovery_requests() == 1
    mail.outbox.clear()
    _deliver_outbox(expected_sent=1, expected_failed=0)
    old_recovery_path = urlsplit(mail.outbox[0].body.splitlines()[-1]).path
    assert AccountRecoveryToken.objects.filter(user=mara, kind=AccountRecoveryToken.Kind.USER_PASSWORD).exists()

    client.force_login(mara)
    confirm_path, _ = _request_change_and_activate(client, mara, "mara.neu@example.test")
    session_key_before = client.session.session_key

    mail.outbox.clear()
    resp = client.post(confirm_path)
    assert resp.status_code == 302
    assert urlsplit(resp["Location"]).path == reverse("own-profile")
    assert client.session[SESSION_KEY] == str(mara.pk)
    assert client.session.session_key != session_key_before

    mara.refresh_from_db()
    assert mara.email == "mara.neu@example.test"
    assert mara.username == "mara"
    assert mara.password == original_password_hash
    assert mara.is_staff is True
    assert mara.is_superuser is False
    assert list(mara.groups.values_list("name", flat=True)) == [ADMIN_GROUP]
    assert PasskeyCredential.objects.filter(pk=cred.pk, user=mara).exists()

    # Notice email sent to the previous address.
    _deliver_outbox(expected_sent=1, expected_failed=0)
    assert mail.outbox[0].to == ["mara.muster@example.test"]

    # Pending password recovery token was invalidated.
    recovery_token = AccountRecoveryToken.objects.get(user=mara, kind=AccountRecoveryToken.Kind.USER_PASSWORD)
    assert recovery_token.token_digest is None or recovery_token.used_at is not None
    assert client.get(old_recovery_path).status_code == 400

    # New recovery resolves new email and ignores old email.
    mail.outbox.clear()
    client.post(reverse("account-recovery-request"), {"identifier": "mara.muster@example.test"})
    send_due_account_recovery_requests()
    _deliver_outbox(expected_sent=0, expected_failed=0)
    assert len(mail.outbox) == 0

    client.post(reverse("account-recovery-request"), {"identifier": "mara.neu@example.test"})
    send_due_account_recovery_requests()
    _deliver_outbox(expected_sent=1, expected_failed=0)
    assert mail.outbox[0].to == ["mara.neu@example.test"]

    # Authentication works with the new email.
    assert authenticate(username="mara.neu@example.test", password="mara-pass-123") == mara
    assert authenticate(username="mara.muster@example.test", password="mara-pass-123") is None


def test_redact_recovery_secrets_redacts_login_email_confirm_token():
    raw = "POST /account/email/confirm/AbCdEf123456_secret/ HTTP/1.1"
    assert redact_recovery_secrets(raw) == "POST /account/email/confirm/[REDACTED]/ HTTP/1.1"
    assert "AbCdEf123456_secret" not in redact_recovery_secrets(
        "https://app.example.test/account/email/confirm/AbCdEf123456_secret?x=1"
    )


def test_confirm_lock_singleton_and_double_confirm_single_winner(client):
    from billing.models import LoginEmailChangeLock, LoginEmailChangeRequest

    lock, _created = LoginEmailChangeLock.objects.get_or_create(pk=1)
    assert lock.pk == 1

    mara = UserFactory(username="mara", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    confirm_path, _token = _request_change_and_activate(client, mara, "mara.neu@example.test")

    first = client.post(confirm_path)
    second = client.post(confirm_path)
    assert first.status_code == 302
    assert second.status_code == 400

    req = LoginEmailChangeRequest.objects.get(user=mara, new_email="mara.neu@example.test")
    assert req.used_at is not None
    assert req.token_digest is None
    mara.refresh_from_db()
    assert mara.email == "mara.neu@example.test"


@PASSKEY_SETTINGS
def test_passkey_reauth_proof_bound_to_credential_and_account_state(client):
    from webauthn.helpers import bytes_to_base64url

    from billing.login_email_change import account_state_fingerprint
    from billing.models import LoginEmailChangeRequest
    from billing.passkeys import begin_passkey_reauthentication, finish_passkey_reauthentication

    mara = UserFactory(username="mara-bind", email="mara.muster@example.test")
    mara.set_unusable_password()
    mara.save(update_fields=["password"])
    used_cred = _create_passkey(mara, credential_id=b"cred-mara-used", name="Used Key")
    _create_passkey(mara, credential_id=b"cred-mara-backup", name="Backup Key")
    client.force_login(mara)

    # 1. Deleting the verifying credential while another passkey remains invalidates the proof.
    session = client.session
    begin_passkey_reauthentication(mara, session)
    with patch(
        "billing.passkeys.verify_authentication_response",
        return_value=_fake_verified_assertion(bytes(used_cred.credential_id)),
    ):
        finish_passkey_reauthentication(
            mara,
            session,
            {"id": bytes_to_base64url(bytes(used_cred.credential_id))},
        )
    proof = session["login_email_change_reauth"]
    assert proof["credential_id"] == used_cred.pk
    assert proof["account_state_fingerprint"] == account_state_fingerprint(mara)
    session.save()

    used_cred.delete()
    revoked_resp = client.post(reverse("account-email-change"), {"new_email": "mara.revoked@example.test"})
    assert revoked_resp.status_code == 200
    assert not LoginEmailChangeRequest.objects.filter(user=mara).exists()

    # 2. Changing account state (email) after passkey reauth invalidates the proof.
    remaining_cred = PasskeyCredential.objects.get(user=mara)
    session = client.session
    begin_passkey_reauthentication(mara, session)
    with patch(
        "billing.passkeys.verify_authentication_response",
        return_value=_fake_verified_assertion(bytes(remaining_cred.credential_id), new_sign_count=3),
    ):
        finish_passkey_reauthentication(
            mara,
            session,
            {"id": bytes_to_base64url(bytes(remaining_cred.credential_id))},
        )
    session.save()

    mara.email = "mara.changed@example.test"
    mara.save(update_fields=["email"])
    stale_resp = client.post(reverse("account-email-change"), {"new_email": "mara.stale@example.test"})
    assert stale_resp.status_code == 200
    assert not LoginEmailChangeRequest.objects.filter(user=mara).exists()


def test_unauthenticated_confirm_and_invalid_pages_load_own_profile_css(client):
    mara = UserFactory(username="mara-css", email="mara.muster@example.test", password="mara-pass-123")
    client.force_login(mara)
    confirm_path, _token = _request_change_and_activate(client, mara, "mara.neu@example.test")

    client.logout()
    valid_page = client.get(confirm_path)
    assert valid_page.status_code == 200
    assert valid_page.headers.get("Cache-Control") == "no-store"
    assert valid_page.headers.get("Referrer-Policy") == "strict-origin"
    assert b"billing/own-profile.css" in valid_page.content

    invalid_page = client.get(reverse("account-email-change-confirm", kwargs={"token": "invalid-anon"}))
    assert invalid_page.status_code == 400
    assert invalid_page.headers.get("Cache-Control") == "no-store"
    assert invalid_page.headers.get("Referrer-Policy") == "strict-origin"
    assert b"billing/own-profile.css" in invalid_page.content


def test_delivery_error_on_activation_conflict_cancels_request_and_shows_profile_hint(client):
    from billing.models import LoginEmailChangeRequest

    mara = UserFactory(username="mara-conflict", email="mara.muster@example.test", password="mara-pass-123")
    other = UserFactory(username="other-conflict", email="other@example.test")
    client.force_login(mara)

    resp = client.post(
        reverse("account-email-change"),
        {"new_email": "mara.neu@example.test", "current_password": "mara-pass-123"},
    )
    assert resp.status_code == 302
    req = LoginEmailChangeRequest.objects.get(user=mara, new_email="mara.neu@example.test")
    delivery = EmailDelivery.objects.get(login_email_change=req)

    # Another user claims the target address before the outbox worker activates the token.
    other.email = "mara.neu@example.test"
    other.save(update_fields=["email"])

    _deliver_outbox(expected_sent=0, expected_failed=1)
    delivery.refresh_from_db()
    req.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.FAILED
    assert delivery.last_error_code == "email_change_unavailable"
    assert req.cancelled_at is not None
    assert req.token_digest is None

    profile = client.get(reverse("own-profile"))
    assert profile.status_code == 200
    body = profile.content.decode()
    assert "fehlgeschlagen" in body.lower() or "nicht zugestellt" in body.lower()
    assert "ausstehend" not in body.lower()


@pytest.mark.parametrize(("enabled", "revoked"), [(True, False), (False, False), (True, True)])
@override_settings(
    ACCOUNT_RECOVERY_PUBLIC_ORIGIN="https://camp.example.test",
    HTTPS_ENABLED=True,
    CSRF_COOKIE_SECURE=True,
    SESSION_COOKIE_SECURE=True,
    ALLOWED_HOSTS=["camp.example.test", "testserver"],
    PASSKEY_RP_ID="",
    PASSKEY_ORIGIN="",
)
def test_login_email_passkey_reauth_respects_operator_decision(client, settings, enabled, revoked):
    from webauthn.helpers import bytes_to_base64url

    from billing.models import LoginEmailChangeRequest, OperatorPolicy
    from billing.operator_policy import fingerprint

    settings.PASSKEY_ENABLED = not enabled or revoked
    user = UserFactory(email="account@example.test")
    credential = _create_passkey(user)
    OperatorPolicy.objects.create(
        section="passkeys",
        enabled=enabled,
        actor_id=user.pk,
        rp_name="Musterlager",
        binding=fingerprint("camp.example.test", settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN),
    )
    client.force_login(user)
    options = client.post(reverse("account-email-change-passkey-options"), secure=True)
    if not enabled:
        assert options.status_code == 403
        return
    assert options.status_code == 200
    with patch(
        "billing.passkeys.verify_authentication_response",
        return_value=_fake_verified_assertion(bytes(credential.credential_id)),
    ):
        verified = client.post(
            reverse("account-email-change-passkey-verify"),
            data=json.dumps({"id": bytes_to_base64url(bytes(credential.credential_id))}),
            content_type="application/json",
            secure=True,
        )
    assert verified.status_code == 200
    if revoked:
        OperatorPolicy.objects.create(section="passkeys", enabled=False, actor_id=user.pk)
    submitted = client.post(reverse("account-email-change"), {"new_email": "new@example.test"}, secure=True)
    if revoked:
        assert submitted.status_code == 200
        assert not LoginEmailChangeRequest.objects.filter(user=user).exists()
        return
    assert submitted.status_code == 302
    assert LoginEmailChangeRequest.objects.get(user=user).reauth_method == "passkey"
