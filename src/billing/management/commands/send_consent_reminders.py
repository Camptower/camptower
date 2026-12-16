"""Send one-off outstanding guardian declaration reminders for one camp."""

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from billing.consent_reminders import send_missing_consent_reminders


class Command(BaseCommand):
    help = "Send one neutral reminder for eligible missing guardian declarations in one camp."

    def add_arguments(self, parser):
        parser.add_argument("--camp-id", type=int, required=True)
        parser.add_argument("--after-invite-id", type=UUID)

    def handle(self, *args, **options):
        try:
            result = send_missing_consent_reminders(
                camp_id=options["camp_id"], after_invite_id=options["after_invite_id"]
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            self.style.SUCCESS(
                f"Consent reminders: sent={result.sent}, skipped={result.skipped}, failed={result.failed}, "
                f"next_after_invite_id={result.next_cursor or 'none'}"
            )
        )
