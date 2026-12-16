"""Idempotent management command to encrypt legacy plaintext or rotated-key receipt files."""

from __future__ import annotations

import logging
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from billing.models import Expense
from billing.receipt_storage import ReceiptDecryptionError, get_receipt_storage, reencrypt_receipt_file

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Encrypt legacy plaintext receipts and re-encrypt fallback-keyed receipts onto the primary key."""

    help = "Verschlüsselt unverschlüsselte Altbelege oder mit Fallback-Schlüsseln verschlüsselte Belege neu."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Prüft nur den Status der Belege ohne Dateien zu verändern.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        del args
        dry_run = bool(options["dry_run"])
        storage = get_receipt_storage()

        counts = {
            "already_current": 0,
            "encrypted_plaintext": 0,
            "reencrypted_rotated": 0,
            "missing": 0,
            "skipped_invalid": 0,
            "failed": 0,
        }

        receipt_names = (
            Expense.objects.exclude(receipt="")
            .exclude(receipt__isnull=True)
            .values_list("receipt", flat=True)
            .distinct()
        )
        for raw_name in receipt_names:
            try:
                status = reencrypt_receipt_file(str(raw_name), storage=storage, dry_run=dry_run)
                counts[status] += 1
            except (ReceiptDecryptionError, OSError) as error:
                counts["failed"] += 1
                logger.error(
                    "expense_receipt_reencryption_failed",
                    extra={"error_type": type(error).__name__},
                )

        mode = "dry_run" if dry_run else "apply"
        self.stdout.write(
            "encrypt_receipts: "
            f"mode={mode} already_current={counts['already_current']} "
            f"encrypted_plaintext={counts['encrypted_plaintext']} "
            f"reencrypted_rotated={counts['reencrypted_rotated']} "
            f"missing={counts['missing']} skipped_invalid={counts['skipped_invalid']} "
            f"failed={counts['failed']}"
        )
        if counts["failed"] > 0:
            raise CommandError("Mindestens ein Beleg konnte nicht entschlüsselt oder gespeichert werden.")
