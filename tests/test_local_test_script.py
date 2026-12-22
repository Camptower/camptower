from pathlib import Path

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
