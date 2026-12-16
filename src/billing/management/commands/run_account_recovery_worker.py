import time
from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand

from billing.account_recovery import send_due_account_recovery_requests
from billing.recovery_tokens import cleanup_account_recovery_artifacts

SESSION_CLEANUP_INTERVAL_SECONDS = 3600


class Command(BaseCommand):
    """Resolve public recovery requests outside the HTTP response path."""

    help = "Verarbeitet ausstehende Kontowiederherstellungsanfragen."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--loop", action="store_true", help="Dauerhaft als Worker ausführen")
        parser.add_argument("--interval", type=int, default=10, help="Sekunden zwischen Worker-Durchläufen")

    def handle(self, *args: Any, **options: Any) -> None:
        interval = max(5, options["interval"])
        last_session_cleanup_at: float | None = None
        while True:
            queued = send_due_account_recovery_requests()
            cleaned = cleanup_account_recovery_artifacts()
            now_monotonic = time.monotonic()
            if (
                last_session_cleanup_at is None
                or now_monotonic - last_session_cleanup_at >= SESSION_CLEANUP_INTERVAL_SECONDS
            ):
                call_command("clearsessions")
                last_session_cleanup_at = now_monotonic
            self.stdout.write(
                f"Recovery-Durchlauf abgeschlossen: {queued} Anfragen eingeplant, "
                f"{cleaned} abgelaufene Artefakte entfernt."
            )
            if not options["loop"]:
                return
            time.sleep(interval)
