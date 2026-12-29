import os
import subprocess
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import Specifier
from packaging.utils import canonicalize_name
from packaging.version import Version

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_LOCAL_SCRIPT = PROJECT_ROOT / "scripts" / "test-local.sh"
DEV_REQUIREMENTS = PROJECT_ROOT / "requirements-dev.txt"


def test_local_runner_parallelizes_pytest_with_a_portable_serial_fallback() -> None:
    script = TEST_LOCAL_SCRIPT.read_text(encoding="utf-8")
    parallel_tests = ".venv/bin/python -m pytest -n ${pytest_workers} --dist=loadfile --ignore=tests/test_migrations.py"
    migration_tests = ".venv/bin/python -m pytest tests/test_migrations.py"
    parallel_step = f'"Python tests|{parallel_tests}"'
    migration_step = f'"Python migration tests|{migration_tests}"'

    assert 'pytest_workers="${PYTEST_WORKERS:-4}"' in script
    assert '[[ ! "${pytest_workers}" =~ ^[0-9]+$ ]]' in script
    assert parallel_step in script
    assert migration_step in script
    assert script.index(parallel_step) < script.index(migration_step)


def test_dev_requirements_include_portable_xdist_version() -> None:
    requirements = DEV_REQUIREMENTS.read_text(encoding="utf-8").splitlines()

    packages = (Requirement(line) for line in requirements if line.strip() and not line.startswith(("#", "-")))
    (xdist,) = (package for package in packages if canonicalize_name(package.name) == "pytest-xdist")
    assert xdist.marker is None

    bounds = set(xdist.specifier)
    assert Specifier("<4") in bounds
    (minimum,) = bounds - {Specifier("<4")}
    assert minimum.operator == ">="
    version = Version(minimum.version)
    assert not version.is_prerelease
    assert Version("3.8.0") <= version < Version("4")


# The fake tools never invoke Django, pytest, npm or an external database.
_GATE = """#!/usr/bin/env bash
set -eu
name="$*"
case "$*" in
  "-m pytest -n "*) stage=regular ;;
  "-m pytest tests/test_migrations.py"*) stage=migrations ;;
  "run test:e2e") stage=browser ;;
  *) stage=other ;;
esac
printf '%s|%s|%s\\n' "$stage" "$name" "${DATABASE_URL:-unset}" >> calls
if [[ "$stage" != other ]]; then
  touch "$stage.started"
  if [[ "$PARALLEL" == 2 ]]; then
    for attempt in {1..300}; do
      [[ -f migrations.started && -f regular.started && -f browser.started ]] && break
      sleep 0.01
    done
    [[ -f migrations.started && -f regular.started && -f browser.started ]] || exit 8
  elif [[ "$stage" == browser ]]; then
    [[ -f migrations.finished && -f regular.finished ]] || exit 10
  elif [[ "$PARALLEL" == 1 ]]; then
    for attempt in {1..300}; do
      [[ -f migrations.started && -f regular.started ]] && break
      sleep 0.01
    done
    [[ -f migrations.started && -f regular.started ]] || exit 8
  elif [[ "$stage" == migrations ]]; then
    [[ -f regular.finished ]] || exit 9
  fi
  touch "$stage.finished"
  if [[ ",$FAIL_STAGES," == *",$stage,"* ]]; then
    echo "$stage error"
    exit 7
  fi
fi
"""


def _run_stubbed(tmp_path: Path, *, workers="2", database="", parallel=True, failures="", cpus=2):
    python = tmp_path / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    for tool in (python, tmp_path / "npm"):
        tool.write_text(_GATE)
        tool.chmod(0o755)
    node = tmp_path / "node"
    node.write_text(f"#!/usr/bin/env bash\necho {cpus}\n")
    node.chmod(0o755)
    env = os.environ | {
        "CI": "",
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "DATABASE_URL": database,
        "PYTEST_WORKERS": workers,
        "PARALLEL": str(int(parallel)),
        "FAIL_STAGES": failures,
    }
    result = subprocess.run(
        ["bash", str(TEST_LOCAL_SCRIPT)], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=12
    )
    calls = (tmp_path / "calls").read_text().splitlines()
    assert len(calls) == 6, result.stdout
    browser_call = f"browser|run test:e2e|{database or 'unset'}"
    assert calls.count(browser_call) == 1
    if parallel != 2:
        assert calls[-1] == browser_call
    return result, calls


def test_local_runner_overlaps_isolated_python_processes(tmp_path: Path) -> None:
    result, calls = _run_stubbed(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "Bestanden: 6" in result.stdout
    migrations = next(call for call in calls if call.startswith("migrations|"))
    assert "-o cache_dir=" in migrations
    assert migrations.endswith("|sqlite:///:memory:")
    assert next(call for call in calls if call.startswith("regular|")).endswith("|unset")
    logs = next((tmp_path / ".test-local-logs").iterdir())
    assert (logs / "python-tests.log").is_file()
    assert (logs / "python-migration-tests.log").is_file()


@pytest.mark.parametrize(("workers", "database"), [("0", ""), ("1", ""), ("2", "sqlite:///synthetic.sqlite3")])
def test_local_runner_retains_serial_order_for_single_process_or_explicit_database(tmp_path, workers, database):
    result, calls = _run_stubbed(tmp_path, workers=workers, database=database, parallel=False)
    assert result.returncode == 0, result.stdout
    assert calls[4] == f"migrations|-m pytest tests/test_migrations.py|{database or 'unset'}"


@pytest.mark.parametrize("failures", ["regular", "migrations", "regular,migrations"])
def test_local_runner_reports_each_failure_and_still_runs_playwright(tmp_path, failures):
    result, _ = _run_stubbed(tmp_path, failures=failures)
    assert result.returncode == 1
    assert f"Fehlgeschlagen: {len(failures.split(','))}" in result.stdout
    assert "Gesamt: FAIL" in result.stdout
    for line in result.stdout.splitlines():
        if "| FAIL" in line:
            assert line.split("|")[2].strip().removesuffix("s").isdigit()
    for stage in failures.split(","):
        assert f"{stage} error" in result.stdout


@pytest.mark.parametrize("failures", ["", "browser", "regular,migrations,browser"])
def test_local_runner_overlaps_isolated_browsers_when_capacity_allows(tmp_path, failures):
    result, calls = _run_stubbed(tmp_path, cpus=4, parallel=2, failures=failures)
    failed = failures.split(",") if failures else []
    assert result.returncode == int(bool(failed)), result.stdout
    assert f"Bestanden: {6 - len(failed)} | Fehlgeschlagen: {len(failed)}" in result.stdout
    assert next(item for item in calls if item.startswith("migrations|")).endswith("|sqlite:///:memory:")
    for stage in failed:
        assert f"{stage} error" in result.stdout


def test_local_runner_defers_browsers_if_python_uses_available_cores(tmp_path):
    result, _ = _run_stubbed(tmp_path, cpus=4, workers="4")
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("configuration", ["env-file", "custom-settings"])
def test_local_runner_preserves_explicit_project_configuration(tmp_path, monkeypatch, configuration):
    if configuration == "env-file":
        (tmp_path / ".env").touch()
    else:
        monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "synthetic.settings")
    result, calls = _run_stubbed(tmp_path, cpus=4, parallel=False)
    assert result.returncode == 0, result.stdout
    assert calls[4] == "migrations|-m pytest tests/test_migrations.py|unset"
