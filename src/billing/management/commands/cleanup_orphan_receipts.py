"""Idempotent management command to inspect or remove unreferenced receipt files."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from billing.models import Expense
from billing.receipt_storage import get_receipt_storage, normalize_managed_receipt_path


class Command(BaseCommand):
    """Report or delete receipt files under ``receipts/`` not referenced by any Expense."""

    help = "Prüft oder entfernt verwaiste Belegdateien unter media/receipts/ (Standard: Probelauf)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Löscht erkannte verwaiste Dateien tatsächlich (ohne Flag nur Probelauf).",
        )
        parser.add_argument(
            "--min-age-seconds",
            type=int,
            default=300,
            help="Mindestalter in Sekunden vor Löschung, um laufende Uploads nicht zu stören (Standard: 300).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        del args
        apply_changes = bool(options["apply"])
        min_age_seconds = int(options["min_age_seconds"])
        if min_age_seconds < 0:
            raise CommandError("--min-age-seconds darf nicht negativ sein.")

        storage = get_receipt_storage()
        storage_root = Path(storage.location).resolve()
        receipts_root = storage_root / "receipts"

        referenced: set[str] = set()
        receipt_names = (
            Expense.objects.exclude(receipt="").exclude(receipt__isnull=True).values_list("receipt", flat=True)
        )
        for raw_name in receipt_names:
            normalized = normalize_managed_receipt_path(str(raw_name))
            if normalized is not None:
                referenced.add(normalized)

        orphans = 0
        deleted = 0
        skipped_recent = 0
        skipped_unsafe = 0

        if receipts_root.exists() and not receipts_root.is_symlink():
            now = time.time()
            resolved_receipts_root = receipts_root.resolve()
            if resolved_receipts_root.is_relative_to(storage_root):
                for entry in resolved_receipts_root.rglob("*"):
                    if entry.is_symlink():
                        skipped_unsafe += 1
                        continue
                    if not entry.is_file():
                        continue
                    if entry.name.startswith(".receipt-enc-"):
                        continue
                    resolved_entry = entry.resolve()
                    if not resolved_entry.is_relative_to(resolved_receipts_root):
                        skipped_unsafe += 1
                        continue
                    relative_path = resolved_entry.relative_to(storage_root).as_posix()
                    normalized_entry = normalize_managed_receipt_path(relative_path)
                    if normalized_entry is None:
                        skipped_unsafe += 1
                        continue
                    if normalized_entry in referenced:
                        continue
                    if min_age_seconds > 0 and (now - resolved_entry.stat().st_mtime) < min_age_seconds:
                        skipped_recent += 1
                        continue
                    orphans += 1
                    if apply_changes:
                        try:
                            resolved_entry.unlink()
                            deleted += 1
                        except FileNotFoundError:
                            # The file disappeared during the scan; this run did not delete it.
                            continue

        mode = "apply" if apply_changes else "dry_run"
        self.stdout.write(
            "cleanup_orphan_receipts: "
            f"mode={mode} referenced={len(referenced)} orphans={orphans} "
            f"deleted={deleted} skipped_recent={skipped_recent} skipped_unsafe={skipped_unsafe}"
        )
