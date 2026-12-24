"""Tests for the immutable image revision marker checker."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "docker" / "check-image-revision.sh"
VALID = "0123456789abcdef0123456789abcdef01234567"


class ImageRevisionCheckTests(unittest.TestCase):
    def run_checker(
        self, marker_text: str | None, app_revision: str, *, mode: int = 0o444
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "camptower-revision"
            if marker_text is not None:
                marker.write_text(marker_text)
                marker.chmod(mode)
            env = {"APP_REVISION": app_revision, "PATH": "/usr/bin:/bin"}
            checker = Path(directory) / "check-image-revision.sh"
            checker.write_text(CHECKER.read_text().replace("/usr/local/share/camptower-revision", str(marker)))
            return subprocess.run(["sh", str(checker)], env=env, text=True, capture_output=True, check=False)

    def test_accepts_matching_immutable_revision(self) -> None:
        result = self.run_checker(f"{VALID}\n", VALID)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_missing_marker(self) -> None:
        result = self.run_checker(None, VALID)
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_writable_marker(self) -> None:
        result = self.run_checker(f"{VALID}\n", VALID, mode=0o644)
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_unknown_invalid_zero_or_mismatched_revision(self) -> None:
        for marker_value, app_revision in (
            ("unknown\n", "unknown"),
            ("0" * 40 + "\n", "0" * 40),
            ("A" * 40 + "\n", "A" * 40),
            (f"{VALID}\n", "f" * 40),
            (f"{VALID} extra\n", VALID),
            (f"{VALID}\n{VALID}\n", VALID),
            (VALID, VALID),
            (f"{VALID}\n", ""),
            (f"{VALID}\n\n", VALID),
            (f"{VALID}\x00\n", VALID),
        ):
            with self.subTest(marker=marker_value, app_revision=app_revision):
                result = self.run_checker(marker_value, app_revision)
                self.assertNotEqual(result.returncode, 0)

    def test_rejects_app_revision_override_without_echoing_value(self) -> None:
        override = "f" * 40
        result = self.run_checker(f"{VALID}\n", override)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(override, result.stdout + result.stderr)

    def test_image_contract_is_exercised_in_docker_test(self) -> None:
        workflow = (ROOT / ".github/workflows/docker.yml").read_text().split("\n  docker-publish:", 1)[0]
        self.assertIn("python scripts/ci/test_image_revision.py", workflow)
        self.assertIn("--entrypoint /usr/local/bin/check-image-revision camptower:test", workflow)
        self.assertIn("APP_REVISION=unknown", workflow)

    def test_development_unknown_image_remains_buildable(self) -> None:
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.assertIn("ARG APP_REVISION=unknown", dockerfile)
        self.assertIn("/usr/local/share/camptower-revision", dockerfile)
        self.assertIn("/usr/local/bin/check-image-revision", dockerfile)


if __name__ == "__main__":
    unittest.main()
