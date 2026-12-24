"""Trigger a Render image-backed staging deploy from a verified CI promotion."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from http.client import HTTPException, HTTPResponse
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

APP_IMAGE = "ghcr.io/camptower/camptower"
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_FULL_CI_JOB_NAMES = {
    "Change scope",
    "Quality",
    "Python tests",
    "PostgreSQL security concurrency tests",
    "Browser UI tests (chromium)",
    "Browser UI tests (firefox)",
    "Browser UI tests (webkit)",
    "Position report benchmark (sqlite)",
    "Position report benchmark (postgresql)",
    "CI gate",
}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def build_request(hook_url: str, digest: str, tested_sha: str) -> Request:
    """Build a POST request for one immutable, CI-tested application image."""
    if not _DIGEST_RE.fullmatch(digest):
        raise ValueError("Invalid application image digest.")
    if not _SHA_RE.fullmatch(tested_sha):
        raise ValueError("Invalid tested commit SHA.")

    try:
        parsed = urlsplit(hook_url)
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid Render deploy hook URL.") from None
    if (
        parsed.scheme != "https"
        or parsed.hostname != "api.render.com"
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or not re.fullmatch(r"/deploy/srv-[A-Za-z0-9_-]+", parsed.path)
    ):
        raise ValueError("Invalid Render deploy hook URL.")

    query = parse_qs(parsed.query, keep_blank_values=True)
    if set(query) != {"key"} or len(query["key"]) != 1 or not query["key"][0]:
        raise ValueError("Invalid Render deploy hook URL parameters.")

    image_url = f"{APP_IMAGE}@{digest}"
    request_url = urlunsplit(parsed._replace(query=urlencode({"key": query["key"][0], "imgURL": image_url})))
    return Request(
        request_url,
        data=b"",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )


def full_ci_passed(payload: object) -> bool:
    """Return False for a docs-only run and reject incomplete or ambiguous evidence."""
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise ValueError("Invalid CI jobs response.")
    jobs = payload["jobs"]
    if payload.get("total_count", len(jobs)) != len(jobs):
        raise ValueError("Incomplete CI jobs response.")
    results: dict[str, str] = {}
    for job in jobs:
        if not isinstance(job, dict) or job.get("status") != "completed":
            raise ValueError("Incomplete CI job.")
        name, result = job.get("name"), job.get("conclusion")
        if not isinstance(name, str) or name in results or result not in ("success", "skipped"):
            raise ValueError("Ambiguous or unsuccessful CI job.")
        results[name] = result

    # A docs-only run can report one skipped entry per unexpanded matrix.
    if results.get("Quality") == "skipped" and {k for k, v in results.items() if v == "success"} == {
        "Change scope",
        "CI gate",
    }:
        return False
    if not _FULL_CI_JOB_NAMES.issubset(results) or "skipped" in results.values():
        raise ValueError("Full CI has missing or skipped jobs.")
    return True


def actions_api(path: str) -> dict:
    """Read a GitHub Actions response without forwarding API diagnostics to the logs."""
    result = subprocess.run(
        ["gh", "api", f"repos/Camptower/camptower/actions/{path}"],
        capture_output=True,
        check=True,
        timeout=15,
    )
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict):
        raise ValueError("Invalid GitHub Actions response.")
    return payload


def required_runs(sha: str) -> dict[str, dict]:
    """Select one run per workflow, including pending attempts in the decision."""
    response = actions_api(f"runs?branch=main&event=push&head_sha={sha}&per_page=100")
    runs = response.get("workflow_runs")
    if not isinstance(runs, list) or response.get("total_count") != len(runs):
        raise ValueError("Incomplete workflow response.")
    selected = {}
    for path, name in (
        (".github/workflows/ci.yml", "Tests"),
        (".github/workflows/security.yml", "Security Scan"),
        (".github/workflows/dast.yml", "DAST ZAP Scan"),
    ):
        matches = [run for run in runs if isinstance(run, dict) and run.get("path") == path]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous main workflow.")
        run = matches[0]
        if (
            run.get("name") != name
            or run.get("head_branch") != "main"
            or run.get("event") != "push"
            or run.get("head_sha") != sha
            or any(
                not isinstance(run.get(key), dict) or run[key].get("full_name") != "Camptower/camptower"
                for key in ("repository", "head_repository")
            )
            or any(type(run.get(key)) is not int or run[key] <= 0 for key in ("id", "run_attempt"))
        ):
            raise ValueError("Untrusted main workflow.")
        selected[name] = run
    return selected


def verify_main_workflows(env: Mapping[str, str]) -> None:
    """Require successful attempts for the exact push before approving the hook."""
    sha = env["TESTED_SHA"]
    if not _SHA_RE.fullmatch(sha):
        raise ValueError("Invalid tested revision.")
    for attempt in range(3):
        runs = required_runs(sha)
        tests = runs["Tests"]
        if str(tests["id"]) != env["CI_RUN_ID"] or str(tests["run_attempt"]) != env["CI_RUN_ATTEMPT"]:
            raise ValueError("Superseded Tests attempt.")
        pending = False
        for run in runs.values():
            if run.get("status") in ("queued", "in_progress", "waiting", "pending") and run.get("conclusion") is None:
                pending = True
            elif run.get("status") != "completed" or run.get("conclusion") != "success":
                raise ValueError("Unsuccessful main workflow.")
        if not pending:
            break
        if attempt == 2:
            raise ValueError("Main workflows still pending.")
        time.sleep(20)

    for workflow, required_job in (
        ("Security Scan", "Trivy vulnerability scanner"),
        ("DAST ZAP Scan", "OWASP ZAP Baseline Scan (trusted)"),
    ):
        run = runs[workflow]
        response = actions_api(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")
        jobs = response.get("jobs")
        if not isinstance(jobs, list) or response.get("total_count") != len(jobs):
            raise ValueError("Incomplete jobs response.")
        matches = [job for job in jobs if isinstance(job, dict) and job.get("name") == required_job]
        if len(matches) != 1 or matches[0].get("status") != "completed" or matches[0].get("conclusion") != "success":
            raise ValueError("Required main job did not succeed.")


def deploy(
    hook_url: str,
    digest: str,
    tested_sha: str,
    opener: Callable[..., HTTPResponse] | None = None,
) -> str:
    """Trigger Render once, returning ``triggered`` or ``queued``.

    HTTP response bodies and hook URL are intentionally not exposed in errors.
    HTTP 409 is a suspended or unavailable service and is never retried.
    """
    request = build_request(hook_url, digest, tested_sha)
    open_request = opener or build_opener(_NoRedirect()).open
    try:
        response = open_request(request, timeout=30)
    except HTTPError as error:
        if error.code == 409:
            raise RuntimeError(
                "Render deploy hook returned HTTP 409: service suspended or workspace unavailable; no retry made."
            ) from None
        raise RuntimeError(f"Render deploy hook returned HTTP {error.code}.") from None
    except (URLError, TimeoutError, OSError, HTTPException):
        raise RuntimeError("Render deploy hook request failed.") from None

    with response as result:
        status = result.status
    if status == 200:
        return "triggered"
    if status == 202:
        return "queued"
    raise RuntimeError(f"Render deploy hook returned unexpected HTTP {status}.")


def main(
    env: dict[str, str] | None = None,
    opener: Callable[..., HTTPResponse] | None = None,
    argv: Sequence[str] | None = None,
) -> int:
    environment = os.environ if env is None else env
    arguments = sys.argv[1:] if argv is None else argv
    if arguments == ["verify-ci"]:
        jobs_file = environment.get("CI_JOBS_FILE", "")
        if not jobs_file:
            print("Full CI verification failed.", file=sys.stderr)
            return 1
        try:
            if not full_ci_passed(json.loads(Path(jobs_file).read_text())):
                print("Docs-only CI run. Skipping staging.")
                return 0
            verify_main_workflows(environment)
            with Path(environment["GITHUB_OUTPUT"]).open("a") as output:
                output.write("approved=true\n")
        except (KeyError, OSError, ValueError, subprocess.SubprocessError):
            print("Full CI verification failed.", file=sys.stderr)
            return 1
        print("Full CI job verification passed.")
        return 0

    if arguments:
        print("Unexpected staging command.", file=sys.stderr)
        return 1
    hook_url = environment.get("RENDER_STAGING_DEPLOY_HOOK_URL", "")
    digest = environment.get("IMAGE_DIGEST", "")
    tested_sha = environment.get("TESTED_SHA", "")
    if not hook_url:
        print("Staging deploy hook is not configured; skipped.")
        return 0
    try:
        result = deploy(hook_url, digest, tested_sha, opener=opener)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    except ValueError:
        print("Render deploy hook configuration is invalid.", file=sys.stderr)
        return 1
    if result == "triggered":
        print("Render staging deploy triggered (HTTP 200); deployment health is not yet verified.")
    else:
        print("Render staging deploy queued (HTTP 202); deployment health is not yet verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
