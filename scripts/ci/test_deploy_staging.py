"""Focused contract tests for the post-promotion Render staging trigger."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

import deploy_staging

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "docker.yml"

DIGEST = "sha256:" + "a" * 64
SHA = "b" * 40
HOOK = "https://api.render.com/deploy/srv-test?key=synthetic-secret"


class FakeResponse:
    def __init__(self, status: int) -> None:
        self.status = status

    def close(self) -> None:
        pass

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_: object) -> None:
        return None


class DeployHookTests(unittest.TestCase):
    def test_posts_url_encoded_immutable_app_digest_only(self) -> None:
        seen: list[Request] = []

        def opener(request: Request, **kwargs: object) -> FakeResponse:
            seen.append(request)
            self.assertEqual(kwargs.get("timeout"), 30)
            return FakeResponse(200)

        result = deploy_staging.deploy(HOOK, DIGEST, SHA, opener=opener)
        self.assertEqual(result, "triggered")
        self.assertEqual(len(seen), 1)
        request = seen[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.data, b"")
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(query["key"], ["synthetic-secret"])
        self.assertEqual(query["imgURL"], [f"ghcr.io/camptower/camptower@{DIGEST}"])
        self.assertIn("imgURL=ghcr.io%2Fcamptower%2Fcamptower%40sha256%3A", request.full_url)
        self.assertEqual(request.get_header("Content-type"), "application/x-www-form-urlencoded")

    def test_202_means_queued_not_deployed(self) -> None:
        result = deploy_staging.deploy(HOOK, DIGEST, SHA, opener=lambda *_a, **_k: FakeResponse(202))
        self.assertEqual(result, "queued")

    def test_409_is_suspended_failure_and_is_not_retried(self) -> None:
        calls = 0

        def opener(*_args: object, **_kwargs: object) -> FakeResponse:
            nonlocal calls
            calls += 1
            raise HTTPError(HOOK, 409, "suspended synthetic secret", {}, None)

        with self.assertRaisesRegex(RuntimeError, r"409") as raised:
            deploy_staging.deploy(HOOK, DIGEST, SHA, opener=opener)
        self.assertEqual(calls, 1)
        self.assertNotIn("synthetic-secret", str(raised.exception))

    def test_other_http_errors_are_generic_and_do_not_leak_hook(self) -> None:
        def opener(*_args: object, **_kwargs: object) -> FakeResponse:
            raise HTTPError(HOOK, 500, "body contains synthetic-secret", {}, None)

        with self.assertRaises(RuntimeError) as raised:
            deploy_staging.deploy(HOOK, DIGEST, SHA, opener=opener)
        self.assertNotIn("synthetic-secret", str(raised.exception))
        self.assertNotIn("api.render.com", str(raised.exception))

    def test_redirect_is_not_followed(self) -> None:
        # Exercise urllib's real redirect handler, replacing only the HTTPS transport.
        from email.message import Message
        from urllib.request import HTTPSHandler

        response = FakeResponse(302)
        response.code = 302
        response.msg = "Found"
        headers = Message()
        headers["Location"] = "https://example.test/"
        response.info = lambda: headers
        with patch.object(HTTPSHandler, "https_open", return_value=response) as https:
            with self.assertRaisesRegex(RuntimeError, "302"):
                deploy_staging.deploy(HOOK, DIGEST, SHA)
        self.assertEqual(https.call_count, 1)

    def test_rejects_non_render_urls_bad_digest_and_bad_commit_before_io(self) -> None:
        calls = 0

        def opener(*_args: object, **_kwargs: object) -> FakeResponse:
            nonlocal calls
            calls += 1
            return FakeResponse(200)

        for url, digest, sha in (
            (HOOK, DIGEST, "c" * 39),
            (HOOK, "latest", SHA),
            (HOOK, DIGEST + "\n", SHA),
            (HOOK, "sha256:" + "A" * 64, SHA),
            (HOOK + "&imgURL=latest", DIGEST, SHA),
            (HOOK + "&key=duplicate", DIGEST, SHA),
            (HOOK + "&ref=other", DIGEST, SHA),
            (HOOK.replace("https:", "http:"), DIGEST, SHA),
            (HOOK.replace("synthetic-secret", ""), DIGEST, SHA),
            ("https://example.test/deploy/srv?key=x", DIGEST, SHA),
        ):
            with self.subTest(url=url, digest=digest, sha=sha):
                with self.assertRaises((ValueError, RuntimeError)):
                    deploy_staging.deploy(url, digest, sha, opener=opener)
        self.assertEqual(calls, 0)


class MainEntryTests(unittest.TestCase):
    def test_cli_redacts_request_failures(self) -> None:
        env = {"RENDER_STAGING_DEPLOY_HOOK_URL": HOOK, "IMAGE_DIGEST": DIGEST, "TESTED_SHA": SHA}

        def fail(*_args: object, **_kwargs: object) -> FakeResponse:
            raise URLError(HOOK)

        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(deploy_staging.main(env, opener=fail, argv=[]), 1)
        self.assertNotIn("synthetic-secret", output.getvalue())
        self.assertNotIn("api.render.com", output.getvalue())

    def test_missing_secret_skips_without_request_or_secret_output(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        calls = 0

        def opener(*_args: object, **_kwargs: object) -> FakeResponse:
            nonlocal calls
            calls += 1
            return FakeResponse(200)

        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = deploy_staging.main({"IMAGE_DIGEST": DIGEST, "TESTED_SHA": SHA}, opener=opener)
        self.assertEqual(result, 0)
        self.assertEqual(calls, 0)
        self.assertIn("skipped", stdout.getvalue())
        self.assertNotIn("synthetic-secret", stdout.getvalue() + stderr.getvalue())

    def test_docs_only_run_never_emits_deploy_approval(self) -> None:
        payload = {
            "jobs": [
                {"name": name, "status": "completed", "conclusion": outcome}
                for name, outcome in (("Change scope", "success"), ("Quality", "skipped"), ("CI gate", "success"))
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            path.write_text(json.dumps(payload))
            output = Path(directory) / "output"
            output.touch()
            with contextlib.redirect_stdout(io.StringIO()):
                result = deploy_staging.main(
                    {"CI_JOBS_FILE": str(path), "GITHUB_OUTPUT": str(output)}, argv=["verify-ci"]
                )
            self.assertEqual(result, 0)
            self.assertEqual(output.read_text(), "")

    def test_unknown_command_cannot_trigger_deploy(self) -> None:
        env = {"RENDER_STAGING_DEPLOY_HOOK_URL": HOOK, "IMAGE_DIGEST": DIGEST, "TESTED_SHA": SHA}
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertNotEqual(deploy_staging.main(env, opener=lambda *_a, **_k: self.fail(), argv=["verify"]), 0)

    def test_partial_skip_is_not_full_ci(self) -> None:
        names = sorted(deploy_staging._FULL_CI_JOB_NAMES)
        payload = {"jobs": [{"name": name, "status": "completed", "conclusion": "success"} for name in names]}
        payload["jobs"][4]["conclusion"] = "skipped"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            path.write_text(json.dumps(payload))
            stdout = io.StringIO()
            stderr = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                result = deploy_staging.main({"CI_JOBS_FILE": str(path)}, argv=["verify-ci"])
        self.assertEqual(result, 1)
        self.assertIn("Full CI verification failed", stderr.getvalue())

    def test_ci_jobs_file_requires_complete_success_set(self) -> None:
        payload = {
            "jobs": [
                {"name": name, "status": "completed", "conclusion": "success"}
                for name in deploy_staging._FULL_CI_JOB_NAMES
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            path.write_text(json.dumps(payload))
            stdout = io.StringIO()
            output = Path(directory) / "output"
            with contextlib.redirect_stdout(stdout):
                result = deploy_staging.main(
                    {"CI_JOBS_FILE": str(path), "GITHUB_OUTPUT": str(output)}, argv=["verify-ci"]
                )
            self.assertEqual(output.read_text(), "approved=true\n")
        self.assertEqual(result, 0)
        self.assertIn("verification passed", stdout.getvalue())


class WorkflowTrustTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workflow = WORKFLOW.read_text()

    def test_staging_waits_for_completed_ci_and_successful_app_promotion(self) -> None:
        self.assertRegex(self.workflow, r"(?s)deploy-staging:.*?needs:\s*docker-publish")
        self.assertRegex(self.workflow, r"(?s)deploy-staging:.*?needs\.docker-publish\.result\s*==\s*'success'")
        self.assertRegex(self.workflow, r"(?s)deploy-staging:.*?workflow_run\.conclusion\s*==\s*'success'")
        self.assertRegex(self.workflow, r"(?s)deploy-staging:.*?workflow_run\.event\s*==\s*'push'")
        self.assertRegex(self.workflow, r"(?s)deploy-staging:.*?workflow_run\.head_branch\s*==\s*'main'")
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository", self.workflow)
        self.assertIn("actions: read", self.workflow)

    def test_deploy_uses_promotion_output_digest_and_exact_tested_sha(self) -> None:
        publish = self.workflow.split("\n  docker-publish:", 1)[1].split("\n  deploy-staging:", 1)[0]
        self.assertIn("steps.latest-promotion.outcome == 'success'", publish)
        self.assertIn("steps.app-build.outputs.digest", publish)
        self.assertIn("IMAGE_DIGEST: ${{ needs.docker-publish.outputs.app_digest }}", self.workflow)
        self.assertRegex(self.workflow, r"(?s)deploy-staging:.*?TESTED_SHA:.*?workflow_run\.head_sha")
        self.assertIn("ghcr.io/camptower/camptower", self.workflow)
        self.assertNotRegex(self.workflow, r"(?m)^\s*IMAGE_DIGEST:.*?:latest\s*$")

    def test_full_ci_job_conclusions_guard_against_docs_only_skips(self) -> None:
        job = self.workflow.split("\n  deploy-staging:", 1)[1].split("\n  docker-publish-dev:", 1)[0]
        self.assertIn("github.repository == 'Camptower/camptower'", job)
        for actor in (
            "workflow_run.actor.login",
            "workflow_run.triggering_actor.login",
            "github.actor",
            "github.triggering_actor",
        ):
            self.assertIn(f"{actor} != 'dependabot[bot]'", job)
        self.assertIn("persist-credentials: false", job)
        self.assertNotIn("write", job)
        self.assertIn("group: render-staging-deploy", job)
        self.assertEqual(job.count("steps.ci.outputs.approved == 'true'"), 2)
        self.assertIn("workflow_run.id", job)
        self.assertIn("workflow_run.run_attempt", job)
        self.assertIn("/attempts/$CI_RUN_ATTEMPT/jobs", job)
        self.assertIn("commits/main", job)
        self.assertIn('test "$latest_sha" = "$TESTED_SHA"', job)
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository", job)
        self.assertIn("github.event.workflow_run.path == '.github/workflows/ci.yml'", job)
        for step in job.split("      - name: ")[1:]:
            if "run:" in step:
                run_body = step.split("run:", 1)[1].split("\n      - name:", 1)[0]
                self.assertNotIn("${{", run_body)
        self.assertNotIn("continue-on-error: true", job)

    def test_optional_secret_skip_does_not_break_other_installs(self) -> None:
        job = self.workflow.split("\n  deploy-staging:", 1)[1].split("\n  docker-publish-dev:", 1)[0]
        self.assertIn("HAS_HOOK: ${{ secrets.RENDER_STAGING_DEPLOY_HOOK_URL != '' }}", job)
        self.assertIn("secrets.RENDER_STAGING_DEPLOY_HOOK_URL", job)
        self.assertIn("RENDER_STAGING_DEPLOY_HOOK_URL: ${{ secrets.RENDER_STAGING_DEPLOY_HOOK_URL }}", job)
        self.assertIn("hook is not configured; skipped", job)
        self.assertNotRegex(job, r"(?i)echo\s+.*RENDER_STAGING_DEPLOY_HOOK_URL")


if __name__ == "__main__":
    unittest.main()
