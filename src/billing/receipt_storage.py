"""Encrypted filesystem storage, randomized filenames, and safe cleanup helpers for receipts."""

from __future__ import annotations

import logging
import os
import re
import secrets
import tempfile
from contextlib import suppress
from pathlib import Path, PurePosixPath
from typing import Any, Literal, cast

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.core.exceptions import SuspiciousOperation
from django.core.files.base import ContentFile, File
from django.core.files.storage import FileSystemStorage, Storage
from django.db.models import Q

logger = logging.getLogger(__name__)

RECEIPT_ENVELOPE_MAGIC = b"\x00CTENC\x01\x00"
RECEIPT_NONCE_SIZE = 12
RECEIPT_GCM_TAG_SIZE = 16
RECEIPT_ENVELOPE_OVERHEAD = len(RECEIPT_ENVELOPE_MAGIC) + RECEIPT_NONCE_SIZE + RECEIPT_GCM_TAG_SIZE
RECEIPT_AAD = b"camptower-receipt-v1"
RECEIPT_HKDF_SALT = b"camptower-receipt-storage-v1"
RECEIPT_HKDF_INFO = b"expense-receipt-aes256gcm"
RECEIPT_EXTENSION_PATTERN = re.compile(r"^\.[a-z0-9]{1,10}$")


class ReceiptDecryptionError(ValueError):
    """Report that a stored expense receipt payload cannot be decrypted or verified."""


def _derive_receipt_key(secret: str) -> bytes:
    """Derive a 256-bit AES key from an application secret via HKDF-SHA256."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=RECEIPT_HKDF_SALT,
        info=RECEIPT_HKDF_INFO,
    ).derive(secret.encode("utf-8"))


def _configured_receipt_secrets() -> tuple[str, tuple[str, ...]]:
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


def is_encrypted_receipt_payload(raw: bytes) -> bool:
    """Return whether ``raw`` carries the CampTower encrypted receipt envelope header."""
    return raw.startswith(RECEIPT_ENVELOPE_MAGIC)


def encrypt_receipt_bytes(plaintext: bytes, *, secret: str | None = None) -> bytes:
    """Encrypt raw receipt bytes using AES-256-GCM and a versioned envelope header."""
    key_secret = settings.SECRET_KEY if secret is None else secret
    nonce = secrets.token_bytes(RECEIPT_NONCE_SIZE)
    ciphertext = AESGCM(_derive_receipt_key(str(key_secret))).encrypt(nonce, plaintext, RECEIPT_AAD)
    return RECEIPT_ENVELOPE_MAGIC + nonce + ciphertext


def decrypt_receipt_bytes(raw: bytes) -> tuple[bytes, bool]:
    """Decrypt a stored receipt payload using the active or fallback secret keys.

    Legacy plaintext payloads without the envelope header remain readable so
    existing deployments stay operational while reporting ``needs_reencryption=True``.

    Returns:
        A ``(plaintext, needs_reencryption)`` tuple where ``needs_reencryption`` is
        ``True`` for unencrypted legacy files or envelopes encrypted with a fallback key.

    Raises:
        ReceiptDecryptionError: If the envelope header is present but truncated,
            tampered with, or encrypted under an unknown key.
    """
    if not is_encrypted_receipt_payload(raw):
        return raw, True

    if len(raw) < RECEIPT_ENVELOPE_OVERHEAD:
        raise ReceiptDecryptionError("Der gespeicherte Rechnungsbeleg ist beschädigt oder unvollständig.")

    nonce_end = len(RECEIPT_ENVELOPE_MAGIC) + RECEIPT_NONCE_SIZE
    nonce = raw[len(RECEIPT_ENVELOPE_MAGIC) : nonce_end]
    ciphertext = raw[nonce_end:]
    primary, fallbacks = _configured_receipt_secrets()

    try:
        return AESGCM(_derive_receipt_key(primary)).decrypt(nonce, ciphertext, RECEIPT_AAD), False
    except InvalidTag:
        pass

    for fallback_secret in fallbacks:
        try:
            return AESGCM(_derive_receipt_key(fallback_secret)).decrypt(nonce, ciphertext, RECEIPT_AAD), True
        except InvalidTag:
            continue

    raise ReceiptDecryptionError("Der gespeicherte Rechnungsbeleg konnte nicht entschlüsselt werden.")


def receipt_upload_to(instance: Any, filename: str) -> str:
    """Generate a non-identifying randomized storage path under ``receipts/``."""
    del instance
    suffix = PurePosixPath((filename or "").replace("\\", "/")).suffix.lower()
    safe_suffix = suffix if RECEIPT_EXTENSION_PATTERN.fullmatch(suffix) else ""
    return f"receipts/{secrets.token_hex(16)}{safe_suffix}"


def normalize_managed_receipt_path(raw_name: str) -> str | None:
    """Validate and normalize a relative receipt path confined under ``receipts/``.

    Returns ``None`` for empty values, absolute paths, NUL bytes, traversal
    segments, or paths outside the managed ``receipts/`` prefix.
    """
    if not raw_name or "\x00" in raw_name:
        return None
    if raw_name.startswith(("/", "\\")):
        return None
    posix_raw = raw_name.replace("\\", "/")
    parts = PurePosixPath(posix_raw).parts
    if any(part in {"", ".."} for part in parts):
        return None
    normalized = PurePosixPath(posix_raw).as_posix()
    if normalized == "receipts" or not normalized.startswith("receipts/"):
        return None
    remainder = normalized[len("receipts/") :]
    if not remainder or remainder == ".":
        return None
    return normalized


class EncryptedReceiptStorage(FileSystemStorage):
    """Filesystem storage that transparently encrypts and decrypts receipt files at rest."""

    def __init__(self) -> None:
        super().__init__(
            location=None,
            base_url=None,
            file_permissions_mode=None,
            directory_permissions_mode=None,
        )

    def _save(self, name: str, content: File) -> str:
        if hasattr(content, "seekable") and content.seekable():
            content.seek(0)
        raw_content = content.read()
        raw_bytes = raw_content.encode("utf-8") if isinstance(raw_content, str) else bytes(raw_content)
        encrypted_payload = encrypt_receipt_bytes(raw_bytes)
        return cast(str, cast(Any, super())._save(name, ContentFile(encrypted_payload)))

    def _open(self, name: str, mode: str = "rb") -> File:
        if "r" not in mode:
            return cast(File, cast(Any, super())._open(name, mode))
        with cast(File, cast(Any, super())._open(name, "rb")) as stored_file:
            raw = stored_file.read()
        plaintext, _needs_reencryption = decrypt_receipt_bytes(raw)
        if "b" not in mode:
            return ContentFile(plaintext.decode("utf-8"), name=name)
        return ContentFile(plaintext, name=name)

    def size(self, name: str) -> int:
        raw_size = super().size(name)
        with cast(File, cast(Any, super())._open(name, "rb")) as stored_file:
            header = stored_file.read(len(RECEIPT_ENVELOPE_MAGIC))
        if header == RECEIPT_ENVELOPE_MAGIC:
            return max(0, raw_size - RECEIPT_ENVELOPE_OVERHEAD)
        return raw_size


_receipt_storage = EncryptedReceiptStorage()


def get_receipt_storage() -> EncryptedReceiptStorage:
    """Return the shared encrypted receipt storage callable for model field deconstruction."""
    return _receipt_storage


def delete_receipt_if_unreferenced(
    receipt_name: str,
    *,
    storage: Storage | None = None,
    using: str = "default",
) -> bool:
    """Delete a managed receipt file only after verifying no Expense still references it.

    Returns ``True`` if a managed file was removed from storage, ``False`` otherwise.
    """
    normalized = normalize_managed_receipt_path(receipt_name)
    if normalized is None:
        return False

    from .models import Expense

    if Expense.objects.using(using).filter(Q(receipt=receipt_name) | Q(receipt=normalized)).exists():
        return False

    target_storage = storage or get_receipt_storage()
    deleted = False
    try:
        if target_storage.exists(normalized):
            target_storage.delete(normalized)
            deleted = True
        if receipt_name != normalized and target_storage.exists(receipt_name):
            target_storage.delete(receipt_name)
            deleted = True
    except (OSError, SuspiciousOperation) as error:
        logger.warning(
            "expense_receipt_delete_failed",
            extra={"error_type": type(error).__name__},
        )
        return False
    return deleted


def reencrypt_receipt_file(
    receipt_name: str,
    *,
    storage: EncryptedReceiptStorage | None = None,
    dry_run: bool = False,
) -> Literal["already_current", "encrypted_plaintext", "reencrypted_rotated", "missing", "skipped_invalid"]:
    """Re-encrypt a legacy plaintext or fallback-encrypted receipt onto the current primary key."""
    normalized = normalize_managed_receipt_path(receipt_name)
    if normalized is None:
        return "skipped_invalid"

    target_storage = storage or get_receipt_storage()
    storage_root = Path(target_storage.location).resolve()
    try:
        target_path = Path(target_storage.path(normalized))
    except SuspiciousOperation:
        return "skipped_invalid"

    if target_path.is_symlink():
        return "skipped_invalid"
    if not target_path.exists():
        return "missing"

    resolved_target = target_path.resolve()
    if not resolved_target.is_relative_to(storage_root) or not resolved_target.is_file():
        return "skipped_invalid"

    raw = resolved_target.read_bytes()
    plaintext, needs_reencryption = decrypt_receipt_bytes(raw)
    if not needs_reencryption:
        return "already_current"

    status: Literal["encrypted_plaintext", "reencrypted_rotated"] = (
        "reencrypted_rotated" if is_encrypted_receipt_payload(raw) else "encrypted_plaintext"
    )
    if dry_run:
        return status

    encrypted = encrypt_receipt_bytes(plaintext)
    fd, tmp_name = tempfile.mkstemp(prefix=".receipt-enc-", dir=resolved_target.parent)
    fd_open = True
    try:
        os.chmod(tmp_name, 0o600)
        view = memoryview(encrypted)
        written = 0
        while written < len(encrypted):
            written += os.write(fd, view[written:])
        os.fsync(fd)
        os.close(fd)
        fd_open = False
        os.replace(tmp_name, resolved_target)
    except Exception:
        if fd_open:
            os.close(fd)
        # Cleanup is best effort. Preserve the original storage error.
        with suppress(OSError):
            os.unlink(tmp_name)
        raise
    return status
