"""Idempotent management command to re-encrypt legacy or rotated mail credentials."""

from __future__ import annotations

import logging
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from billing.email_credentials import (
    EmailCredentialError,
    decrypt_email_password_with_status,
    encrypt_email_password,
)
from billing.models import EmailConfiguration

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Re-encrypt legacy v1 or fallback-keyed mail credentials onto the active primary key."""

    help = "Verschlüsselt gespeicherte SMTP-Passwörter und API-Token im Altformat oder mit Fallback-Schlüsseln neu."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Prüft nur den Verschlüsselungsstatus ohne Datenbankänderungen durchzuführen.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        del args
        dry_run = bool(options["dry_run"])

        counts = {
            "already_current": 0,
            "reencrypted": 0,
            "skipped_empty": 0,
            "failed": 0,
        }

        for config_pk in EmailConfiguration.objects.order_by("pk").values_list("pk", flat=True):
            try:
                with transaction.atomic():
                    queryset = EmailConfiguration.objects.all()
                    if not dry_run:
                        queryset = queryset.select_for_update()
                    config = queryset.filter(pk=config_pk).first()
                    if config is None:
                        continue
                    fields = ("password_encrypted", "cloudflare_token_encrypted")
                    if not any(getattr(config, field) for field in fields):
                        counts["skipped_empty"] += 1
                        continue
                    changed = []
                    for field in fields:
                        plaintext, needs_reencryption = decrypt_email_password_with_status(getattr(config, field))
                        if needs_reencryption:
                            changed.append(field)
                            if not dry_run:
                                setattr(config, field, encrypt_email_password(plaintext))
                    if not changed:
                        counts["already_current"] += 1
                        continue
                    if not dry_run:
                        config.save(update_fields=[*changed, "updated_at"])
                counts["reencrypted"] += 1
            except EmailCredentialError as error:
                counts["failed"] += 1
                logger.error(
                    "email_credential_reencryption_failed",
                    extra={"error_type": type(error).__name__},
                )

        mode = "dry_run" if dry_run else "apply"
        self.stdout.write(
            "reencrypt_email_credentials: "
            f"mode={mode} already_current={counts['already_current']} "
            f"reencrypted={counts['reencrypted']} skipped_empty={counts['skipped_empty']} "
            f"failed={counts['failed']}"
        )
        if counts["failed"] > 0:
            raise CommandError("Mindestens ein gespeichertes E-Mail-Geheimnis konnte nicht entschlüsselt werden.")
