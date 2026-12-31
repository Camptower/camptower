from __future__ import annotations

import base64
import importlib
import io
import os
import re
import stat
import sys
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import transaction
from django.urls import reverse

from billing.importers import (
    ImportPreviewTokenError,
    decode_import_preview_token,
    encode_import_preview_token,
    preview_participants,
)
from billing.kjfp import build_kjfp_report
from billing.kjfp_export import kjfp_bundle_bytes
from billing.models import Expense, Participant
from billing.permissions import ADMIN_GROUP
from billing.receipt_storage import (
    RECEIPT_ENVELOPE_MAGIC,
    ReceiptDecryptionError,
    delete_receipt_if_unreferenced,
    is_encrypted_receipt_payload,
    normalize_managed_receipt_path,
    receipt_upload_to,
)
from tests.factories import CampFactory, GroupFactory, ParticipantFactory, SuperUserFactory, UserFactory


def _create_expense(
    *,
    camp=None,
    participant=None,
    filename: str = "Rechnung_Max_Mustermann.PDF",
    payload: bytes = b"%PDF-1.7\nsecret receipt body\n",
    status: str = Expense.Status.APPROVED,
    allocation_method: str = Expense.AllocationMethod.COST_CENTER,
    cost_center: str = Expense.CostCenter.MATERIALS,
) -> Expense:
    camp = camp or CampFactory()
    participant = participant or ParticipantFactory(camp=camp, birth_date=date(2010, 5, 1))
    return Expense.objects.create(
        camp=camp,
        participant=participant,
        category="Material",
        description="Verschlüsselter Beleg",
        amount=Decimal("25.00"),
        paid_on=date(2026, 7, 2),
        status=status,
        allocation_method=allocation_method,
        cost_center=cost_center,
        receipt=SimpleUploadedFile(filename, payload, content_type="application/pdf"),
    )


def test_receipt_upload_to_randomizes_name_and_strips_pii_or_unsafe_extensions() -> None:
    generated_pdf = receipt_upload_to(None, r"C:\Users\Max Mustermann\Rechnung_Max.PDF")
    assert re.fullmatch(r"receipts/[0-9a-f]{32}\.pdf", generated_pdf)
    assert "max" not in generated_pdf
    assert "rechnung" not in generated_pdf

    generated_unsafe = receipt_upload_to(None, "payload.tar.gz_invalid_long_extension!")
    assert re.fullmatch(r"receipts/[0-9a-f]{32}", generated_unsafe)

    assert normalize_managed_receipt_path("receipts/abc.pdf") == "receipts/abc.pdf"
    assert normalize_managed_receipt_path("receipts\\nested\\abc.pdf") == "receipts/nested/abc.pdf"
    assert normalize_managed_receipt_path("../etc/passwd") is None
    assert normalize_managed_receipt_path("receipts/../secret.txt") is None
    assert normalize_managed_receipt_path("/etc/passwd") is None
    assert normalize_managed_receipt_path("receipts") is None
    assert normalize_managed_receipt_path("other/file.pdf") is None
    assert normalize_managed_receipt_path("receipts/a\x00b.pdf") is None


@pytest.mark.django_db
def test_receipt_is_encrypted_at_rest_with_restricted_permissions_and_served_decrypted(
    client, settings, tmp_path
) -> None:
    settings.MEDIA_ROOT = tmp_path
    plaintext = b"%PDF-1.7\nConfidential Invoice #12345\n"
    expense = _create_expense(filename="Rechnung_Max_Mustermann.PDF", payload=plaintext)

    disk_path = Path(expense.receipt.path)
    raw_disk = disk_path.read_bytes()

    assert re.fullmatch(r"receipts/[0-9a-f]{32}\.pdf", expense.receipt.name)
    assert raw_disk.startswith(RECEIPT_ENVELOPE_MAGIC)
    assert is_encrypted_receipt_payload(raw_disk)
    assert b"%PDF-" not in raw_disk
    assert b"Confidential Invoice" not in raw_disk
    assert expense.receipt.size == len(plaintext)

    mode = stat.S_IMODE(disk_path.stat().st_mode)
    dir_mode = stat.S_IMODE(disk_path.parent.stat().st_mode)
    assert mode == 0o600
    assert dir_mode & 0o077 == 0

    editor = SuperUserFactory()
    client.force_login(editor)
    response = client.get(reverse("expense-receipt", args=[expense.pk]))

    assert response.status_code == 200
    assert int(response["Content-Length"]) == len(plaintext)
    assert b"".join(response.streaming_content) == plaintext

    report = build_kjfp_report(expense.camp)
    bundle = kjfp_bundle_bytes(report)
    with zipfile.ZipFile(io.BytesIO(bundle), "r") as archive:
        receipt_entries = [name for name in archive.namelist() if name.startswith("belege/")]
        assert len(receipt_entries) == 1
        assert archive.read(receipt_entries[0]) == plaintext


@pytest.mark.django_db
def test_media_url_route_is_not_exposed_even_in_debug_mode(client, settings, tmp_path) -> None:
    settings.DEBUG = True
    settings.MEDIA_ROOT = tmp_path
    expense = _create_expense()

    response = client.get(f"{settings.MEDIA_URL}{expense.receipt.name}")
    assert response.status_code == 404


@pytest.mark.django_db
def test_corrupted_ciphertext_and_wrong_key_fail_closed_without_crashing_kjfp_bundle(
    client, settings, tmp_path
) -> None:
    settings.MEDIA_ROOT = tmp_path
    plaintext = b"%PDF-1.7\nTamper test\n"
    expense = _create_expense(payload=plaintext)
    disk_path = Path(expense.receipt.path)

    tampered = bytearray(disk_path.read_bytes())
    tampered[-1] ^= 0xFF
    disk_path.write_bytes(bytes(tampered))

    # Unauthorized callers fail before decryption (no existence/decryption oracle).
    anon_resp = client.get(reverse("expense-receipt", args=[expense.pk]))
    assert anon_resp.status_code == 403

    non_editor = UserFactory(username="non-editor-tamper")
    client.force_login(non_editor)
    non_editor_resp = client.get(reverse("expense-receipt", args=[expense.pk]))
    assert non_editor_resp.status_code == 403

    client.force_login(SuperUserFactory())
    editor_resp = client.get(reverse("expense-receipt", args=[expense.pk]))
    assert editor_resp.status_code == 500
    assert "entschlüsselt" in editor_resp.content.decode("utf-8")

    # Corrupted file in KJFP bundle degrades into plausibility/README warning cleanly.
    report = build_kjfp_report(expense.camp)
    bundle = kjfp_bundle_bytes(report)
    with zipfile.ZipFile(io.BytesIO(bundle), "r") as archive:
        assert not any(name.startswith("belege/") for name in archive.namelist())
        assert "Datei nicht lesbar" in archive.read("README.txt").decode("utf-8")


@pytest.mark.django_db
def test_legacy_plaintext_receipt_remains_readable_until_migrated(client, settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    receipts_dir = tmp_path / "receipts"
    receipts_dir.mkdir(parents=True, exist_ok=True)
    legacy_path = receipts_dir / "legacy-altbeleg.pdf"
    legacy_bytes = b"%PDF-1.4\nlegacy plaintext content\n"
    legacy_path.write_bytes(legacy_bytes)

    expense = _create_expense()
    expense.receipt.delete(save=False)
    Expense.objects.filter(pk=expense.pk).update(receipt="receipts/legacy-altbeleg.pdf")
    expense.refresh_from_db()

    assert expense.receipt.size == len(legacy_bytes)
    client.force_login(SuperUserFactory())
    response = client.get(reverse("expense-receipt", args=[expense.pk]))
    assert response.status_code == 200
    assert b"".join(response.streaming_content) == legacy_bytes

    dry_out = io.StringIO()
    call_command("encrypt_receipts", "--dry-run", stdout=dry_out)
    assert "encrypted_plaintext=1" in dry_out.getvalue()
    assert not is_encrypted_receipt_payload(legacy_path.read_bytes())

    apply_out = io.StringIO()
    call_command("encrypt_receipts", stdout=apply_out)
    assert "encrypted_plaintext=1" in apply_out.getvalue()
    assert is_encrypted_receipt_payload(legacy_path.read_bytes())
    assert stat.S_IMODE(legacy_path.stat().st_mode) == 0o600

    # Idempotent second run reports already_current=1.
    second_out = io.StringIO()
    call_command("encrypt_receipts", stdout=second_out)
    assert "already_current=1" in second_out.getvalue()
    assert "encrypted_plaintext=0" in second_out.getvalue()


@pytest.mark.django_db
def test_key_rotation_with_fallbacks_and_encrypt_receipts_reencryption(client, settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    old_key = "old-rotation-secret-key-with-more-than-fifty-characters-11111"
    new_key = "new-rotation-secret-key-with-more-than-fifty-characters-22222"
    settings.SECRET_KEY = old_key
    settings.SECRET_KEY_FALLBACKS = []

    plaintext = b"%PDF-1.7\nrotated receipt\n"
    expense = _create_expense(payload=plaintext)

    settings.SECRET_KEY = new_key
    # Without fallback, decryption must fail closed.
    client.force_login(SuperUserFactory())
    assert client.get(reverse("expense-receipt", args=[expense.pk])).status_code == 500

    # With fallback configured, download & KJFP bundle succeed transparently.
    settings.SECRET_KEY_FALLBACKS = [old_key]
    ok_resp = client.get(reverse("expense-receipt", args=[expense.pk]))
    assert ok_resp.status_code == 200
    assert b"".join(ok_resp.streaming_content) == plaintext

    dry_out = io.StringIO()
    call_command("encrypt_receipts", "--dry-run", stdout=dry_out)
    assert "reencrypted_rotated=1" in dry_out.getvalue()

    apply_out = io.StringIO()
    call_command("encrypt_receipts", stdout=apply_out)
    assert "reencrypted_rotated=1" in apply_out.getvalue()

    # After retiring the fallback key, the receipt remains readable under the new primary key.
    settings.SECRET_KEY_FALLBACKS = []
    after_retire = client.get(reverse("expense-receipt", args=[expense.pk]))
    assert after_retire.status_code == 200
    assert b"".join(after_retire.streaming_content) == plaintext


@pytest.mark.django_db
def test_encrypt_receipts_handles_mixed_states_and_raises_on_undecryptable(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.SECRET_KEY = "primary-test-key-with-at-least-fifty-characters-33333"
    settings.SECRET_KEY_FALLBACKS = []

    camp = CampFactory()
    participant = ParticipantFactory(camp=camp, birth_date=date(2010, 5, 1))
    valid_expense = _create_expense(camp=camp, participant=participant, payload=b"%PDF-1.7\nvalid\n")
    broken_expense = _create_expense(camp=camp, participant=participant, payload=b"%PDF-1.7\nbroken\n")
    missing_expense = _create_expense(camp=camp, participant=participant, payload=b"%PDF-1.7\nmissing\n")
    missing_expense.receipt.delete(save=False)
    Expense.objects.filter(pk=missing_expense.pk).update(receipt="receipts/does-not-exist.pdf")

    broken_path = Path(broken_expense.receipt.path)
    tampered = bytearray(broken_path.read_bytes())
    tampered[len(RECEIPT_ENVELOPE_MAGIC) + 2] ^= 0xFF
    broken_path.write_bytes(bytes(tampered))

    traversal_expense = _create_expense(camp=camp, participant=participant, payload=b"%PDF-1.7\ntrav\n")
    traversal_expense.receipt.delete(save=False)
    Expense.objects.filter(pk=traversal_expense.pk).update(receipt="../../etc/passwd")

    out = io.StringIO()
    with pytest.raises(CommandError):
        call_command("encrypt_receipts", stdout=out)

    output = out.getvalue()
    assert "already_current=1" in output
    assert "missing=1" in output
    assert "skipped_invalid=1" in output
    assert "failed=1" in output
    assert valid_expense.receipt.name not in output


@pytest.mark.django_db(transaction=True)
def test_deferred_receipt_cleanup_on_delete_replace_clear_cascade_and_rollback(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path

    base_camp = CampFactory(name="Cleanup-Lager")
    base_participant = ParticipantFactory(camp=base_camp, birth_date=date(2010, 5, 1))

    # 1. Deleting Expense removes file on commit, but rollback preserves it.
    exp_rollback = _create_expense(camp=base_camp, participant=base_participant, payload=b"%PDF-1.7\nrollback\n")
    rollback_pk = exp_rollback.pk
    rollback_path = Path(exp_rollback.receipt.path)
    assert rollback_path.exists()
    with transaction.atomic():
        exp_rollback.delete()
        assert rollback_path.exists()  # Must not delete before commit!
        transaction.set_rollback(True)
    assert rollback_path.exists()

    Expense.objects.get(pk=rollback_pk).delete()
    assert not rollback_path.exists()

    # 2. Replacing receipt deletes old file only on commit and keeps new file.
    exp_replace = _create_expense(camp=base_camp, participant=base_participant, payload=b"%PDF-1.7\nold\n")
    old_path = Path(exp_replace.receipt.path)
    with transaction.atomic():
        exp_replace.receipt = SimpleUploadedFile(
            "neu.pdf",
            b"%PDF-1.7\nnew-rollback\n",
            content_type="application/pdf",
        )
        exp_replace.save()
        assert old_path.exists()
        transaction.set_rollback(True)
    assert old_path.exists()
    exp_replace.refresh_from_db()

    exp_replace.receipt = SimpleUploadedFile("neu.pdf", b"%PDF-1.7\nnew-commit\n", content_type="application/pdf")
    exp_replace.save()
    new_path = Path(exp_replace.receipt.path)
    assert not old_path.exists()
    assert new_path.exists()

    # 3. Clearing receipt removes file on commit.
    exp_replace.receipt = ""
    exp_replace.save()
    assert not new_path.exists()

    # 4. CASCADE delete of Participant and Camp removes attached receipt files.
    camp = CampFactory(name="Cascade-Cleanup-Lager")
    p1 = ParticipantFactory(camp=camp)
    p2 = ParticipantFactory(camp=camp)
    e_p1 = _create_expense(camp=camp, participant=p1, payload=b"%PDF-1.7\np1\n")
    e_p2 = _create_expense(camp=camp, participant=p2, payload=b"%PDF-1.7\np2\n")
    p1_path = Path(e_p1.receipt.path)
    p2_path = Path(e_p2.receipt.path)

    p1.delete()
    assert not p1_path.exists()
    assert p2_path.exists()

    camp.delete()
    assert not p2_path.exists()


@pytest.mark.django_db(transaction=True)
def test_delete_receipt_if_unreferenced_preserves_shared_and_unsafe_paths(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    e1 = _create_expense(payload=b"%PDF-1.7\nshared\n")
    shared_name = e1.receipt.name
    shared_path = Path(e1.receipt.path)
    e2 = _create_expense(camp=e1.camp, participant=e1.participant, payload=b"%PDF-1.7\ntemp\n")
    e2.receipt.delete(save=False)
    Expense.objects.filter(pk=e2.pk).update(receipt=shared_name)

    e1.delete()
    assert shared_path.exists()  # Still referenced by e2!

    e2.refresh_from_db()
    e2.delete()
    assert not shared_path.exists()

    outside = tmp_path.parent / f"outside_{os.getpid()}.txt"
    outside.write_text("keep", encoding="utf-8")
    try:
        assert delete_receipt_if_unreferenced(f"../{outside.name}") is False
        assert outside.exists()
    finally:
        outside.unlink(missing_ok=True)


@pytest.mark.django_db
def test_cleanup_orphan_receipts_command_is_safe_idempotent_and_silent_on_filenames(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    referenced = _create_expense(payload=b"%PDF-1.7\nactive\n")
    referenced_path = Path(referenced.receipt.path)

    receipts_dir = tmp_path / "receipts"
    orphan_old = receipts_dir / "legacy_Max_Mustermann_orphan.pdf"
    orphan_old.write_bytes(b"old orphan")
    stale_time = os.path.getmtime(orphan_old) - 1000
    os.utime(orphan_old, (stale_time, stale_time))

    orphan_recent = receipts_dir / "recent_upload.pdf"
    orphan_recent.write_bytes(b"recent")

    outside = tmp_path / "outside-target.txt"
    outside.write_text("do not delete", encoding="utf-8")
    symlink_file = receipts_dir / "escape.pdf"
    symlink_file.symlink_to(outside)

    dry_out = io.StringIO()
    call_command("cleanup_orphan_receipts", "--min-age-seconds", "300", stdout=dry_out)
    assert "mode=dry_run referenced=1 orphans=1 deleted=0 skipped_recent=1 skipped_unsafe=1" in dry_out.getvalue()
    assert "Max_Mustermann" not in dry_out.getvalue()
    assert orphan_old.exists()
    assert referenced_path.exists()
    assert outside.exists()

    apply_out = io.StringIO()
    call_command("cleanup_orphan_receipts", "--apply", "--min-age-seconds", "300", stdout=apply_out)
    assert "mode=apply referenced=1 orphans=1 deleted=1 skipped_recent=1 skipped_unsafe=1" in apply_out.getvalue()
    assert not orphan_old.exists()
    assert orphan_recent.exists()
    assert referenced_path.exists()
    assert outside.exists()

    # Idempotent rerun deletes nothing more.
    second_out = io.StringIO()
    call_command("cleanup_orphan_receipts", "--apply", "--min-age-seconds", "300", stdout=second_out)
    assert "orphans=0 deleted=0" in second_out.getvalue()

    with pytest.raises(CommandError):
        call_command("cleanup_orphan_receipts", "--min-age-seconds", "-1")


@pytest.mark.django_db
def test_encrypted_import_preview_token_is_opaque_expiring_and_scoped(client, settings) -> None:
    settings.SECRET_KEY = "primary-import-secret-key-with-at-least-fifty-chars-11111"
    settings.SECRET_KEY_FALLBACKS = []

    camp_a = CampFactory(name="Lager A", starts_on=date(2026, 8, 1), ends_on=date(2026, 8, 5))
    camp_b = CampFactory(name="Lager B", starts_on=date(2026, 8, 1), ends_on=date(2026, 8, 5))
    admin_group = GroupFactory(name=ADMIN_GROUP)
    user_a = UserFactory(username="import-admin-a")
    user_b = UserFactory(username="import-admin-b")
    user_a.groups.add(admin_group)
    user_b.groups.add(admin_group)

    # A short name can occur by chance in the encoded ciphertext.
    first_name = "VorschauTestpersonX"
    csv_data = (
        "first_name,last_name,email,phone,birth_date,arrival_date,departure_date,hilfssatz,berufssatz\n"
        f"{first_name},Lovelace,ada.secret@example.test,+49170123456,2001-12-10,2026-08-01,2026-08-05,1,1\n"
    ).encode("ascii")
    rows = preview_participants(io.BytesIO(csv_data), "teilnehmer.csv")
    assert rows[0].valid is True

    client.force_login(user_a)
    preview_resp = client.post(
        reverse("participant-import", args=[camp_a.pk]),
        {"file": SimpleUploadedFile("teilnehmer.csv", csv_data, content_type="text/csv")},
    )
    assert preview_resp.status_code == 200
    token = preview_resp.context["signed_rows"]

    # Token must not leak plaintext or plain base64-encoded PII.
    assert first_name not in token
    assert base64.b64encode(first_name.encode("ascii")).decode("ascii").rstrip("=") not in token
    assert "ada.secret@example.test" not in token
    assert "+49170123456" not in token
    assert base64.b64encode(b"ada.secret@example.test").decode("ascii").rstrip("=") not in token

    # Replay across camp or user must fail.
    with pytest.raises(ImportPreviewTokenError):
        decode_import_preview_token(token, camp_id=camp_b.pk, user_id=user_a.pk)
    with pytest.raises(ImportPreviewTokenError):
        decode_import_preview_token(token, camp_id=camp_a.pk, user_id=user_b.pk)

    # HTTP replay by another user or on another camp is rejected cleanly without importing.
    cross_camp_resp = client.post(
        reverse("participant-import", args=[camp_b.pk]),
        {"confirm": "1", "rows": token},
    )
    assert cross_camp_resp.status_code == 302
    assert Participant.objects.filter(camp=camp_b, first_name=first_name).count() == 0

    client.force_login(user_b)
    cross_user_resp = client.post(
        reverse("participant-import", args=[camp_a.pk]),
        {"confirm": "1", "rows": token},
    )
    assert cross_user_resp.status_code == 302
    assert Participant.objects.filter(camp=camp_a, first_name=first_name).count() == 0

    # Expired token is rejected.
    with patch("billing.importers.time.time", return_value=10_000_000_000):
        with pytest.raises(ImportPreviewTokenError):
            decode_import_preview_token(token, camp_id=camp_a.pk, user_id=user_a.pk, ttl_seconds=3600)

    # Fallback key decrypts an in-flight token after secret rotation.
    old_secret = settings.SECRET_KEY
    settings.SECRET_KEY = "rotated-import-secret-key-with-at-least-fifty-chars-22222"
    settings.SECRET_KEY_FALLBACKS = [old_secret]
    client.force_login(user_a)
    confirm_resp = client.post(
        reverse("participant-import", args=[camp_a.pk]),
        {"confirm": "1", "rows": token},
    )
    assert confirm_resp.status_code == 302
    assert Participant.objects.filter(camp=camp_a, first_name=first_name, email="ada.secret@example.test").count() == 1

    # Direct helper check with fresh token and tampered token.
    fresh = encode_import_preview_token(rows, camp_id=camp_a.pk, user_id=user_a.pk)
    decoded = decode_import_preview_token(fresh, camp_id=camp_a.pk, user_id=user_a.pk)
    assert len(decoded) == 1
    assert decoded[0].data["first_name"] == first_name
    assert decoded[0].data["email"] == "ada.secret@example.test"
    tampered_fresh = fresh[:-2] + ("AA" if fresh[-2:] != "AA" else "BB")
    with pytest.raises(ImportPreviewTokenError):
        decode_import_preview_token(tampered_fresh, camp_id=camp_a.pk, user_id=user_a.pk)


def test_production_settings_validate_secret_key_fallbacks(monkeypatch) -> None:
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 60)
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "app.example.test")
    monkeypatch.setenv("ACCOUNT_RECOVERY_PUBLIC_ORIGIN", "https://app.example.test")
    monkeypatch.setenv("DJANGO_SECRET_KEY_FALLBACKS", "too-short")

    settings_module = sys.modules["config.settings"]
    try:
        with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY_FALLBACKS"):
            importlib.reload(settings_module)
    finally:
        monkeypatch.delenv("DJANGO_SECRET_KEY_FALLBACKS", raising=False)
        monkeypatch.setenv("DJANGO_DEBUG", "1")
        importlib.reload(settings_module)


def test_decrypt_receipt_bytes_rejects_truncated_envelope() -> None:
    from billing.receipt_storage import decrypt_receipt_bytes

    with pytest.raises(ReceiptDecryptionError):
        decrypt_receipt_bytes(RECEIPT_ENVELOPE_MAGIC + b"short")
