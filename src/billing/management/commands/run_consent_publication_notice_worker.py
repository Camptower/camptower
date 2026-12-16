"""Advance bounded metadata-only guardian declaration notice jobs."""

import time
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from billing.consent_publication_notifications import process_consent_publication_notices


class Command(BaseCommand):
    help = "Process a bounded batch of camp consent publication notices."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--jobs", type=int, default=5)
        parser.add_argument("--recipients", type=int, default=25)
        parser.add_argument("--loop", action="store_true", help="Run continuously at a bounded interval.")
        parser.add_argument("--interval", type=int, default=300, help="Seconds between passes (30–3600).")

    def handle(self, *args: Any, **options: Any) -> None:
        interval = max(30, min(3600, options["interval"]))
        while True:
            try:
                result = process_consent_publication_notices(
                    job_batch_size=options["jobs"], recipient_batch_size=options["recipients"]
                )
            except ValueError as error:
                raise CommandError(str(error)) from error
            except (DatabaseError, OSError):
                self.stderr.write(self.style.ERROR("Consent publication notice pass failed; retrying next interval."))
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        "Publication notices: "
                        f"jobs={result.jobs_claimed}, sent={result.recipients_sent}, "
                        f"failed={result.recipients_failed}, skipped={result.recipients_skipped}"
                    )
                )
            if not options["loop"]:
                return
            time.sleep(interval)
