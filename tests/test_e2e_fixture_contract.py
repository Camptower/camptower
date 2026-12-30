import runpy
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import pytest

from tests.e2e.sqlite_snapshot import clone_snapshot

START_E2E = Path(__file__).parents[1] / "scripts" / "start-e2e.sh"
GLOBAL_SETUP = Path(__file__).parents[1] / "tests" / "e2e" / "globalSetup.js"
PLAYWRIGHT_CONFIG = Path(__file__).parents[1] / "playwright.config.js"


def test_start_e2e_keeps_minimal_prerequisites_before_optional_demo_seed():
    script = START_E2E.read_text()
    migrate = "$PYTHON src/manage.py migrate --noinput"
    optional_seed = 'if [[ "${SEED_LOCAL_TEST_DB:-0}" == "1" ]]'

    assert migrate in script
    assert optional_seed in script
    assert script.index(migrate) < script.index(optional_seed)
    minimal_setup = script[script.index(migrate) + len(migrate) : script.index(optional_seed)]
    assert 'name="E2E-Lagerzugang"' in minimal_setup
    assert "CampKioskAccess" in minimal_setup
    assert 'access.set_pin("864208")' in minimal_setup
    assert "src/db.sqlite3" not in script


def test_start_e2e_resolves_absolute_sqlite_database_paths():
    script = START_E2E.read_text()

    assert 'db_path="${DATABASE_URL#sqlite://}"' in script


@pytest.fixture
def schema_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    run_dir = tmp_path / "camptower-e2e-contract"
    run_dir.mkdir()
    with closing(sqlite3.connect(run_dir / "schema.sqlite3")) as connection, connection:
        connection.execute("CREATE TABLE fixture_state (value TEXT NOT NULL)")
        connection.execute("INSERT INTO fixture_state VALUES ('pristine')")
    return run_dir


def test_sqlite_snapshot_clone_isolates_each_target_and_source(schema_dir):
    snapshot = schema_dir / "schema.sqlite3"
    worker = schema_dir / "e2e_3101_0.sqlite3"
    isolated_case = schema_dir / "e2e_camp_list_4001.sqlite3"
    clone_snapshot(schema_dir, worker)
    clone_snapshot(schema_dir, isolated_case)
    with closing(sqlite3.connect(worker)) as connection, connection:
        connection.execute("UPDATE fixture_state SET value = 'worker changed'")
    for pristine in (snapshot, isolated_case):
        with closing(sqlite3.connect(pristine)) as connection:
            assert connection.execute("SELECT value FROM fixture_state").fetchall() == [("pristine",)]


def test_schema_copy_refuses_unrelated_paths_existing_targets_and_symlinks(schema_dir):
    snapshot = schema_dir / "schema.sqlite3"
    worker = schema_dir / "e2e_3101_0.sqlite3"
    sibling = schema_dir.parent / worker.name
    sibling.write_text("untouched")
    with pytest.raises(ValueError):
        clone_snapshot(schema_dir, sibling)
    with pytest.raises(ValueError):
        clone_snapshot(schema_dir, schema_dir / "unrelated.sqlite3")
    worker.symlink_to(sibling)
    with pytest.raises(ValueError):
        clone_snapshot(schema_dir, worker)
    assert sibling.read_text() == "untouched"
    worker.unlink()
    worker.write_text("live")
    with pytest.raises(FileExistsError):
        clone_snapshot(schema_dir, worker)
    assert worker.read_text() == "live"
    snapshot.unlink()
    with pytest.raises(FileNotFoundError):
        clone_snapshot(schema_dir, worker)


def test_invalid_schema_is_never_used_as_a_worker_database(schema_dir):
    snapshot = schema_dir / "schema.sqlite3"
    worker = schema_dir / "e2e_3101_0.sqlite3"
    snapshot.write_bytes(b"broken")
    with pytest.raises(sqlite3.DatabaseError):
        clone_snapshot(schema_dir, worker)
    assert list(schema_dir.iterdir()) == [snapshot]


def test_playwright_invocation_makes_and_cleans_one_local_schema_snapshot():
    setup = GLOBAL_SETUP.read_text()
    config = PLAYWRIGHT_CONFIG.read_text()

    assert 'globalSetup: "./tests/e2e/globalSetup.js"' in config
    assert 'mkdtempSync(path.join(os.tmpdir(), "camptower-e2e-"))' in setup
    assert '"migrate", "--noinput"' in setup
    assert "E2E_DB_SNAPSHOT_DIR = runDir" in setup
    assert "return async () =>" in setup
    assert "fs.rmSync(runDir, { recursive: true, force: true })" in setup


def test_e2e_server_clones_snapshot_then_runs_target_migrations_and_seeds():
    script = START_E2E.read_text()
    clone = "tests/e2e/sqlite_snapshot.py"
    migrate = "$PYTHON src/manage.py migrate --noinput"
    optional_seed = 'if [[ "${SEED_LOCAL_TEST_DB:-0}" == "1" ]]'

    assert clone in script
    assert script.index(clone) < script.index(migrate) < script.index(optional_seed)
    assert 'else\n  rm -f "$db_path"\nfi' in script


def test_e2e_settings_keep_uploads_and_backups_in_separate_worker_directories(schema_dir, monkeypatch):
    from config import settings

    monkeypatch.setenv("E2E_DB_SNAPSHOT_DIR", str(schema_dir))
    paths = set()
    for name in ("e2e_3101_0", "e2e_3101_1", "e2e_camp_list_4001"):
        target = schema_dir / f"{name}.sqlite3"
        clone_snapshot(schema_dir, target)
        monkeypatch.setitem(
            settings.DATABASES, "default", {"ENGINE": "django.db.backends.sqlite3", "NAME": str(target)}
        )
        worker = runpy.run_module("tests.e2e.server_settings")
        for key in ("MEDIA_ROOT", "BACKUP_DIR"):
            assert worker[key].parent == schema_dir
            assert worker[key] not in paths
            paths.add(worker[key])
    assert len(paths) == 6
    foreign = schema_dir.parent / "e2e_3101_0.sqlite3"
    monkeypatch.setitem(settings.DATABASES, "default", {"ENGINE": "django.db.backends.sqlite3", "NAME": str(foreign)})
    with pytest.raises(ValueError):
        runpy.run_module("tests.e2e.server_settings")
    assert 'process.env.DJANGO_SETTINGS_MODULE = "tests.e2e.server_settings"' in GLOBAL_SETUP.read_text()


def test_only_playwright_uses_low_cost_salted_pbkdf2(schema_dir, monkeypatch):
    from django.contrib.auth.hashers import PBKDF2PasswordHasher, check_password, get_hasher, make_password
    from django.test import override_settings

    from config import settings

    target = schema_dir / "e2e_3101_0.sqlite3"
    clone_snapshot(schema_dir, target)
    monkeypatch.setenv("E2E_DB_SNAPSHOT_DIR", str(schema_dir))
    monkeypatch.setitem(settings.DATABASES, "default", {"ENGINE": "django.db.backends.sqlite3", "NAME": str(target)})
    worker = runpy.run_module("tests.e2e.server_settings")
    with override_settings(PASSWORD_HASHERS=worker["PASSWORD_HASHERS"]):
        hasher = get_hasher()
        assert isinstance(hasher, PBKDF2PasswordHasher)
        assert 0 < hasher.iterations < PBKDF2PasswordHasher.iterations
        encoded = make_password("synthetic")
        assert encoded != make_password("synthetic")
        assert check_password("synthetic", encoded)
        assert not check_password("wrong", encoded)
    assert type(get_hasher()) is PBKDF2PasswordHasher
