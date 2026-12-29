"""Clone one Playwright run's empty, fully migrated SQLite database."""

import os
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path


def worker_database(run_dir: Path, target: Path) -> Path:
    """Validate a worker path before deriving its database or storage location."""
    root = run_dir.resolve(strict=True)
    if root.parent != Path(tempfile.gettempdir()).resolve() or not root.name.startswith("camptower-e2e-"):
        raise ValueError("Expected a private Playwright run directory")
    if target.is_symlink() or target.parent.resolve(strict=True) != root:
        raise ValueError("Snapshot and worker database must stay inside the run directory")
    if not re.fullmatch(r"e2e_(?:[0-9]+_[0-9]+|camp_list_[0-9]+)\.sqlite3", target.name):
        raise ValueError("Expected a worker or camp-list database name")

    return root / target.name


def clone_snapshot(run_dir: Path, target: Path) -> None:
    """Publish a complete copy only to a fresh worker path inside this run."""
    target = worker_database(run_dir, target)
    root = target.parent
    source = root / "schema.sqlite3"
    if source.resolve(strict=True) != source:
        raise ValueError("Snapshot must stay inside the run directory")
    # SQLite's backup API also reads committed data in the write-ahead log.
    # Link only after closing both connections and never overwrite a live DB.
    with tempfile.TemporaryDirectory(dir=root) as staging:
        copy = Path(staging) / "copy.sqlite3"
        with (
            closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as pristine,
            closing(sqlite3.connect(copy)) as destination,
        ):
            if pristine.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise sqlite3.DatabaseError("E2E schema snapshot failed quick_check")
            pristine.backup(destination)
        os.link(copy, target)


if __name__ == "__main__":
    clone_snapshot(Path(sys.argv[1]), Path(sys.argv[2]))
