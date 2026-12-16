from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from billing.retention import cleanup_sensitive_records


class Command(BaseCommand):
    """Clean up expired email deliveries, recovery artifacts, archived push subscriptions, and sessions."""

    help = "Entfernt abgelaufene E-Mail-Zustelldaten, Recovery-Artefakte, Push-Abos und Sitzungen."

    def add_arguments(self, parser: CommandParser) -> None:
        """Register CLI flags for dry-run/apply and retention overrides."""
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Änderungen tatsächlich anwenden (Standard: Dry-Run ohne Änderungen).",
        )
        parser.add_argument(
            "--email-retention-days",
            type=int,
            default=None,
            help="Aufbewahrungsdauer für abgeschlossene E-Mail-Zustellungen in Tagen (>= 1).",
        )
        parser.add_argument(
            "--recovery-request-ttl-hours",
            type=int,
            default=None,
            help="Maximales Alter von Recovery-Anfragen in Stunden (>= 1).",
        )
        parser.add_argument(
            "--skip-sessions",
            action="store_true",
            help="Abgelaufene Django-Datenbank-Sitzungen nicht prüfen oder bereinigen.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Execute sensitive-record cleanup in dry-run or apply mode."""
        email_retention_days: int | None = options["email_retention_days"]
        if email_retention_days is not None and email_retention_days < 1:
            raise CommandError("--email-retention-days muss mindestens 1 sein.")

        recovery_request_ttl_hours: int | None = options["recovery_request_ttl_hours"]
        if recovery_request_ttl_hours is not None and recovery_request_ttl_hours < 1:
            raise CommandError("--recovery-request-ttl-hours muss mindestens 1 sein.")

        dry_run = not options["apply"]
        try:
            result = cleanup_sensitive_records(
                email_retention_days=email_retention_days,
                recovery_request_ttl_hours=recovery_request_ttl_hours,
                include_sessions=not options["skip_sessions"],
                dry_run=dry_run,
            )
        except ValueError as error:
            raise CommandError(str(error)) from error

        mode = "Dry-Run" if dry_run else "Angewandt"
        sessions_status = "ja" if result.sessions_cleared else "nein"
        self.stdout.write(
            f"Bereinigung sensibler Daten ({mode}): "
            f"{result.cleared_email_attachments} E-Mail-Anhänge geleert, "
            f"{result.deleted_email_deliveries} E-Mail-Zustellungen gelöscht, "
            f"{result.deleted_email_batches} E-Mail-Batches gelöscht, "
            f"{result.deleted_recovery_tokens} Recovery-Tokens gelöscht, "
            f"{result.deleted_recovery_requests} Recovery-Anfragen gelöscht, "
            f"{result.deleted_archived_push_subscriptions} Push-Abos archivierter Teilnehmer gelöscht, "
            f"{result.expired_sessions_found} abgelaufene Sitzungen gefunden "
            f"(Sitzungen bereinigt: {sessions_status})."
        )
