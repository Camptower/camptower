"""Import the five numeric limits once for an existing installation."""

from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from billing.runtime_limits import StaleLimits, current_limits, environment_limits, save_limits


class Command(BaseCommand):
    help = "Import environment limits once after enrollment. Existing revisions always win."

    def handle(self, *args: Any, **options: Any) -> None:
        if not get_user_model().objects.exists():
            self.stdout.write("No account exists. Use first enrollment to set the limits.")
            return
        if current_limits().pk is None:
            try:
                save_limits(values=environment_limits(), actor_id=None, source="import", expected_revision=0)
            except StaleLimits:
                # A concurrent save or import completed first.
                pass
            except ValueError as exc:
                raise CommandError(str(exc)) from exc
            else:
                self.stdout.write("Imported runtime limits from environment settings.")
                return
        self.stdout.write("Saved runtime limits already exist. Nothing was changed.")
