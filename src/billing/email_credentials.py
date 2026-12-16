"""Authenticated encryption and legacy decryption helpers for stored SMTP passwords."""

from __future__ import annotations

import base64
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

EMAIL_CREDENTIAL_V2_PREFIX = "v2:"
EMAIL_CREDENTIAL_NONCE_SIZE = 12
EMAIL_CREDENTIAL_GCM_TAG_SIZE = 16
EMAIL_CREDENTIAL_AAD = b"camptower-smtp-password-v2"
EMAIL_CREDENTIAL_V2_HKDF_SALT = b"fliegerlager-email-configuration-v2"
EMAIL_CREDENTIAL_V2_HKDF_INFO = b"smtp-password-aes256gcm"
_LEGACY_EMAIL_CREDENTIAL_HKDF_SALT = b"fliegerlager-email-configuration-v1"
_LEGACY_EMAIL_CREDENTIAL_HKDF_INFO = b"smtp-password"
_EMAIL_CREDENTIAL_V2_MIN_BYTES = EMAIL_CREDENTIAL_NONCE_SIZE + EMAIL_CREDENTIAL_GCM_TAG_SIZE


class EmailCredentialError(ValueError):
    """Report that a stored SMTP credential cannot be decrypted."""


def _configured_email_secrets() -> tuple[str, tuple[str, ...]]:
    """Return the active primary secret and deduplicated fallback secrets."""
    primary = str(settings.SECRET_KEY)
    seen = {primary}
    fallbacks: list[str] = []
    for candidate in getattr(settings, "SECRET_KEY_FALLBACKS", ()):
        normalized = str(candidate).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        fallbacks.append(normalized)
    return primary, tuple(fallbacks)


def _derive_v2_key(secret: str) -> bytes:
    """Derive a 256-bit AES key from an application secret via HKDF-SHA256."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=EMAIL_CREDENTIAL_V2_HKDF_SALT,
        info=EMAIL_CREDENTIAL_V2_HKDF_INFO,
    ).derive(secret.encode("utf-8"))


def _legacy_fernet(secret: str) -> Fernet:
    """Build the legacy v1 Fernet cipher for decrypting pre-v2 SMTP passwords."""
    key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_LEGACY_EMAIL_CREDENTIAL_HKDF_SALT,
        info=_LEGACY_EMAIL_CREDENTIAL_HKDF_INFO,
    ).derive(secret.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(key))


def is_v2_email_password_token(token: str) -> bool:
    """Return whether ``token`` uses the versioned AES-256-GCM credential format."""
    return token.startswith(EMAIL_CREDENTIAL_V2_PREFIX)


def _decode_urlsafe_b64(encoded: str) -> bytes:
    """Strictly decode an ASCII base64url payload without ignoring invalid characters."""
    if not encoded or "+" in encoded or "/" in encoded:
        raise ValueError("Invalid base64url token")
    return base64.b64decode(
        encoded.replace("-", "+").replace("_", "/").encode("ascii"),
        validate=True,
    )


def encrypt_email_password(password: str) -> str:
    """Encrypt an SMTP password using AES-256-GCM keyed via HKDF-SHA256."""
    if not password:
        return ""
    primary, _fallbacks = _configured_email_secrets()
    nonce = secrets.token_bytes(EMAIL_CREDENTIAL_NONCE_SIZE)
    ciphertext = AESGCM(_derive_v2_key(primary)).encrypt(
        nonce,
        password.encode("utf-8"),
        EMAIL_CREDENTIAL_AAD,
    )
    return EMAIL_CREDENTIAL_V2_PREFIX + base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_email_password_with_status(token: str) -> tuple[str, bool]:
    """Decrypt a stored SMTP password and report whether re-encryption is needed.

    Returns:
        A ``(plaintext, needs_reencryption)`` tuple where ``needs_reencryption`` is
        ``True`` for legacy v1 Fernet tokens or v2 tokens encrypted under a fallback key.

    Raises:
        EmailCredentialError: If the token is malformed, tampered with, or encrypted
            under an unknown secret key.
    """
    if not token:
        return "", False

    primary, fallbacks = _configured_email_secrets()

    if is_v2_email_password_token(token):
        encoded = token[len(EMAIL_CREDENTIAL_V2_PREFIX) :]
        try:
            raw = _decode_urlsafe_b64(encoded)
        except ValueError as error:
            raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.") from error

        if len(raw) < _EMAIL_CREDENTIAL_V2_MIN_BYTES:
            raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.")

        nonce = raw[:EMAIL_CREDENTIAL_NONCE_SIZE]
        ciphertext = raw[EMAIL_CREDENTIAL_NONCE_SIZE:]

        try:
            plaintext_bytes = AESGCM(_derive_v2_key(primary)).decrypt(nonce, ciphertext, EMAIL_CREDENTIAL_AAD)
        except InvalidTag:
            pass
        else:
            try:
                return plaintext_bytes.decode("utf-8"), False
            except UnicodeDecodeError as error:
                raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.") from error

        for fallback_secret in fallbacks:
            try:
                plaintext_bytes = AESGCM(_derive_v2_key(fallback_secret)).decrypt(
                    nonce, ciphertext, EMAIL_CREDENTIAL_AAD
                )
            except InvalidTag:
                continue
            try:
                return plaintext_bytes.decode("utf-8"), True
            except UnicodeDecodeError as error:
                raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.") from error

        raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.")

    try:
        token_bytes = token.encode("ascii")
    except UnicodeEncodeError as error:
        raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.") from error

    for secret in (primary, *fallbacks):
        try:
            plaintext_bytes = _legacy_fernet(secret).decrypt(token_bytes)
        except InvalidToken:
            continue
        try:
            return plaintext_bytes.decode("utf-8"), True
        except UnicodeDecodeError as error:
            raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.") from error

    raise EmailCredentialError("Das gespeicherte SMTP-Passwort kann nicht entschlüsselt werden.")


def decrypt_email_password(token: str) -> str:
    """Decrypt a stored SMTP password.

    Raises:
        EmailCredentialError: If the token is invalid or the application secret changed.
    """
    plaintext, _needs_reencryption = decrypt_email_password_with_status(token)
    return plaintext
