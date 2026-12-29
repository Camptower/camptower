"""Use the application settings with private storage for each browser database."""

import os
from pathlib import Path

from tests.e2e.sqlite_snapshot import worker_database

from config.settings import *  # noqa: F403
from config.settings import DATABASES

_database = worker_database(Path(os.environ["E2E_DB_SNAPSHOT_DIR"]), Path(DATABASES["default"]["NAME"]))
MEDIA_ROOT = _database.with_suffix(".media")
BACKUP_DIR = _database.with_suffix(".backups")
