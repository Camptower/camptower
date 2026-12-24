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


class RequiredMainWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runs = [
            {
                "id": index,
                "run_attempt": 2,
                "name": name,
                "path": f".github/workflows/{path}.yml",
                "event": "push",
                "head_branch": "main",
                "head_sha": SHA,
                "status": "completed",
                "conclusion": "success",
                "repository": {"full_name": "Camptower/camptower"},
                "head_repository": {"full_name": "Camptower/camptower"},
            }
            for index, (name, path) in enumerate(
                (("Tests", "ci"), ("Security Scan", "security"), ("DAST ZAP Scan", "dast")), 1
            )
        ]
        self.security = {"name": "Trivy vulnerability scanner", "status": "completed", "conclusion": "success"}
        self.dast = {"name": "OWASP ZAP Baseline Scan (trusted)", "status": "completed", "conclusion": "success"}
        self.pr = {"name": "OWASP ZAP Baseline Scan", "status": "completed", "conclusion": "skipped"}
        self.env = {"TESTED_SHA": SHA, "CI_RUN_ID": "1", "CI_RUN_ATTEMPT": "2"}

    def api(self, path: str) -> dict:
        if path == f"runs?branch=main&event=push&head_sha={SHA}&per_page=100":
            return {"total_count": len(self.runs), "workflow_runs": self.runs}
        if path == "runs/2/attempts/2/jobs?per_page=100":
            return {"total_count": 1, "jobs": [self.security]}
        if path == "runs/3/attempts/2/jobs?per_page=100":
            return {"total_count": 2, "jobs": [self.pr, self.dast]}
        self.fail(f"Unexpected API path {path}")

    def check(self) -> None:
        with patch.object(deploy_staging, "actions_api", side_effect=self.api), patch("time.sleep"):
            deploy_staging.verify_main_workflows(self.env)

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
            with (
                contextlib.redirect_stdout(stdout),
                patch.object(deploy_staging, "actions_api", side_effect=self.api),
            ):
                result = deploy_staging.main(
                    dict(self.env, CI_JOBS_FILE=str(path), GITHUB_OUTPUT=str(output)), argv=["verify-ci"]
                )
            self.assertEqual(output.read_text(), "approved=true\n")
        self.assertEqual(result, 0)
        self.assertIn("verification passed", stdout.getvalue())

    def test_pending_workflow_wait_is_bounded(self) -> None:
        self.runs[1].update(status="in_progress", conclusion=None)
        with patch.object(deploy_staging, "actions_api", side_effect=self.api) as api, patch("time.sleep") as sleep:
            with self.assertRaises(ValueError):
                deploy_staging.verify_main_workflows(self.env)
            self.assertEqual(api.call_count, 3)
            self.assertEqual([call.args for call in sleep.call_args_list], [(20,), (20,)])

    def test_pending_scan_can_complete_during_wait(self) -> None:
        self.runs[2].update(status="queued", conclusion=None)

        def finish(seconds: int) -> None:
            self.assertEqual(seconds, 20)
            self.runs[2].update(status="completed", conclusion="success")

        with patch.object(deploy_staging, "actions_api", side_effect=self.api), patch("time.sleep", side_effect=finish):
            deploy_staging.verify_main_workflows(self.env)

    def test_incomplete_actions_response_cannot_approve(self) -> None:
        with (
            patch.object(deploy_staging, "actions_api", return_value={"total_count": 4, "workflow_runs": self.runs}),
            self.assertRaises(ValueError),
        ):
            deploy_staging.verify_main_workflows(self.env)

    def test_exact_attempt_and_main_jobs_allow_pr_only_skip(self) -> None:
        self.check()

    def test_wrong_run_or_attempt_does_not_approve(self) -> None:
        for field, value in (("id", 99), ("run_attempt", 1)):
            with self.subTest(field=field), patch.dict(self.runs[0], {field: value}), self.assertRaises(ValueError):
                self.check()

    def test_block_missing_duplicate_wrong_or_unsuccessful_workflows(self) -> None:
        for index in (1, 2):
            original = self.runs[index]
            for field, value in (
                ("event", "schedule"),
                ("head_branch", "feature"),
                ("head_sha", "f" * 40),
                ("name", "Tests"),
                ("path", ".github/workflows/other.yml"),
                ("head_repository", {"full_name": "some/fork"}),
                ("repository", None),
                ("status", "queued"),
                ("status", "in_progress"),
                ("conclusion", "skipped"),
                ("conclusion", "failure"),
                ("conclusion", "cancelled"),
                ("run_attempt", 0),
            ):
                with (
                    self.subTest(index=index, field=field, value=value),
                    patch.dict(original, {field: value}),
                    self.assertRaises(ValueError),
                ):
                    self.check()
            self.runs.append(original)
            with self.assertRaises(ValueError):
                self.check()
            self.runs.pop()
            self.runs.pop(index)
            with self.assertRaises(ValueError):
                self.check()
            self.runs.insert(index, original)

    def test_required_job_cannot_be_absent_incomplete_or_skipped(self) -> None:
        for job in (self.security, self.dast):
            for field, value in (
                ("status", "in_progress"),
                ("name", "wrong"),
                ("conclusion", "failure"),
                ("conclusion", "skipped"),
            ):
                with (
                    self.subTest(job=job["name"], field=field),
                    patch.dict(job, {field: value}),
                    self.assertRaises(ValueError),
                ):
                    self.check()

    def test_failure_cannot_write_approval(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            output = Path(directory) / "output"
            path.write_text(
                json.dumps(
                    {
                        "jobs": [
                            {"name": name, "status": "completed", "conclusion": "success"}
                            for name in deploy_staging._FULL_CI_JOB_NAMES
                        ]
                    }
                )
            )
            env = dict(self.env, CI_JOBS_FILE=str(path), GITHUB_OUTPUT=str(output))
            with (
                patch.object(deploy_staging, "actions_api", side_effect=self.api),
                patch.dict(self.dast, conclusion="skipped"),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(deploy_staging.main(env, argv=["verify-ci"]), 1)
            self.assertFalse(output.exists())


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

    def test_staging_checks_main_sha_without_render_secret(self) -> None:
        job = self.workflow.split("      - name: Verify the exact full CI run attempt", 1)[1].split(
            "      - name: Recheck", 1
        )[0]
        self.assertIn("TESTED_SHA: ${{ github.event.workflow_run.head_sha }}", job)
        self.assertIn("python scripts/ci/deploy_staging.py verify-ci", job)
        self.assertNotIn("RENDER_STAGING_DEPLOY_HOOK_URL", job)


if __name__ == "__main__":
    unittest.main()
