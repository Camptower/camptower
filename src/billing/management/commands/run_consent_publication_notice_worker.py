"""Advance bounded metadata-only guardian declaration notice jobs."""

from django.core.management.base import BaseCommand, CommandError

from billing.consent_publication_notifications import process_consent_publication_notices


class Command(BaseCommand):
    help = "Process a bounded batch of camp consent publication notices."

    def add_arguments(self, parser):
        parser.add_argument("--jobs", type=int, default=5)
        parser.add_argument("--recipients", type=int, default=25)

    def handle(self, *args, **options):
        try:
            result = process_consent_publication_notices(
                job_batch_size=options["jobs"], recipient_batch_size=options["recipients"]
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            self.style.SUCCESS(
                "Publication notices: "
                f"jobs={result.jobs_claimed}, sent={result.recipients_sent}, "
                f"failed={result.recipients_failed}, skipped={result.recipients_skipped}"
            )
        )
