import time

from django.core.management.base import BaseCommand

from billing.notifications import cleanup_push_messages, generate_scheduled_notifications, send_due_push_messages
from billing.operator_policy import push_policy


class Command(BaseCommand):
    """Generate scheduled push messages and deliver the database outbox."""

    help = "Verarbeitet terminierte und ausstehende Push-Benachrichtigungen."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Dauerhaft als Worker ausführen")
        parser.add_argument(
            "--interval",
            type=int,
            default=None,
            help="Sekunden zwischen Worker-Durchläufen",
        )

    def handle(self, *args, **options):
        explicit_interval = options["interval"]
        disabled_notice_sent = False
        while True:
            policy = push_policy()
            if policy.enabled:
                disabled_notice_sent = False
                scheduled = generate_scheduled_notifications()
                result = send_due_push_messages()
                cleanup_push_messages()
                self.stdout.write(
                    "Push-Durchlauf abgeschlossen: "
                    f"{scheduled} geplant, {result.sent} gesendet, {result.retried} erneut eingeplant, "
                    f"{result.failed} fehlgeschlagen, {result.removed_subscriptions} Geräte entfernt."
                )
            elif not disabled_notice_sent:
                self.stdout.write("Push-Benachrichtigungen sind deaktiviert.")
                disabled_notice_sent = True
            if not options["loop"]:
                return
            interval = max(5, explicit_interval if explicit_interval is not None else policy.interval)
            time.sleep(interval)
