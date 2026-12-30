"""Use the application settings with private storage for each browser database."""

import os
from pathlib import Path

from django.conf import global_settings
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from tests.e2e.sqlite_snapshot import worker_database
from tests.offline_authority import TestAuthority

from config.settings import *  # noqa: F403
from config.settings import DATABASES


class PlaywrightPasswordHasher(PBKDF2PasswordHasher):
    """Keep salted PIN and password checks cheap in disposable browser databases."""

    iterations = 1_000


PASSWORD_HASHERS = ["tests.e2e.server_settings.PlaywrightPasswordHasher", *global_settings.PASSWORD_HASHERS[1:]]

_database = worker_database(Path(os.environ["E2E_DB_SNAPSHOT_DIR"]), Path(DATABASES["default"]["NAME"]))
MEDIA_ROOT = _database.with_suffix(".media")
BACKUP_DIR = _database.with_suffix(".backups")

# Only this isolated Playwright worker can opt in. Normal settings have no switch.
OFFLINE_SHIFT_AUTHORITY = TestAuthority() if os.environ.get("E2E_OFFLINE_SHIFT_MORNING") else None

if OFFLINE_SHIFT_AUTHORITY is not None:
    OFFLINE_SHIFT_AUTHORITY.scopes = ("shifts", "drinks", "meals")
    # Share a running test clock with the browser, even across a real local midnight.
    from datetime import datetime, timedelta
    from time import monotonic

    from django.utils import timezone

    _started = monotonic()
    _morning = datetime.fromisoformat(os.environ["E2E_OFFLINE_SHIFT_MORNING"])
    timezone.now = lambda: _morning + timedelta(seconds=monotonic() - _started)
