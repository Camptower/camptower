"""Tests for Wave 4 PQC 256-bit crypto hygiene, WebPush minimization, and personal PIN hardening."""

from __future__ import annotations

import base64
import io
import json
import logging
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone
from django.utils.crypto import salted_hmac

from billing.account_recovery import RecoveryPinForm
from billing.email_credentials import (
    EMAIL_CREDENTIAL_V2_PREFIX,
    EmailCredentialError,
    _legacy_fernet,
    decrypt_email_password,
    decrypt_email_password_with_status,
    encrypt_email_password,
    is_v2_email_password_token,
)
from billing.forms import (
    KioskFamilyMemberForm,
    KioskFamilyMemberPinForm,
    KioskLoginForm,
    KioskPinChangeForm,
    KioskSelfEnrollmentForm,
    ParticipantPinForm,
)
from billing.importers import (
    ImportPreviewTokenError,
    _derive_import_preview_v2_key,
    _import_preview_v2_aad,
    _legacy_import_preview_cipher,
    decode_import_preview_token,
    encode_import_preview_token,
    preview_participants,
    rows_to_payload,
)
from billing.models import (
    AccountRecoveryToken,
    AttendanceDay,
    EmailConfiguration,
    ParticipantFamilyMember,
    PushMessage,
    PushSubscription,
)
from billing.notifications import (
    PARTICIPANT_FEATURES,
    SECURITY_CATEGORY,
    WEBPUSH_MINIMIZED_CATEGORY_BODIES,
    send_due_push_messages,
)
from billing.recovery_tokens import RECOVERY_TOKEN_PLACEHOLDER, create_account_recovery_token
from billing.secret_settings import get_configured_secret_keys
from billing.views import _kiosk_attendance_fingerprint
from tests.factories import CampFactory, ParticipantFactory, UserFactory

PRIMARY_SECRET = "pqc-primary-secret-key-with-more-than-fifty-characters-11111"
ROTATED_SECRET = "pqc-rotated-secret-key-with-more-than-fifty-characters-22222"


def test_configured_secret_keys_normalize_fallbacks_and_read_current_settings(settings) -> None:
    settings.SECRET_KEY = "  primary secret  "
    settings.SECRET_KEY_FALLBACKS = []
    assert get_configured_secret_keys() == ("  primary secret  ", ())

    settings.SECRET_KEY = "primary secret"
    settings.SECRET_KEY_FALLBACKS = [
        " first fallback ",
        "",
        "   ",
        "primary secret",
        "first fallback",
        " second fallback ",
    ]
    assert get_configured_secret_keys() == (
        "primary secret",
        ("first fallback", "second fallback"),
    )

    settings.SECRET_KEY = "replacement primary"
    settings.SECRET_KEY_FALLBACKS = ["replacement fallback"]
    assert get_configured_secret_keys() == ("replacement primary", ("replacement fallback",))


# ---------------------------------------------------------------------------
# 1. SMTP credential encryption (AES-256-GCM v2, fallbacks, legacy v1, CLI)
# ---------------------------------------------------------------------------


def test_email_credentials_v2_round_trip_and_tamper_rejection(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []

    assert encrypt_email_password("") == ""
    assert decrypt_email_password_with_status("") == ("", False)
    assert decrypt_email_password("") == ""

    plaintext = "smtp-pqc-passwort-über-utf8-42"
    token_a = encrypt_email_password(plaintext)
    token_b = encrypt_email_password(plaintext)

    assert token_a.startswith(EMAIL_CREDENTIAL_V2_PREFIX)
    assert is_v2_email_password_token(token_a) is True
    assert token_a != token_b  # fresh random 12-byte nonce per call
    assert plaintext not in token_a

    assert decrypt_email_password(token_a) == plaintext
    assert decrypt_email_password_with_status(token_a) == (plaintext, False)

    # Flip one byte inside the authenticated payload.
    raw = bytearray(base64.urlsafe_b64decode(token_a[len(EMAIL_CREDENTIAL_V2_PREFIX) :].encode("ascii")))
    raw[-1] ^= 0x01
    tampered = EMAIL_CREDENTIAL_V2_PREFIX + base64.urlsafe_b64encode(bytes(raw)).decode("ascii")
    with pytest.raises(EmailCredentialError):
        decrypt_email_password_with_status(tampered)

    # Reject truncated v2 envelopes (< nonce 12 + GCM tag 16 = 28 bytes), empty payload, and non-url-safe base64.
    truncated = EMAIL_CREDENTIAL_V2_PREFIX + base64.urlsafe_b64encode(b"x" * 27).decode("ascii")
    for invalid_token in (truncated, EMAIL_CREDENTIAL_V2_PREFIX, "v2:!!!not-base64!!!", "v2:a+b/"):
        with pytest.raises(EmailCredentialError):
            decrypt_email_password_with_status(invalid_token)


def test_email_credentials_v2_fallback_key_sets_needs_reencryption(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []

    token = encrypt_email_password("rotated-smtp-secret")

    settings.SECRET_KEY = ROTATED_SECRET
    settings.SECRET_KEY_FALLBACKS = []
    with pytest.raises(EmailCredentialError):
        decrypt_email_password_with_status(token)

    settings.SECRET_KEY_FALLBACKS = [PRIMARY_SECRET]
    assert decrypt_email_password_with_status(token) == ("rotated-smtp-secret", True)
    assert decrypt_email_password(token) == "rotated-smtp-secret"


def test_email_credentials_legacy_v1_fernet_primary_and_fallback_require_reencryption(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []

    legacy_token = _legacy_fernet(PRIMARY_SECRET).encrypt(b"legacy-v1-smtp-secret").decode("ascii")
    assert is_v2_email_password_token(legacy_token) is False

    # Legacy token encrypted under current primary secret still flags needs_reencryption=True.
    assert decrypt_email_password_with_status(legacy_token) == ("legacy-v1-smtp-secret", True)
    assert decrypt_email_password(legacy_token) == "legacy-v1-smtp-secret"

    # Legacy token encrypted under a fallback secret also decrypts with needs_reencryption=True.
    settings.SECRET_KEY = ROTATED_SECRET
    settings.SECRET_KEY_FALLBACKS = [PRIMARY_SECRET]
    assert decrypt_email_password_with_status(legacy_token) == ("legacy-v1-smtp-secret", True)

    # Without the legacy secret, decryption fails cleanly.
    settings.SECRET_KEY_FALLBACKS = []
    with pytest.raises(EmailCredentialError):
        decrypt_email_password_with_status(legacy_token)


@pytest.mark.django_db
def test_reencrypt_email_credentials_command_handles_legacy_v1_and_dry_run_idempotently(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []

    secret_password = "super-secret-smtp-legacy-value-123"
    legacy_token = _legacy_fernet(PRIMARY_SECRET).encrypt(secret_password.encode("utf-8")).decode("ascii")

    config = EmailConfiguration.load()
    config.password_encrypted = legacy_token
    config.save(update_fields=["password_encrypted", "updated_at"])

    # --dry-run reports pending re-encryption without mutating DB or leaking password.
    dry_out = io.StringIO()
    call_command("reencrypt_email_credentials", "--dry-run", stdout=dry_out)
    assert "mode=dry_run already_current=0 reencrypted=1 skipped_empty=0 failed=0" in dry_out.getvalue()
    assert secret_password not in dry_out.getvalue()
    config.refresh_from_db()
    assert config.password_encrypted == legacy_token

    # Apply upgrades legacy v1 Fernet token to current primary v2 AES-256-GCM token.
    apply_out = io.StringIO()
    call_command("reencrypt_email_credentials", stdout=apply_out)
    assert "mode=apply already_current=0 reencrypted=1 skipped_empty=0 failed=0" in apply_out.getvalue()
    assert secret_password not in apply_out.getvalue()
    config.refresh_from_db()
    upgraded_token = config.password_encrypted
    upgraded_at = config.updated_at
    assert is_v2_email_password_token(upgraded_token) is True
    assert decrypt_email_password_with_status(upgraded_token) == (secret_password, False)

    # Second run is a clean idempotent no-op.
    second_out = io.StringIO()
    call_command("reencrypt_email_credentials", stdout=second_out)
    assert "mode=apply already_current=1 reencrypted=0 skipped_empty=0 failed=0" in second_out.getvalue()
    assert secret_password not in second_out.getvalue()
    config.refresh_from_db()
    assert config.password_encrypted == upgraded_token
    assert config.updated_at == upgraded_at


@pytest.mark.django_db
def test_reencrypt_email_credentials_command_upgrades_rotated_v2_and_skips_empty(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []

    # Empty password row is skipped without error.
    config = EmailConfiguration.load()
    config.password_encrypted = ""
    config.save(update_fields=["password_encrypted", "updated_at"])
    empty_out = io.StringIO()
    call_command("reencrypt_email_credentials", stdout=empty_out)
    assert "mode=apply already_current=0 reencrypted=0 skipped_empty=1 failed=0" in empty_out.getvalue()

    # Store v2 token under old secret, then rotate primary secret with fallback enabled.
    secret_password = "rotated-v2-smtp-secret-value-456"
    old_v2_token = encrypt_email_password(secret_password)
    config.password_encrypted = old_v2_token
    config.save(update_fields=["password_encrypted", "updated_at"])

    settings.SECRET_KEY = ROTATED_SECRET
    settings.SECRET_KEY_FALLBACKS = [PRIMARY_SECRET]

    dry_out = io.StringIO()
    call_command("reencrypt_email_credentials", "--dry-run", stdout=dry_out)
    assert "mode=dry_run already_current=0 reencrypted=1 skipped_empty=0 failed=0" in dry_out.getvalue()
    config.refresh_from_db()
    assert config.password_encrypted == old_v2_token

    apply_out = io.StringIO()
    call_command("reencrypt_email_credentials", stdout=apply_out)
    assert "mode=apply already_current=0 reencrypted=1 skipped_empty=0 failed=0" in apply_out.getvalue()
    assert secret_password not in apply_out.getvalue()
    config.refresh_from_db()
    assert config.password_encrypted != old_v2_token
    assert is_v2_email_password_token(config.password_encrypted) is True

    # Dropping SECRET_KEY_FALLBACKS proves the token is now encrypted under the new primary key.
    settings.SECRET_KEY_FALLBACKS = []
    assert decrypt_email_password_with_status(config.password_encrypted) == (secret_password, False)


@pytest.mark.django_db
def test_reencrypt_email_credentials_command_invalid_ciphertext_raises_without_leaking(settings, caplog) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []

    bad_ciphertext = "v2:corrupted-secret-sentinel-never-log"
    config = EmailConfiguration.load()
    config.password_encrypted = bad_ciphertext
    config.save(update_fields=["password_encrypted", "updated_at"])

    out = io.StringIO()
    with caplog.at_level(logging.ERROR, logger="billing.management.commands.reencrypt_email_credentials"):
        with pytest.raises(CommandError, match="nicht entschlüsselt"):
            call_command("reencrypt_email_credentials", stdout=out)

    assert "mode=apply already_current=0 reencrypted=0 skipped_empty=0 failed=1" in out.getvalue()
    assert bad_ciphertext not in out.getvalue()
    assert "corrupted-secret-sentinel-never-log" not in out.getvalue()
    assert any(
        record.message == "email_credential_reencryption_failed"
        and getattr(record, "error_type", None) == "EmailCredentialError"
        for record in caplog.records
    )
    assert all("corrupted-secret-sentinel-never-log" not in record.getMessage() for record in caplog.records)


# ---------------------------------------------------------------------------
# 2. Import preview tokens (AES-256-GCM v2, AAD binding, TTL/skew, fallbacks, legacy v1)
# ---------------------------------------------------------------------------


def _sample_import_rows():
    csv_data = (
        b"first_name,last_name,email,phone,birth_date,arrival_date,departure_date,hilfssatz,berufssatz\n"
        b"Ada,Lovelace,ada.import@example.test,+49170123456,2001-12-10,2026-08-01,2026-08-05,1,1\n"
    )
    rows = preview_participants(io.BytesIO(csv_data), "teilnehmer.csv")
    assert len(rows) == 1
    assert rows[0].valid is True
    return rows


def test_import_preview_token_v2_prefix_aad_binding_ttl_skew_fallbacks_and_tamper(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []
    rows = _sample_import_rows()
    issued_at = 1_800_000_000

    with patch("billing.importers.time.time", return_value=issued_at):
        token = encode_import_preview_token(rows, camp_id=10, user_id=20)

    assert token.startswith("v2:")
    assert "ada.import@example.test" not in token

    # Valid within TTL and exact TTL boundary.
    with patch("billing.importers.time.time", return_value=issued_at + 3600):
        decoded = decode_import_preview_token(token, camp_id=10, user_id=20, ttl_seconds=3600)
    assert len(decoded) == 1
    assert decoded[0].data["email"] == "ada.import@example.test"

    # Expired by 1 second -> rejected.
    with patch("billing.importers.time.time", return_value=issued_at + 3601):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(token, camp_id=10, user_id=20, ttl_seconds=3600)

    # Future clock-skew within 60s -> allowed; > 60s -> rejected.
    with patch("billing.importers.time.time", return_value=issued_at - 60):
        assert len(decode_import_preview_token(token, camp_id=10, user_id=20, ttl_seconds=3600)) == 1
    with patch("billing.importers.time.time", return_value=issued_at - 61):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(token, camp_id=10, user_id=20, ttl_seconds=3600)

    # Context binding via AAD rejects wrong camp_id or user_id.
    with patch("billing.importers.time.time", return_value=issued_at):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(token, camp_id=11, user_id=20)
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(token, camp_id=10, user_id=21)

    # Explicit AAD binding check: payload claims camp_id=10/user_id=20,
    # but ciphertext was authenticated with camp_id=99.
    forged_envelope = json.dumps(
        {"v": 2, "iat": issued_at, "camp_id": 10, "user_id": 20, "rows": rows_to_payload(rows)},
        cls=DjangoJSONEncoder,
        ensure_ascii=False,
    ).encode("utf-8")
    forged_nonce = b"\x01" * 12
    forged_ct = AESGCM(_derive_import_preview_v2_key(PRIMARY_SECRET)).encrypt(
        forged_nonce,
        forged_envelope,
        _import_preview_v2_aad(camp_id=99, user_id=20),
    )
    forged_token = "v2:" + base64.urlsafe_b64encode(forged_nonce + forged_ct).decode("ascii")
    with patch("billing.importers.time.time", return_value=issued_at):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(forged_token, camp_id=10, user_id=20)

    # Tampered and truncated v2 tokens fail cleanly.
    raw = bytearray(base64.urlsafe_b64decode(token[3:].encode("ascii")))
    raw[-1] ^= 0xFF
    tampered = "v2:" + base64.urlsafe_b64encode(bytes(raw)).decode("ascii")
    truncated = "v2:" + base64.urlsafe_b64encode(b"x" * 27).decode("ascii")
    with patch("billing.importers.time.time", return_value=issued_at):
        for bad in (tampered, truncated, "v2:", "v2:!!!", ""):
            with pytest.raises(ImportPreviewTokenError):
                decode_import_preview_token(bad, camp_id=10, user_id=20)

    # SECRET_KEY_FALLBACKS supports decryption after key rotation.
    settings.SECRET_KEY = ROTATED_SECRET
    settings.SECRET_KEY_FALLBACKS = []
    with patch("billing.importers.time.time", return_value=issued_at + 10):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(token, camp_id=10, user_id=20)

    settings.SECRET_KEY_FALLBACKS = [PRIMARY_SECRET]
    with patch("billing.importers.time.time", return_value=issued_at + 10):
        decoded_via_fallback = decode_import_preview_token(token, camp_id=10, user_id=20)
    assert decoded_via_fallback[0].data["email"] == "ada.import@example.test"


def test_import_preview_token_legacy_v1_multifernet_backward_compatibility(settings) -> None:
    settings.SECRET_KEY = PRIMARY_SECRET
    settings.SECRET_KEY_FALLBACKS = []
    rows = _sample_import_rows()
    issued_at = 1_800_000_000

    legacy_envelope = json.dumps(
        {"v": 1, "camp_id": 10, "user_id": 20, "rows": rows_to_payload(rows)},
        cls=DjangoJSONEncoder,
        ensure_ascii=False,
    ).encode("utf-8")
    legacy_token = (
        _legacy_import_preview_cipher().encrypt_at_time(legacy_envelope, current_time=issued_at).decode("ascii")
    )
    assert not legacy_token.startswith("v2:")

    # Valid v1 token decrypts under primary key and rotated fallback key.
    with patch("billing.importers.time.time", return_value=issued_at + 30):
        decoded = decode_import_preview_token(legacy_token, camp_id=10, user_id=20, ttl_seconds=3600)
    assert decoded[0].data["email"] == "ada.import@example.test"

    settings.SECRET_KEY = ROTATED_SECRET
    settings.SECRET_KEY_FALLBACKS = [PRIMARY_SECRET]
    with patch("billing.importers.time.time", return_value=issued_at + 30):
        decoded_fallback = decode_import_preview_token(legacy_token, camp_id=10, user_id=20, ttl_seconds=3600)
    assert decoded_fallback[0].data["email"] == "ada.import@example.test"

    # Expired v1 token is rejected.
    with patch("billing.importers.time.time", return_value=issued_at + 3601):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(legacy_token, camp_id=10, user_id=20, ttl_seconds=3600)

    # Wrong camp_id or user_id on v1 token is rejected.
    with patch("billing.importers.time.time", return_value=issued_at + 30):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(legacy_token, camp_id=99, user_id=20, ttl_seconds=3600)
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(legacy_token, camp_id=10, user_id=99, ttl_seconds=3600)


# ---------------------------------------------------------------------------
# 3. salted_hmac explicit SHA-256 on _kiosk_attendance_fingerprint
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_kiosk_attendance_fingerprint_uses_explicit_sha256_salted_hmac() -> None:
    camp = CampFactory(starts_on=date(2026, 8, 1), ends_on=date(2026, 8, 5))
    participant = ParticipantFactory(
        camp=camp,
        first_name="Ada",
        last_name="Lovelace",
        attendance_tracking_enabled=True,
    )
    AttendanceDay.objects.create(
        participant=participant,
        date=date(2026, 8, 2),
        is_present=True,
        comment="Frühanreise",
    )

    expected_state = "True|2026-08-02:True:Frühanreise"
    expected_sha256 = salted_hmac(
        "billing.kiosk-checkin-attendance-fingerprint",
        expected_state,
        algorithm="sha256",
    ).hexdigest()
    legacy_sha1 = salted_hmac(
        "billing.kiosk-checkin-attendance-fingerprint",
        expected_state,
        algorithm="sha1",
    ).hexdigest()

    actual = _kiosk_attendance_fingerprint(participant)
    assert actual == expected_sha256
    assert actual != legacy_sha1
    assert len(actual) == 64


# ---------------------------------------------------------------------------
# 4. WebPush wire payload minimization (preserve DB snapshot & recovery URLs)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("category", "detailed_body"),
    [
        ("expenses_admin", "Ada Lovelace hat eine Auslage über 42,50 € eingereicht."),
        ("enrollments_admin", "Ada Lovelace wartet für Sommerlager auf Freigabe."),
        ("expense_status", "Deine Auslage über 42,50 € wurde genehmigt."),
        ("booking_links", "Grace Hopper hat Wasser für Ada Lovelace über 3,50 € gebucht."),
        ("shifts", "Ada Lovelace wurde dem Mittagsdienst für 12:00 Uhr zugewiesen."),
    ],
)
@patch("billing.notifications.webpush")
def test_webpush_wire_payload_minimizes_sensitive_categories_while_preserving_db_body(
    webpush,
    category: str,
    detailed_body: str,
    settings,
) -> None:
    settings.WEB_PUSH_ENABLED = True
    feature_id = PARTICIPANT_FEATURES.get(category, "")
    camp = None
    if feature_id:
        camp = CampFactory(is_active=True)
        participant = ParticipantFactory(camp=camp)
        subscription = PushSubscription.objects.create(
            participant=participant,
            endpoint=f"https://push.example.test/{category}",
            p256dh="key",
            auth="secret",
            categories=[category],
        )
    else:
        user = UserFactory(is_staff=True, is_superuser=True)
        subscription = PushSubscription.objects.create(
            user=user,
            endpoint=f"https://push.example.test/{category}",
            p256dh="key",
            auth="secret",
            categories=[category],
        )
    message = PushMessage.objects.create(
        subscription=subscription,
        category=category,
        title="CampTower Hinweis",
        body=detailed_body,
        target_url="/kiosk/" if feature_id else "/camps/",
        dedupe_key=f"pqc-min:{category}",
        scheduled_for=timezone.now() - timedelta(seconds=1),
        camp=camp,
        feature_id=feature_id,
    )

    result = send_due_push_messages()

    assert result.sent == 1
    webpush.assert_called_once()
    wire_payload = json.loads(webpush.call_args.kwargs["data"])
    wire_body = wire_payload["body"]
    assert wire_body == WEBPUSH_MINIMIZED_CATEGORY_BODIES[category]
    assert "Ada Lovelace" not in wire_body
    assert "Grace Hopper" not in wire_body
    assert "42,50" not in wire_body
    assert "3,50" not in wire_body
    assert "€" not in wire_body

    # Database PushMessage.body keeps the full detailed snapshot unchanged.
    message.refresh_from_db()
    assert message.body == detailed_body


@pytest.mark.django_db
@patch("billing.notifications.webpush")
def test_webpush_preserves_account_security_body_and_recovery_url(webpush, settings) -> None:
    settings.WEB_PUSH_ENABLED = True
    user = UserFactory(email="recovery-push@example.test")
    subscription = PushSubscription.objects.create(
        user=user,
        endpoint="https://push.example.test/account-security",
        p256dh="key",
        auth="secret",
        categories=[SECURITY_CATEGORY],
    )
    recovery = create_account_recovery_token(kind=AccountRecoveryToken.Kind.USER_PASSWORD, owner=user)
    security_body = "Öffne den Einmal-Link zum Zurücksetzen deines Passworts."
    message = PushMessage.objects.create(
        subscription=subscription,
        account_recovery=recovery,
        category=SECURITY_CATEGORY,
        title="Passwort zurücksetzen",
        body=security_body,
        target_url=f"/account/recovery/confirm/{RECOVERY_TOKEN_PLACEHOLDER}/",
        dedupe_key="pqc-security-recovery",
        scheduled_for=timezone.now() - timedelta(seconds=1),
    )

    result = send_due_push_messages()

    assert result.sent == 1
    webpush.assert_called_once()
    wire_payload = json.loads(webpush.call_args.kwargs["data"])
    assert wire_payload["body"] == security_body
    assert wire_payload["url"].startswith("/account/recovery/confirm/")
    assert RECOVERY_TOKEN_PLACEHOLDER not in wire_payload["url"]
    assert len(wire_payload["url"].strip("/").split("/")[-1]) >= 20
    message.refresh_from_db()
    assert message.body == security_body


# ---------------------------------------------------------------------------
# 5. Personal kiosk PIN policy (Decision A3: 6-10 digits, legacy 4-digit login)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("invalid_pin", ["2468", "24680", "24681357901"])
def test_personal_kiosk_pin_forms_reject_4_5_and_11_digit_pins(invalid_pin: str) -> None:
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("753197")
    participant.pin.save()

    forms_to_check = [
        ParticipantPinForm({"pin": invalid_pin}),
        KioskPinChangeForm(
            {"current_pin": "753197", "pin": invalid_pin, "pin_repeat": invalid_pin},
            pin_record=participant.pin,
        ),
        KioskFamilyMemberPinForm({"pin": invalid_pin, "pin_repeat": invalid_pin}),
        KioskSelfEnrollmentForm(
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "pin": invalid_pin,
                "pin_repeat": invalid_pin,
            },
            camp=camp,
        ),
        KioskFamilyMemberForm(
            {
                "first_name": "Grace",
                "last_name": "Hopper",
                "role": ParticipantFamilyMember.Role.COMPANION,
                "pin": invalid_pin,
                "pin_repeat": invalid_pin,
            }
        ),
        RecoveryPinForm({"pin": invalid_pin, "pin_repeat": invalid_pin}),
    ]

    for form in forms_to_check:
        assert form.is_valid() is False, f"{type(form).__name__} unexpectedly accepted {invalid_pin!r}"
        assert "pin" in form.errors


@pytest.mark.django_db
def test_personal_kiosk_pin_forms_accept_nontrivial_6_digit_pin_and_reject_trivial_pins() -> None:
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp)
    participant.pin.set_pin("753197")
    participant.pin.save()

    valid_pin = "246813"
    valid_forms = [
        ParticipantPinForm({"pin": valid_pin}),
        KioskPinChangeForm(
            {"current_pin": "753197", "pin": valid_pin, "pin_repeat": valid_pin},
            pin_record=participant.pin,
        ),
        KioskFamilyMemberPinForm({"pin": valid_pin, "pin_repeat": valid_pin}),
        KioskSelfEnrollmentForm(
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "pin": valid_pin,
                "pin_repeat": valid_pin,
            },
            camp=camp,
        ),
        KioskFamilyMemberForm(
            {
                "first_name": "Grace",
                "last_name": "Hopper",
                "role": ParticipantFamilyMember.Role.COMPANION,
                "pin": valid_pin,
                "pin_repeat": valid_pin,
            }
        ),
        RecoveryPinForm({"pin": valid_pin, "pin_repeat": valid_pin}),
    ]
    for form in valid_forms:
        assert form.is_valid() is True, f"{type(form).__name__} failed with errors: {form.errors}"

    # Admin provisioning intentionally does not reject trivial 6-digit PINs.
    assert ParticipantPinForm({"pin": "123456"}).is_valid() is True

    # Self-service PIN forms reject trivial 6-digit PINs.
    for trivial_pin in ("123456", "000000"):
        pin_change_form = KioskPinChangeForm(
            {"current_pin": "753197", "pin": trivial_pin, "pin_repeat": trivial_pin},
            pin_record=participant.pin,
        )
        enrollment_form = KioskSelfEnrollmentForm(
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "pin": trivial_pin,
                "pin_repeat": trivial_pin,
            },
            camp=camp,
        )
        recovery_form = RecoveryPinForm({"pin": trivial_pin, "pin_repeat": trivial_pin})

        for form in (pin_change_form, enrollment_form, recovery_form):
            assert form.is_valid() is False, f"{type(form).__name__} unexpectedly accepted trivial PIN {trivial_pin!r}"
            assert "pin" in form.errors


@pytest.mark.django_db
def test_legacy_4_digit_pin_still_allows_kiosk_login_and_upgrade_to_6_digit_pin() -> None:
    camp = CampFactory(is_active=True)
    participant = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace")
    participant.pin.set_pin("2468")
    participant.pin.save()

    # Legacy 4-digit PIN still logs in via KioskLoginForm.
    login_form = KioskLoginForm({"participant": f"participant-{participant.pk}", "pin": "2468"})
    assert login_form.is_valid() is True, login_form.errors
    assert login_form.cleaned_data["participant"] == participant

    # Legacy 4-digit PIN is still accepted as current_pin when upgrading to a 6-digit PIN.
    upgrade_form = KioskPinChangeForm(
        {"current_pin": "2468", "pin": "864297", "pin_repeat": "864297"},
        pin_record=participant.pin,
    )
    assert upgrade_form.is_valid() is True, upgrade_form.errors
