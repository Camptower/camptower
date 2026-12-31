"""Run the workflow scripts against synthetic GitHub events and an offline API."""

import json
import runpy
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
PATCH = "arp_" + "a" * 32
BRANCH = f"codex-security/{PATCH}"
TITLE = "[Codex Security] Example change"
PREFIX = "fix(security): "
REPO = "example/project"


def workflow(name: str) -> dict[str, Any]:
    return yaml.load((WORKFLOWS / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_daybreak_workflow_permissions_and_validation_order() -> None:
    check = workflow("pr-title.yml")
    assert check["on"] == {"pull_request": {"types": ["opened", "edited", "synchronize"]}}
    assert check["permissions"] == {"pull-requests": "read"}
    wait, main = check["jobs"]["wait-for-title"], check["jobs"]["main"]
    assert "draft" not in str(wait)
    assert "permissions" not in wait and "permissions" not in main
    assert "head.repo.id == github.event.repository.id" in wait["if"]
    assert "startsWith(github.head_ref, 'codex-security/arp_')" in wait["if"]
    assert "startsWith(github.event.pull_request.title, '[Codex Security] ')" in wait["if"]
    assert "continue-on-error" not in str(main)
    assert main["needs"] == "wait-for-title"
    assert main["if"] == "${{ !cancelled() }}"
    assert main["name"] == "Validate PR title"
    assert main["steps"][0]["with"]["types"].split() == (
        "feat fix docs style refactor perf test build ci chore revert".split()
    )

    writer = workflow("daybreak-title.yml")
    assert writer["on"] == {"workflow_run": {"workflows": [check["name"]], "types": ["in_progress"]}}
    assert writer["permissions"] == {}
    assert list(writer["jobs"]) == ["correct"]
    correct = writer["jobs"]["correct"]
    assert correct["permissions"] == {"pull-requests": "write", "issues": "read"}
    assert "draft" not in str(correct)
    assert "workflow_run.event == 'pull_request'" in correct["if"]
    assert "workflow_run.path == '.github/workflows/pr-title.yml'" in correct["if"]
    assert "workflow_run.head_repository.id == github.event.repository.id" in correct["if"]
    for job in (wait, correct):
        assert 1 <= int(job["timeout-minutes"]) <= 3
        (step,) = job["steps"]
        assert step["shell"] == "python"
        assert step["env"] == {"GH_TOKEN": "${{ github.token }}"}
        assert "uses" not in step and "${{" not in step["run"]
        assert "checkout" not in step["run"] and "continue-on-error" not in job


@pytest.fixture
def pr() -> dict[str, Any]:
    return {
        "number": 42,
        "state": "open",
        "head": {"repo": {"id": 1}, "ref": BRANCH, "sha": "b" * 40},
        "draft": True,
        "title": TITLE,
        "body": f"Summary\n\n<!-- codex-security-patch:{PATCH} -->",
    }


def run_step(tmp_path: Path, name: str, job: str, event: dict[str, Any]) -> None:
    (step,) = workflow(name)["jobs"][job]["steps"]
    (tmp_path / "event.json").write_text(json.dumps(event), encoding="utf-8")
    script = tmp_path / f"{job}.py"
    script.write_text(step["run"], encoding="utf-8")
    runpy.run_path(str(script))


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pr: dict[str, Any]) -> dict[str, Any]:
    state: dict[str, Any] = {"app": 1144995, "matches": [pr], "writes": [], "reads": []}

    def request(args: list[str], **kwargs: Any) -> bytes:
        assert args[:2] == ["gh", "api"]
        if args[2:] == [f"repos/{REPO}/pulls?state=open&head=example:{BRANCH}"]:
            return json.dumps(state["matches"]).encode()
        if args[2:] == [f"repos/{REPO}/issues/42"]:
            if "manual" in state:
                pr["title"] = state["manual"]
            app = {"id": state["app"]} if state["app"] else None
            return json.dumps({**pr, "performed_via_github_app": app}).encode()
        if args[2:] == [f"repos/{REPO}/pulls/42"]:
            state["reads"].append(pr["title"])
            return json.dumps(pr).encode()
        assert args[2:] == [f"repos/{REPO}/pulls/42", "--method", "PATCH", "--input", "-"]
        assert kwargs["timeout"] == 15
        data = json.loads(kwargs["input"])
        assert set(data) == {"title"}
        state["writes"].append(data["title"])
        pr.update(data)
        return json.dumps(pr).encode()

    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(tmp_path / "event.json"))
    monkeypatch.setattr(subprocess, "check_output", request)
    monkeypatch.setattr(time, "sleep", lambda _: None)
    return state


def correct(tmp_path: Path, *, number: int | None = None, branch: str = BRANCH, age: int = 0) -> None:
    linked = [{"number": number}] if number else []
    started = datetime.now(UTC) - timedelta(seconds=age)
    run = {"head_branch": branch, "head_sha": "b" * 40, "pull_requests": linked, "run_started_at": started.isoformat()}
    run_step(tmp_path, "daybreak-title.yml", "correct", {"repository": {"id": 1}, "workflow_run": run})


@pytest.mark.parametrize("title", [TITLE, "[Codex Security] $(echo test) `id` '\" ${{ secrets.X }}"])
def test_draft_waits_for_correction_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, api, pr, title) -> None:
    pr["title"] = title
    monkeypatch.setattr(time, "sleep", lambda _: correct(tmp_path, number=42))
    run_step(tmp_path, "pr-title.yml", "wait-for-title", {"action": "opened", "pull_request": pr})
    assert api["reads"] == [title, PREFIX + title]
    correct(tmp_path)
    assert api["writes"] == [PREFIX + title]


@pytest.mark.parametrize("title", [PREFIX + TITLE, "docs: manual correction", "invalid title", "[Codex Security] "])
def test_other_titles_remain_untouched(tmp_path: Path, api, pr, title) -> None:
    pr["title"] = title
    correct(tmp_path)
    assert api["writes"] == []


@pytest.mark.parametrize("case", ["app", "missing_app", "fork", "sha", "branch", "marker", "ambiguous", "closed"])
def test_foreign_or_stale_pr_with_same_prefix_is_not_renamed(tmp_path: Path, api, pr, case) -> None:
    if case == "app":
        api["app"] = 999
    elif case == "missing_app":
        api["app"] = None
    elif case == "fork":
        pr["head"]["repo"]["id"] = 2
    elif case == "marker":
        pr["body"] = pr["body"].replace(PATCH, "arp_" + "f" * 32)
    elif case == "ambiguous":
        api["matches"].append({**pr, "number": 43})
    elif case == "closed":
        pr["state"] = "closed"
    else:
        pr["head"]["sha" if case == "sha" else "ref"] = "other"
    correct(tmp_path)
    assert api["writes"] == []


def test_manual_change_between_reads_survives(tmp_path: Path, api, pr) -> None:
    api["manual"] = "docs: author correction"
    correct(tmp_path)
    assert api["writes"] == []
    assert pr["title"] == api["manual"]


def test_wrong_run_association_or_malformed_branch(tmp_path: Path, api) -> None:
    correct(tmp_path, number=43)
    correct(tmp_path, branch=BRANCH + "&extra")
    assert api["writes"] == []


def test_missing_correction_leaves_invalid_title_for_required_check(tmp_path: Path, api, pr) -> None:
    run_step(tmp_path, "pr-title.yml", "wait-for-title", {"action": "opened", "pull_request": pr})
    assert 1 < len(api["reads"]) <= 25
    assert set(api["reads"]) == {TITLE}
    assert pr["title"] == TITLE
    assert api["writes"] == []


@pytest.mark.parametrize("age", [90, 125])
def test_delayed_writer_cannot_rename_after_the_required_check(tmp_path: Path, api, pr, age: int) -> None:
    run_step(tmp_path, "pr-title.yml", "wait-for-title", {"action": "opened", "pull_request": pr})
    assert api["reads"] == [TITLE] * 24
    correct(tmp_path, number=42, age=age)
    assert api["writes"] == []
    assert pr["title"] == TITLE
