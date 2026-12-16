from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from billing.retention import anonymize_archived_participants


class Command(BaseCommand):
    """Anonymize PII on long-archived participants while preserving accounting records."""

    help = "Anonymisiert personenbezogene Daten langjährig archivierter Teilnehmer unter Beibehaltung der Buchhaltung."

    def add_arguments(self, parser: CommandParser) -> None:
        """Register CLI flags for dry-run/apply, age threshold, and camp filter."""
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Änderungen tatsächlich anwenden (Standard: Dry-Run ohne Änderungen).",
        )
        parser.add_argument(
            "--older-than-days",
            type=int,
            default=365,
            help="Mindestalter der Archivierung in Tagen (Standard: 365).",
        )
        parser.add_argument(
            "--camp-id",
            type=int,
            default=None,
            help="Optional auf ein einzelnes Lager (Camp-ID) einschränken.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Execute archived participant anonymization in dry-run or apply mode."""
        older_than_days: int = options["older_than_days"]
        if older_than_days < 0:
            raise CommandError("--older-than-days darf nicht negativ sein.")

        dry_run = not options["apply"]
        try:
            result = anonymize_archived_participants(
                older_than_days=older_than_days,
                camp_id=options["camp_id"],
                dry_run=dry_run,
            )
        except ValueError as error:
            raise CommandError(str(error)) from error

        mode = "Dry-Run" if dry_run else "Angewandt"
        self.stdout.write(
            f"Anonymisierung archivierter Teilnehmer ({mode}): "
            f"{result.eligible} berechtigt, "
            f"{result.anonymized} anonymisiert, "
            f"{result.already_anonymized} bereits anonymisiert, "
            f"{result.family_members_anonymized} Familienmitglieder anonymisiert, "
            f"{result.push_subscriptions_deleted} Push-Abos gelöscht, "
            f"{result.recovery_tokens_deleted} Recovery-Tokens gelöscht, "
            f"{result.booking_links_deleted} Partner-Links gelöscht, "
            f"{result.attendance_comments_cleared} Anwesenheitskommentare geleert."
        )
