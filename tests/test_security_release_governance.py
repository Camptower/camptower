"""Governance tests for release security workflows, exceptions, and disclosure docs."""

from __future__ import annotations

import datetime as dt
import gzip
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).parents[1]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
FULL_LOWERCASE_SHA = re.compile(r"^[0-9a-f]{40}$")
PINNED_ACTION = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@([0-9a-f]{40})$")
PLAIN_TRIVY_EXP_TOKEN = re.compile(r"^exp:(\S+)$")
ANY_EXPIRY_LIKE_TOKEN = re.compile(r"^(?:exp|expires|expiry|expired_at)[:=]", re.IGNORECASE)
EXPIRY_DIRECTIVE = re.compile(r"\b(?:exp|expires|expiry|expired_at)\s*[:=]\s*(\S+)", re.IGNORECASE)
EXPIRY_LABEL_WORD = re.compile(r"\b(?:exp|expires|expiry|expired_at)\b(?:\s*[:=])?", re.IGNORECASE)
EXACT_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EXACT_RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})$")
FORBIDDEN_PUBLIC_DOC_PATTERNS = (
    "bypass_actors",
    "required_approving_review_count",
    "strict_required_status_checks_policy",
    "secret_scanning_push_protection",
    "HTTP 404",
)
FORBIDDEN_PUBLIC_DOC_REGEXES = (
    re.compile(r"\b(?:User`?\s+ID|integration_id|Ruleset[^\n]{0,40}\bID)\s*[:`]?\s*\d{4,}", re.IGNORECASE),
)
CONCURRENCY_GROUP = (
    "${{ github.workflow }}-${{ github.event_name }}-${{ github.event.pull_request.number || github.ref }}"
)
EXPECTED_ZAP_IGNORED_RULE_IDS = (
    "10202",
    "10036",
    "10094",
    "10049",
    "90005",
    "10111",
    "10112",
    "10031",
    "10109",
)
CRITICAL_SECURITY_AND_RELEASE_PATHS = (
    ".github/workflows/security.yml",
    ".github/workflows/release.yml",
    ".github/workflows/docker.yml",
    ".github/dependabot.yml",
    ".pre-commit-config.yaml",
    ".githooks/pre-commit",
    ".zap/rules.tsv",
    ".trivyignore",
    "deploy/docker-compose.example.yml",
    "deployment_agent.py",
)


def _load_yaml_base(path: Path) -> dict[str, Any]:
    """Load a YAML mapping using ``BaseLoader`` so ``on`` and scalars stay strings."""
    loaded = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert isinstance(loaded, dict), f"Expected YAML mapping in {path}"
    return loaded


def _workflow_bullet(readme_text: str, workflow_filename: str) -> str:
    """Return the markdown bullet line describing ``workflow_filename`` in workflows README."""
    prefix = f"- `{workflow_filename}`:"
    for line in readme_text.splitlines():
        if line.startswith(prefix):
            return line
    raise AssertionError(f"Missing README bullet for {workflow_filename}")


def _git(repository: Path, *arguments: str) -> str:
    """Run git in ``repository`` and return stripped stdout."""
    result = subprocess.run(["git", *arguments], cwd=repository, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def _change_scope_script() -> str:
    """Extract the shell script executed by the ``change-scope`` job in ``ci.yml``."""
    ci_workflow = _load_yaml_base(WORKFLOWS_DIR / "ci.yml")
    steps = list(ci_workflow["jobs"]["change-scope"]["steps"])
    return str(steps[-1]["run"])


def _run_change_scope(repository: Path, base_sha: str, head_sha: str) -> str:
    """Execute the real ``change-scope`` script in ``repository`` and return its output."""
    output_file = repository / "github-output"
    output_file.write_text("", encoding="utf-8")
    env = {
        **os.environ,
        "BASE_SHA": base_sha,
        "HEAD_SHA": head_sha,
        "GITHUB_OUTPUT": str(output_file),
    }
    subprocess.run(["bash", "-c", _change_scope_script()], cwd=repository, env=env, check=True)
    return output_file.read_text(encoding="utf-8").strip()


def _init_baseline_repo(repository: Path) -> str:
    """Initialize a temporary git repository with one baseline commit and return its SHA."""
    repository.mkdir(parents=True, exist_ok=True)
    _git(repository, "init", "-q")
    _git(repository, "config", "user.email", "test@example.invalid")
    _git(repository, "config", "user.name", "Governance Test")
    (repository / "README.md").write_text("baseline\n", encoding="utf-8")
    _git(repository, "add", "README.md")
    _git(repository, "commit", "-qm", "baseline")
    return _git(repository, "rev-parse", "HEAD")


def _parse_trivy_expiry(raw: str) -> dt.date | dt.datetime | None:
    """Parse an ISO calendar date or timezone-aware RFC3339 timestamp, otherwise return ``None``."""
    candidate = raw.strip()
    if EXACT_ISO_DATE.fullmatch(candidate):
        try:
            return dt.date.fromisoformat(candidate)
        except ValueError:
            return None
    if EXACT_RFC3339.fullmatch(candidate):
        try:
            parsed = dt.datetime.fromisoformat(candidate.replace("z", "Z").replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo is not None else None
    return None


def _normalize_expiry_token(raw_token: str) -> str:
    """Strip trailing prose punctuation from an extracted expiry directive value."""
    return raw_token.rstrip(",;)]}")


def validate_trivyignore_file(path: Path) -> list[str]:
    """Validate that every active entry in a ``.trivyignore`` or ``.trivyignore.yaml`` has rationale and expiry.

    Parameters
    ----------
    path:
        Path to a plain-text ``.trivyignore`` file or YAML ``.trivyignore.yaml`` file.

    Returns
    -------
    list[str]
        Validation error messages; empty when all entries are valid.
    """
    errors: list[str] = []
    text = path.read_text(encoding="utf-8")

    if path.suffix in {".yml", ".yaml"}:
        data = yaml.load(text, Loader=yaml.BaseLoader)
        if data is None:
            return []
        if not isinstance(data, dict):
            return [f"{path.name}: root document must be a mapping"]
        for section in ("vulnerabilities", "misconfigurations", "secrets", "licenses"):
            entries = data.get(section)
            if not entries:
                continue
            if not isinstance(entries, list):
                errors.append(f"{path.name}: section {section!r} must be a list")
                continue
            for index, entry in enumerate(entries, start=1):
                if not isinstance(entry, dict):
                    errors.append(f"{path.name}: {section}[{index}] must be a mapping")
                    continue
                entry_id = str(entry.get("id", "")).strip() or f"{section}[{index}]"
                statement = str(entry.get("statement", "")).strip()
                expired_at = str(entry.get("expired_at", "")).strip()
                if not statement:
                    errors.append(f"{path.name}: {entry_id} missing rationale (statement)")
                if not expired_at or _parse_trivy_expiry(expired_at) is None:
                    errors.append(f"{path.name}: {entry_id} missing valid ISO date or RFC3339 expiry date (expired_at)")
        return errors

    pending_comments: list[str] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            pending_comments.clear()
            continue
        if stripped.startswith("#"):
            pending_comments.append(stripped.lstrip("#").strip())
            continue

        inline_comment = ""
        entry_part = stripped
        if "#" in stripped:
            entry_part, inline_comment = stripped.split("#", 1)
            entry_part = entry_part.strip()
            inline_comment = inline_comment.strip()

        entry_tokens = entry_part.split()
        finding_id = entry_tokens[0]
        option_tokens = entry_tokens[1:]

        comment_parts = [*pending_comments]
        if inline_comment:
            comment_parts.append(inline_comment)
        comment_metadata = " ".join(part for part in comment_parts if part).strip()
        comment_directives = list(EXPIRY_DIRECTIVE.finditer(comment_metadata))

        # Trivy's plain-text .trivyignore parser (pkg/result/ignore.go) skips comment lines and splits on '#',
        # recognizing only exact lowercase exp:YYYY-MM-DD tokens on the finding's own entry line before '#'.
        exact_exp_tokens: list[str] = []
        unsupported_tokens: list[str] = []
        invalid_exp_values: list[str] = []
        parsed_exp_dates: list[dt.date] = []
        for token in option_tokens:
            exact_match = PLAIN_TRIVY_EXP_TOKEN.fullmatch(token)
            if exact_match is not None:
                raw_value = exact_match.group(1)
                exact_exp_tokens.append(token)
                if not EXACT_ISO_DATE.fullmatch(raw_value):
                    invalid_exp_values.append(raw_value)
                else:
                    try:
                        parsed_exp_dates.append(dt.date.fromisoformat(raw_value))
                    except ValueError:
                        invalid_exp_values.append(raw_value)
                continue
            if ANY_EXPIRY_LIKE_TOKEN.match(token):
                unsupported_tokens.append(token)

        if unsupported_tokens:
            errors.append(
                f"{path.name}:{line_number}: {finding_id} unsupported expiry token(s) on entry line: "
                f"{', '.join(unsupported_tokens)} (Trivy requires exact lowercase exp:YYYY-MM-DD)"
            )

        if not exact_exp_tokens:
            if comment_directives:
                errors.append(
                    f"{path.name}:{line_number}: {finding_id} missing entry-line exp:YYYY-MM-DD "
                    "(Trivy ignores comment-only expiry directives)"
                )
            else:
                errors.append(
                    f"{path.name}:{line_number}: {finding_id} missing explicit expiry directive (exp:YYYY-MM-DD)"
                )
        else:
            if invalid_exp_values:
                errors.append(
                    f"{path.name}:{line_number}: {finding_id} invalid exp:YYYY-MM-DD expiry date(s): "
                    f"{', '.join(invalid_exp_values)}"
                )
            if len(exact_exp_tokens) > 1:
                errors.append(f"{path.name}:{line_number}: {finding_id} ambiguous multiple exp: tokens on entry line")
            elif len(parsed_exp_dates) == 1 and comment_directives:
                entry_iso = parsed_exp_dates[0].isoformat()
                conflicting: list[str] = []
                for match in comment_directives:
                    raw_comment_token = _normalize_expiry_token(match.group(1))
                    parsed_comment = _parse_trivy_expiry(raw_comment_token)
                    if parsed_comment is None or parsed_comment.isoformat() != entry_iso:
                        conflicting.append(raw_comment_token)
                if conflicting:
                    errors.append(
                        f"{path.name}:{line_number}: {finding_id} comment expiry directive(s) conflict with "
                        f"entry-line exp:{entry_iso}: {', '.join(conflicting)}"
                    )

        # Rationale must come from comment metadata, never from the CVE/entry line itself.
        rationale_text = EXPIRY_DIRECTIVE.sub("", comment_metadata)
        rationale_text = EXPIRY_LABEL_WORD.sub("", rationale_text)
        rationale_text = re.sub(r"[\s:;,()\-]+", " ", rationale_text).strip()

        if not rationale_text:
            errors.append(f"{path.name}:{line_number}: {finding_id} missing rationale comment")
        pending_comments.clear()

    return errors


def _parse_zap_rules(path: Path) -> dict[str, tuple[str, str]]:
    """Parse ``.zap/rules.tsv`` into ``{rule_id: (action, rationale)}``."""
    rules: dict[str, tuple[str, str]] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = raw_line.split("\t", 2)
        assert len(parts) == 3, f"Expected 3 tab-separated columns in {path}: {raw_line!r}"
        rule_id, action, rationale = (part.strip() for part in parts)
        rules[rule_id] = (action, rationale)
    return rules


def test_security_workflow_triggers_have_no_paths_ignore() -> None:
    """``security.yml`` must scan every push to ``main`` and every PR without ``paths-ignore``."""
    workflow = _load_yaml_base(WORKFLOWS_DIR / "security.yml")
    events = dict(workflow["on"])

    assert "push" in events
    assert "pull_request" in events
    assert "paths-ignore" not in dict(events["push"])
    assert "paths-ignore" not in dict(events["pull_request"] or {})
    assert dict(events["push"])["branches"] == ["main"]
    assert events["schedule"] == [{"cron": "0 4 * * 1"}]


def test_security_workflow_trivy_job_is_hardened_and_sha_pinned() -> None:
    """The Trivy job must enforce least privilege, bounded runtime, strict severity, and SHA pins."""
    workflow = _load_yaml_base(WORKFLOWS_DIR / "security.yml")
    trivy = dict(workflow["jobs"]["trivy"])

    assert trivy["name"] == "Trivy vulnerability scanner"
    assert dict(trivy["permissions"]) == {"contents": "read"}
    timeout = int(trivy["timeout-minutes"])
    assert 1 <= timeout <= 30

    steps = [dict(step) for step in trivy["steps"]]
    uses_refs = [str(step["uses"]) for step in steps if "uses" in step]
    assert len(uses_refs) == 2
    assert any(ref.startswith("actions/checkout@") for ref in uses_refs)
    assert any(ref.startswith("aquasecurity/trivy-action@") for ref in uses_refs)
    for ref in uses_refs:
        match = PINNED_ACTION.fullmatch(ref)
        assert match and FULL_LOWERCASE_SHA.fullmatch(match.group(1)), f"Action not SHA-pinned: {ref!r}"

    trivy_step = next(step for step in steps if str(step.get("uses", "")).startswith("aquasecurity/trivy-action@"))
    inputs = dict(trivy_step["with"])
    assert inputs["severity"] == "CRITICAL,HIGH"
    assert inputs["exit-code"] == "1"
    assert inputs["ignore-unfixed"] == "true"


def test_security_workflow_preserves_concurrency_contract() -> None:
    """``security.yml`` must keep the standard workflow/event/PR-or-ref concurrency group."""
    workflow = _load_yaml_base(WORKFLOWS_DIR / "security.yml")
    concurrency = dict(workflow["concurrency"])

    assert concurrency["group"] == CONCURRENCY_GROUP
    assert concurrency["cancel-in-progress"] == "true"


@pytest.mark.parametrize("rel_path", CRITICAL_SECURITY_AND_RELEASE_PATHS)
def test_ci_change_scope_never_skips_security_or_release_paths(tmp_path: Path, rel_path: str) -> None:
    """Critical security and release files must force full CI (``docs_only=false``)."""
    repo = tmp_path / rel_path.replace("/", "_").replace(".", "_")
    base_sha = _init_baseline_repo(repo)
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("changed\n", encoding="utf-8")
    _git(repo, "add", rel_path)
    _git(repo, "commit", "-qm", f"change {rel_path}")
    head_sha = _git(repo, "rev-parse", "HEAD")

    assert _run_change_scope(repo, base_sha, head_sha) == "docs_only=false"


def test_ci_change_scope_treats_isolated_security_docs_as_docs_only_and_mixed_as_full(tmp_path: Path) -> None:
    """Isolated security docs stay ``docs_only=true``; mixing with a workflow forces ``docs_only=false``."""
    for doc_path in ("SECURITY.md", "docs/release-security.md"):
        repo = tmp_path / doc_path.replace("/", "_").replace(".", "_")
        base_sha = _init_baseline_repo(repo)
        target = repo / doc_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Doc\n", encoding="utf-8")
        _git(repo, "add", doc_path)
        _git(repo, "commit", "-qm", f"add {doc_path}")
        head_sha = _git(repo, "rev-parse", "HEAD")
        assert _run_change_scope(repo, base_sha, head_sha) == "docs_only=true"

    mixed_repo = tmp_path / "mixed"
    base_sha = _init_baseline_repo(mixed_repo)
    (mixed_repo / "SECURITY.md").write_text("# Security\n", encoding="utf-8")
    workflow_file = mixed_repo / ".github" / "workflows" / "security.yml"
    workflow_file.parent.mkdir(parents=True, exist_ok=True)
    workflow_file.write_text("name: Security Scan\n", encoding="utf-8")
    _git(mixed_repo, "add", "SECURITY.md", ".github/workflows/security.yml")
    _git(mixed_repo, "commit", "-qm", "mixed security change")
    head_sha = _git(mixed_repo, "rev-parse", "HEAD")
    assert _run_change_scope(mixed_repo, base_sha, head_sha) == "docs_only=false"


def test_changelog_check_workflow_contract() -> None:
    """``changelog-check.yml`` must run read-only on PRs and enforce ``^src/`` -> ``^changelog/``."""
    workflow = _load_yaml_base(WORKFLOWS_DIR / "changelog-check.yml")
    events = dict(workflow["on"])

    assert dict(workflow["permissions"]) == {"contents": "read"}
    assert "pull_request" in events
    steps = [dict(step) for step in workflow["jobs"]["check-changelog"]["steps"]]
    verify_script = "\n".join(str(step.get("run", "")) for step in steps)
    assert "^src/" in verify_script
    assert "^changelog/" in verify_script


def test_pr_title_workflow_uses_pull_request_without_checkout_or_run() -> None:
    """``pr-title.yml`` must use ``pull_request`` (not ``pull_request_target``) with minimal scope."""
    workflow = _load_yaml_base(WORKFLOWS_DIR / "pr-title.yml")
    events = dict(workflow["on"])

    assert "pull_request" in events
    assert "pull_request_target" not in events
    assert dict(workflow["permissions"]) == {"pull-requests": "read"}
    steps = [dict(step) for step in workflow["jobs"]["main"]["steps"]]
    assert steps
    for step in steps:
        assert "run" not in step
        assert "checkout" not in str(step.get("uses", ""))


def test_workflows_readme_matches_actual_security_dast_and_pr_title_contracts() -> None:
    """``.github/workflows/README.md`` must accurately describe ``pr-title``, ``dast``, and ``security``."""
    readme = (WORKFLOWS_DIR / "README.md").read_text(encoding="utf-8")

    pr_title_bullet = _workflow_bullet(readme, "pr-title.yml")
    assert "pull_request" in pr_title_bullet
    assert "nicht `pull_request_target`" in pr_title_bullet or "not `pull_request_target`" in pr_title_bullet

    dast_bullet = _workflow_bullet(readme, "dast.yml")
    assert "allow_issue_writing: false" in dast_bullet
    assert "nur letzterer darf Issues schreiben" not in dast_bullet

    security_bullet = _workflow_bullet(readme, "security.yml")
    assert "paths-ignore" in security_bullet
    assert "docs/release-security.md" in security_bullet


def test_pre_commit_config_and_githook_guardrails() -> None:
    """Local pre-commit config must include gitleaks/ruff/syntax hooks and hook script must run tests."""
    config = _load_yaml_base(REPO_ROOT / ".pre-commit-config.yaml")
    hook_ids = {
        str(hook["id"]) for repo in config["repos"] for hook in repo["hooks"] if isinstance(hook, dict) and "id" in hook
    }
    expected_hooks = {"gitleaks", "ruff", "ruff-format", "check-yaml", "check-json", "check-toml", "check-ast"}
    assert expected_hooks <= hook_ids

    hook_script = REPO_ROOT / ".githooks" / "pre-commit"
    syntax_check = subprocess.run(["sh", "-n", str(hook_script)], check=False, capture_output=True, text=True)
    assert syntax_check.returncode == 0, syntax_check.stderr
    hook_text = hook_script.read_text(encoding="utf-8")
    assert "pre-commit" in hook_text and "run --all-files" in hook_text
    assert "pytest" in hook_text


def test_playwright_image_guard_matches_repo_ci_and_lockfile() -> None:
    """``scripts/check_playwright_image.py`` must pass against the real ``ci.yml`` and ``package-lock.json``."""
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_playwright_image.py")],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_postgres_restore_script_rejects_unsafe_invocations(tmp_path: Path) -> None:
    """``scripts/postgres-restore.sh`` must pass syntax checks and reject unsafe/unconfirmed runs."""
    script = REPO_ROOT / "scripts" / "postgres-restore.sh"
    syntax = subprocess.run(["bash", "-n", str(script)], check=False, capture_output=True, text=True)
    assert syntax.returncode == 0, syntax.stderr

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    real_backup = backup_dir / "valid.sql.gz"
    with gzip.open(real_backup, "wb") as handle:
        handle.write(b"SELECT 1;\n")

    base_env = {**os.environ, "BACKUP_DIR": str(backup_dir)}
    base_env.pop("RESTORE_CONFIRM", None)

    missing_arg = subprocess.run(["bash", str(script)], env=base_env, check=False, capture_output=True, text=True)
    assert missing_arg.returncode == 2

    traversal = subprocess.run(
        ["bash", str(script), "../escape.sql.gz"],
        env={**base_env, "RESTORE_CONFIRM": "YES"},
        check=False,
        capture_output=True,
        text=True,
    )
    assert traversal.returncode == 2

    missing_file = subprocess.run(
        ["bash", str(script), "does-not-exist.sql.gz"],
        env={**base_env, "RESTORE_CONFIRM": "YES"},
        check=False,
        capture_output=True,
        text=True,
    )
    assert missing_file.returncode == 2

    unconfirmed = subprocess.run(
        ["bash", str(script), "valid.sql.gz"],
        env=base_env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert unconfirmed.returncode == 2


def test_postgres_restore_script_pipes_sql_into_psql_with_on_error_stop(tmp_path: Path) -> None:
    """With ``RESTORE_CONFIRM=YES`` the restore script must pipe decompressed SQL to ``docker compose exec``."""
    script = REPO_ROOT / "scripts" / "postgres-restore.sh"
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    backup_file = backup_dir / "dump.sql.gz"
    expected_sql = "SELECT 'rollback-ok';\n"
    with gzip.open(backup_file, "wb") as handle:
        handle.write(expected_sql.encode("utf-8"))

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    args_log = tmp_path / "docker-args.txt"
    stdin_log = tmp_path / "docker-stdin.sql"
    docker_shim = bin_dir / "docker"
    docker_shim.write_text(
        f'#!/usr/bin/env bash\nset -euo pipefail\nprintf "%s\\n" "$*" > "{args_log}"\ncat > "{stdin_log}"\n',
        encoding="utf-8",
    )
    docker_shim.chmod(docker_shim.stat().st_mode | stat.S_IXUSR)

    env = {
        **os.environ,
        "BACKUP_DIR": str(backup_dir),
        "RESTORE_CONFIRM": "YES",
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
    }
    result = subprocess.run(["bash", str(script), "dump.sql.gz"], env=env, check=False, capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "Restore completed from:" in result.stdout
    logged_args = args_log.read_text(encoding="utf-8")
    assert "compose exec -T db" in logged_args
    assert "psql -v ON_ERROR_STOP=1" in logged_args
    assert stdin_log.read_text(encoding="utf-8") == expected_sql


def test_trivyignore_validator_enforces_rationale_and_expiry(tmp_path: Path) -> None:
    """Plain ``.trivyignore`` requires entry-line ``exp:YYYY-MM-DD`` before ``#``; YAML allows RFC3339."""
    comment_only_prev_line = tmp_path / "comment_only_prev.trivyignore"
    comment_only_prev_line.write_text("# Temporary exception exp:2027-06-30\nCVE-2026-0001\n", encoding="utf-8")
    prev_errors = validate_trivyignore_file(comment_only_prev_line)
    assert any("Trivy ignores comment-only expiry" in err for err in prev_errors)

    comment_only_inline = tmp_path / "comment_only_inline.trivyignore"
    comment_only_inline.write_text("CVE-2026-0001 # Temporary exception exp:2027-06-30\n", encoding="utf-8")
    inline_errors = validate_trivyignore_file(comment_only_inline)
    assert any("Trivy ignores comment-only expiry" in err for err in inline_errors)

    missing_rationale_comment_exp = tmp_path / ".trivyignore"
    missing_rationale_comment_exp.write_text("CVE-2026-0001 # exp:2027-01-31\n", encoding="utf-8")
    rationale_errors = validate_trivyignore_file(missing_rationale_comment_exp)
    assert any("Trivy ignores comment-only expiry" in err for err in rationale_errors)
    assert any("missing rationale comment" in err for err in rationale_errors)

    unsupported_keyword = tmp_path / "expires_keyword.trivyignore"
    unsupported_keyword.write_text("CVE-2026-0001 expires:2027-06-30 # Rationale\n", encoding="utf-8")
    assert any("unsupported expiry token" in err for err in validate_trivyignore_file(unsupported_keyword))

    unsupported_equals = tmp_path / "exp_equals.trivyignore"
    unsupported_equals.write_text("CVE-2026-0001 exp=2027-06-30 # Rationale\n", encoding="utf-8")
    assert any("unsupported expiry token" in err for err in validate_trivyignore_file(unsupported_equals))

    unsupported_uppercase = tmp_path / "exp_upper.trivyignore"
    unsupported_uppercase.write_text("CVE-2026-0001 EXP:2027-06-30 # Rationale\n", encoding="utf-8")
    assert any("unsupported expiry token" in err for err in validate_trivyignore_file(unsupported_uppercase))

    rfc3339_plain = tmp_path / "rfc3339.trivyignore"
    rfc3339_plain.write_text("CVE-2026-0001 exp:2027-06-30T23:59:59Z # Rationale\n", encoding="utf-8")
    assert any("invalid exp:YYYY-MM-DD" in err for err in validate_trivyignore_file(rfc3339_plain))

    invalid_calendar = tmp_path / "invalid_calendar.trivyignore"
    invalid_calendar.write_text("CVE-2026-0001 exp:2027-02-30 # Rationale\n", encoding="utf-8")
    assert any("invalid exp:YYYY-MM-DD" in err for err in validate_trivyignore_file(invalid_calendar))

    multiple_exp = tmp_path / "multiple_exp.trivyignore"
    multiple_exp.write_text("CVE-2026-0001 exp:2027-06-30 exp:2027-07-01 # Rationale\n", encoding="utf-8")
    assert any("ambiguous multiple exp: tokens" in err for err in validate_trivyignore_file(multiple_exp))

    bare_expires_comment = tmp_path / "bare_expires.trivyignore"
    bare_expires_comment.write_text("CVE-2026-0001 exp:2027-06-30 # expires\n", encoding="utf-8")
    assert any("missing rationale comment" in err for err in validate_trivyignore_file(bare_expires_comment))

    prose_date_only = tmp_path / "prose_date_only.trivyignore"
    prose_date_only.write_text("# Checked 2026-12-22\nCVE-2026-0001\n", encoding="utf-8")
    assert any("missing explicit expiry directive" in err for err in validate_trivyignore_file(prose_date_only))

    conflicting_comment = tmp_path / "conflicting_comment.trivyignore"
    conflicting_comment.write_text("# exp:2027-07-01 awaiting patch\nCVE-2026-0001 exp:2027-06-30\n", encoding="utf-8")
    assert any(
        "conflict with entry-line exp:2027-06-30" in err for err in validate_trivyignore_file(conflicting_comment)
    )

    valid_inline_trivy = tmp_path / "inline.trivyignore"
    valid_inline_trivy.write_text("CVE-2026-0001 exp:2027-06-30 # False positive on fixture\n", encoding="utf-8")
    assert validate_trivyignore_file(valid_inline_trivy) == []

    valid_prose_and_directive = tmp_path / "prose_plus_exp.trivyignore"
    valid_prose_and_directive.write_text(
        "# Audit 2026-02-30 note, reported 2026-12-22\nCVE-2026-0002 exp:2027-06-30\n",
        encoding="utf-8",
    )
    assert validate_trivyignore_file(valid_prose_and_directive) == []

    invalid_yaml = tmp_path / "invalid.trivyignore.yaml"
    invalid_yaml.write_text("vulnerabilities:\n  - id: CVE-2026-0011\n", encoding="utf-8")
    assert len(validate_trivyignore_file(invalid_yaml)) == 2

    invalid_yaml_dates = tmp_path / "invalid_dates.trivyignore.yaml"
    invalid_yaml_dates.write_text(
        "vulnerabilities:\n"
        "  - id: CVE-2026-0012\n"
        "    statement: Naive timestamp\n"
        "    expired_at: 2027-06-30T12:00:00\n"
        "  - id: CVE-2026-0013\n"
        "    statement: Impossible calendar date\n"
        "    expired_at: 2027-02-30\n",
        encoding="utf-8",
    )
    assert len(validate_trivyignore_file(invalid_yaml_dates)) == 2

    valid_yaml = tmp_path / "valid.trivyignore.yaml"
    valid_yaml.write_text(
        "vulnerabilities:\n"
        "  - id: CVE-2026-0014\n"
        "    statement: Awaiting upstream minor release\n"
        "    expired_at: 2027-06-30\n"
        "  - id: CVE-2026-0015\n"
        "    statement: RFC3339 UTC timestamp\n"
        "    expired_at: 2027-06-30T23:59:59Z\n"
        "  - id: CVE-2026-0016\n"
        "    statement: RFC3339 offset timestamp\n"
        "    expired_at: 2027-06-30T12:00:00+02:00\n",
        encoding="utf-8",
    )
    assert validate_trivyignore_file(valid_yaml) == []

    for candidate in (REPO_ROOT / ".trivyignore", REPO_ROOT / ".trivyignore.yaml"):
        if candidate.exists():
            assert validate_trivyignore_file(candidate) == []


def test_zap_rules_have_rationales_and_are_documented() -> None:
    """Every ignored ZAP rule in ``.zap/rules.tsv`` must carry a rationale and appear in release-security docs."""
    rules = _parse_zap_rules(REPO_ROOT / ".zap" / "rules.tsv")
    ignored = {rule_id: rationale for rule_id, (action, rationale) in rules.items() if action == "IGNORE"}

    assert set(EXPECTED_ZAP_IGNORED_RULE_IDS) <= set(ignored)
    for rule_id, rationale in ignored.items():
        assert rationale, f"ZAP rule {rule_id} missing rationale"

    doc_path = REPO_ROOT / "docs" / "release-security.md"
    assert doc_path.is_file(), "docs/release-security.md must exist"
    doc_text = doc_path.read_text(encoding="utf-8")
    for rule_id in ignored:
        assert rule_id in doc_text, f"ZAP rule {rule_id} not documented in docs/release-security.md"


def test_security_md_disclosure_contract() -> None:
    """``SECURITY.md`` must identify the active private channel and avoid invented contacts or internal IDs."""
    security_md = REPO_ROOT / "SECURITY.md"
    assert security_md.is_file(), "SECURITY.md must exist"
    text = security_md.read_text(encoding="utf-8")

    assert "https://github.com/Camptower/camptower/security/advisories/new" in text
    assert "einziger derzeit aktiver privater Meldekanal" in text
    assert "derzeit nicht aktiv" in text
    assert "docs/release-security.md" in text
    assert "#695" in text
    assert "keine allgemeine Sicherheitsgarantie" in text
    assert "@camptower." not in text.lower()
    for forbidden in FORBIDDEN_PUBLIC_DOC_PATTERNS:
        assert forbidden not in text, f"Forbidden internal/sensitive detail {forbidden!r} found in SECURITY.md"
    for pattern in FORBIDDEN_PUBLIC_DOC_REGEXES:
        assert not pattern.search(text), f"Forbidden internal/personal ID pattern {pattern.pattern!r} in SECURITY.md"


def test_release_security_doc_contract() -> None:
    """``docs/release-security.md`` must cover references, split OCI labels, SBOM naming, and stay sanitized."""
    doc_path = REPO_ROOT / "docs" / "release-security.md"
    assert doc_path.is_file(), "docs/release-security.md must exist"
    text = doc_path.read_text(encoding="utf-8")

    for required in (
        "docs/sbom.md",
        "deploy/README.md",
        "#695",
        "#722",
        "SECURITY.md",
        "keine allgemeine Sicherheitsgarantie",
        "3.13",
        "Django",
        "PostgreSQL",
        "SQLite",
        "Chromium",
        "Firefox",
        "WebKit",
        "linux/amd64",
        "linux/arm64",
        "Repository-Rulesets",
        "CI gate",
        "ignore-unfixed",
        "Dockerfile",
        "Dockerfile.updater",
        "org.opencontainers.image.revision",
        "org.opencontainers.image.version",
        "org.opencontainers.image.created",
        "production-sboms-<sha>",
        "production-sboms-${{ github.sha }}",
    ):
        assert required in text, f"Missing {required!r} in docs/release-security.md"

    assert re.search(
        r"Dockerfile\.updater.*kein.*org\.opencontainers\.image\.version",
        text,
        flags=re.DOTALL,
    ), "docs/release-security.md must state that Dockerfile.updater omits org.opencontainers.image.version"

    for forbidden in FORBIDDEN_PUBLIC_DOC_PATTERNS:
        assert forbidden not in text, (
            f"Forbidden internal/sensitive detail {forbidden!r} found in docs/release-security.md"
        )
    for pattern in FORBIDDEN_PUBLIC_DOC_REGEXES:
        assert not pattern.search(text), (
            f"Forbidden internal/personal ID pattern {pattern.pattern!r} in docs/release-security.md"
        )


def _extract_markdown_section(text: str, heading: str, next_heading: str) -> str:
    """Return the markdown text starting at ``heading`` up to ``next_heading``."""
    start = text.index(heading)
    end = text.index(next_heading, start + len(heading))
    return text[start:end]


def _extract_bash_blocks(markdown_section: str) -> list[str]:
    """Return all fenced ``bash`` code blocks inside ``markdown_section``."""
    return re.findall(r"```bash\n(.*?)```", markdown_section, flags=re.DOTALL)


def _non_comment_shell_lines(bash_block: str) -> list[str]:
    """Return non-empty, non-comment command lines from a fenced bash block."""
    joined: list[str] = []
    buffer = ""
    for raw_line in bash_block.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            if buffer:
                joined.append(buffer.strip())
                buffer = ""
            continue
        if stripped.endswith("\\"):
            buffer += stripped[:-1].rstrip() + " "
        else:
            buffer += stripped
            joined.append(buffer.strip())
            buffer = ""
    if buffer:
        joined.append(buffer.strip())
    return joined


def _app_image_worker_services(compose_path: Path) -> list[str]:
    """Return all long-running ``APP_IMAGE``-based worker services declared in ``compose_path``."""
    compose = _load_yaml_base(compose_path)
    services = compose["services"]
    assert isinstance(services, dict), f"Expected services mapping in {compose_path}"
    workers: list[str] = []
    for name, config in services.items():
        if name in {"app", "storage-migrate"}:
            continue
        if isinstance(config, dict) and "${APP_IMAGE" in str(config.get("image", "")):
            workers.append(str(name))
    return workers


def _shell_statements(bash_block: str) -> list[str]:
    """Parse a fenced bash block into logical non-comment statements.

    Preserves embedded newlines and ``#`` characters inside single-quoted
    strings (such as inline ``python3 -c '...'`` snippets), strips bash
    comments outside quotes, and keeps multi-line backslash continuations and
    ``$(...)`` command substitutions grouped as a single statement.
    """
    statements: list[str] = []
    buffer_lines: list[str] = []
    in_single = False
    in_double = False
    subst_depth = 0
    continued_backslash = False

    def flush() -> None:
        nonlocal buffer_lines
        joined = "\n".join(buffer_lines).strip()
        if joined:
            statements.append(joined)
        buffer_lines = []

    for raw_line in bash_block.splitlines():
        if not in_single:
            stripped = raw_line.strip()
            if not stripped or (stripped.startswith("#") and not in_double and subst_depth == 0):
                if buffer_lines and not continued_backslash and not in_double and subst_depth == 0:
                    flush()
                continue
            source_line = stripped
        else:
            source_line = raw_line

        kept_chars: list[str] = []
        j = 0
        line_escaped = False
        while j < len(source_line):
            ch = source_line[j]
            if in_single:
                kept_chars.append(ch)
                if ch == "'":
                    in_single = False
                j += 1
                continue
            if line_escaped:
                line_escaped = False
                kept_chars.append(ch)
            elif ch == "\\":
                line_escaped = True
                kept_chars.append(ch)
            elif ch == "'" and not in_double:
                in_single = True
                kept_chars.append(ch)
            elif ch == '"':
                in_double = not in_double
                kept_chars.append(ch)
            elif ch == "$" and j + 1 < len(source_line) and source_line[j + 1] == "(":
                subst_depth += 1
                kept_chars.append("$(")
                j += 1
            elif ch == ")" and subst_depth > 0:
                subst_depth -= 1
                kept_chars.append(ch)
            elif ch == "#" and not in_double and (j == 0 or source_line[j - 1].isspace()):
                break
            else:
                kept_chars.append(ch)
            j += 1

        line_text = "".join(kept_chars) if in_single else "".join(kept_chars).rstrip()
        if not line_text and not in_single:
            continue
        if not in_single and line_escaped and line_text.endswith("\\"):
            line_text = line_text[:-1].rstrip()
            continued_backslash = True
        else:
            continued_backslash = False

        buffer_lines.append(line_text)
        if not in_single and not in_double and subst_depth == 0 and not continued_backslash:
            flush()

    if buffer_lines:
        flush()
    return statements


FORBIDDEN_COMPOSE_START = re.compile(r"\bdocker[- ]compose\b.*\bstart\b")
FORBIDDEN_ENV_SOURCE = re.compile(r"(?:^|[;&|]\s*)(?:source|\.)\s+\S*\.env\b|\bexport\s+\$\(")
FORBIDDEN_CHMOD = re.compile(r"\bchmod\b")


def _extract_fall_b_block() -> tuple[str, str]:
    """Return ``(fall_b_markdown, fall_b_bash_block)`` from ``docs/release-security.md`` section 3.2."""
    doc_text = (REPO_ROOT / "docs" / "release-security.md").read_text(encoding="utf-8")
    section = _extract_markdown_section(
        doc_text,
        "### 3.2 Minimaler sicherer Rollback-Pfad",
        "### 3.3",
    )
    fall_b_marker = "- **Fall B"
    assert fall_b_marker in section, "Missing Fall B in section 3.2"
    _fall_a, fall_b = section.split(fall_b_marker, 1)
    blocks = _extract_bash_blocks(fall_b)
    assert len(blocks) == 1, f"Expected exactly 1 fenced bash block in Fall B, found {len(blocks)}"
    return fall_b, blocks[0]


def _assert_fall_b_safe_statements(fall_b_block: str, fall_b_lines: list[str]) -> dict[str, int]:
    """Validate Fall B subshell guard, forbidden constructs, and exact executable ordering."""
    syntax = subprocess.run(["bash", "-n"], input=fall_b_block, check=False, capture_output=True, text=True)
    assert syntax.returncode == 0, f"Fall B bash block failed syntax check: {syntax.stderr}"

    assert fall_b_lines[0] == "(", f"Fall B must open with a subshell '(': {fall_b_lines[:3]!r}"
    assert fall_b_lines[-1] == ")", f"Fall B must close with a subshell ')': {fall_b_lines[-3:]!r}"
    assert fall_b_lines[1] == "set -euo pipefail", (
        f"Fall B subshell must start with 'set -euo pipefail': {fall_b_lines[:3]!r}"
    )

    for line in fall_b_lines:
        assert not FORBIDDEN_COMPOSE_START.search(line), f"Fall B must never use docker compose start: {line!r}"
        assert not FORBIDDEN_ENV_SOURCE.search(line), f"Fall B must never source .env or export $(...): {line!r}"
        assert "PERSISTENCE_DIR" not in line, (
            f"Fall B must derive BACKUP_HOST_DIR from compose config, not PERSISTENCE_DIR: {line!r}"
        )
        assert "restore-tmp.sql.gz" not in line, f"Fall B must not use a fixed restore-tmp.sql.gz path: {line!r}"
        assert not re.search(r"\brm\s+-f\b", line), f"Fall B must not run rm -f on a fixed filename: {line!r}"
        is_mkdtemp_snippet = (
            "docker compose run --rm --no-deps updater python -c" in line and "tempfile.mkdtemp" in line
        )
        chmod_check_line = re.sub(r"\bos\.chmod\(path,\s*0o700\)", "", line) if is_mkdtemp_snippet else line
        assert not FORBIDDEN_CHMOD.search(chmod_check_line), (
            f"Fall B must never weaken permissions with chmod: {line!r}"
        )
        if "docker compose config" in line:
            assert "python3" in line, (
                f"Fall B must pipe docker compose config through python3 and never dump full config: {line!r}"
            )

    idx_compose_config = _find_line_index(
        fall_b_lines,
        "Fall B compose config JSON",
        "docker compose config --format json",
    )
    config_stmt = fall_b_lines[idx_compose_config]
    for token in ("python3", "services", "updater", "volumes", '"bind"', '"/backups"', "len(mounts) != 1"):
        assert token in config_stmt, f"Fall B compose config derivation missing {token!r}: {config_stmt!r}"

    expected_digest_check = '[[ "${ROLLBACK_APP_IMAGE}" =~ ^[^[:space:]]+@sha256:[0-9a-f]{64}$ ]]'
    idx_rollback_digest_check = _find_line_index(
        fall_b_lines,
        "Fall B preflight ROLLBACK_APP_IMAGE digest check",
        expected_digest_check,
        idx_compose_config + 1,
    )
    assert fall_b_lines[idx_rollback_digest_check] == expected_digest_check, (
        f"Fall B ROLLBACK_APP_IMAGE digest check must be a standalone statement: "
        f"{fall_b_lines[idx_rollback_digest_check]!r}"
    )

    preflight_tests = (
        ("preflight_dir", 'test -d "${BACKUP_HOST_DIR}"'),
        ("preflight_dir_r", 'test -r "${BACKUP_HOST_DIR}"'),
        ("preflight_dir_w", 'test -w "${BACKUP_HOST_DIR}"'),
        ("preflight_file", 'test -f "${BACKUP_HOST_DIR}/${BACKUP_FILE}"'),
        ("preflight_file_r", 'test -r "${BACKUP_HOST_DIR}/${BACKUP_FILE}"'),
        ("preflight_file_s", 'test -s "${BACKUP_HOST_DIR}/${BACKUP_FILE}"'),
    )
    preflight_indices: dict[str, int] = {}
    search_start = idx_rollback_digest_check + 1
    for key, expected_stmt in preflight_tests:
        found_idx = _find_line_index(fall_b_lines, f"Fall B {key}", expected_stmt, search_start)
        assert fall_b_lines[found_idx] == expected_stmt, (
            f"Fall B preflight check {key!r} must be a standalone statement without '&&': {fall_b_lines[found_idx]!r}"
        )
        assert "&&" not in fall_b_lines[found_idx]
        preflight_indices[key] = found_idx
        search_start = found_idx + 1

    idx_preflight_dir = preflight_indices["preflight_dir"]
    idx_preflight_file = preflight_indices["preflight_file"]
    idx_stop = _find_line_index(
        fall_b_lines,
        "Fall B stop",
        "docker compose --profile consent-notices stop",
        search_start,
    )
    idx_mkdtemp = _find_line_index(
        fall_b_lines,
        "Fall B isolated temp dir creation",
        "docker compose run --rm --no-deps updater python -c",
        idx_stop + 1,
    )
    mkdtemp_stmt = fall_b_lines[idx_mkdtemp]
    for token in (
        "RESTORE_TMP_SUBDIR=",
        "tempfile.mkdtemp",
        'prefix=".restore-tmp-"',
        'dir="/backups"',
        "os.chmod(path, 0o700)",
        "os.path.basename(path)",
    ):
        assert token in mkdtemp_stmt, f"Fall B mkdtemp command missing {token!r}: {mkdtemp_stmt!r}"

    idx_subdir_prefix_guard = _find_line_index(
        fall_b_lines,
        "Fall B RESTORE_TMP_SUBDIR prefix guard",
        ".restore-tmp-*)",
        idx_mkdtemp + 1,
    )
    idx_subdir_traversal_guard = _find_line_index(
        fall_b_lines,
        "Fall B RESTORE_TMP_SUBDIR traversal guard",
        '*/*|"."|"..")',
        idx_subdir_prefix_guard + 1,
    )
    idx_tmp_dir_assign = _find_line_index(
        fall_b_lines,
        "Fall B RESTORE_TMP_DIR assignment",
        'RESTORE_TMP_DIR="${BACKUP_HOST_DIR}/${RESTORE_TMP_SUBDIR}"',
        idx_subdir_traversal_guard + 1,
    )
    idx_tmp_dir_exists = _find_line_index(
        fall_b_lines,
        "Fall B RESTORE_TMP_DIR exists check",
        'test -d "${RESTORE_TMP_DIR}"',
        idx_tmp_dir_assign + 1,
    )
    assert fall_b_lines[idx_tmp_dir_exists] == 'test -d "${RESTORE_TMP_DIR}"'
    idx_tmp_dir_not_symlink = _find_line_index(
        fall_b_lines,
        "Fall B RESTORE_TMP_DIR non-symlink check",
        'test ! -L "${RESTORE_TMP_DIR}"',
        idx_tmp_dir_exists + 1,
    )
    assert fall_b_lines[idx_tmp_dir_not_symlink] == 'test ! -L "${RESTORE_TMP_DIR}"'
    idx_trap = _find_line_index(
        fall_b_lines,
        "Fall B cleanup trap before decrypt",
        "trap 'rm -rf -- \"${RESTORE_TMP_DIR}\"' EXIT",
        idx_tmp_dir_not_symlink + 1,
    )
    assert fall_b_lines[idx_trap] == "trap 'rm -rf -- \"${RESTORE_TMP_DIR}\"' EXIT"
    idx_decrypt = _find_line_index(
        fall_b_lines,
        "Fall B decrypt-backup",
        "docker compose run --rm --no-deps updater python /opt/updater/deployment_agent.py decrypt-backup",
        idx_trap + 1,
    )
    decrypt_stmt = fall_b_lines[idx_decrypt]
    assert '--output "/backups/${RESTORE_TMP_SUBDIR}/restore.sql.gz"' in decrypt_stmt, (
        f"Fall B decrypt-backup must write to isolated temp subdir: {decrypt_stmt!r}"
    )
    idx_restore = _find_line_index(
        fall_b_lines,
        "Fall B DB restore",
        'BACKUP_DIR="${RESTORE_TMP_DIR}" RESTORE_CONFIRM=YES ./scripts/postgres-restore.sh restore.sql.gz',
        idx_decrypt + 1,
    )
    idx_cleanup = _find_line_index(
        fall_b_lines,
        "Fall B plaintext cleanup",
        'rm -rf -- "${RESTORE_TMP_DIR}"',
        idx_restore + 1,
    )
    assert fall_b_lines[idx_cleanup] == 'rm -rf -- "${RESTORE_TMP_DIR}"'
    idx_untrap = _find_line_index(fall_b_lines, "Fall B clear EXIT trap", "trap - EXIT", idx_cleanup + 1)
    idx_export_app = _find_line_index(
        fall_b_lines,
        "Fall B export APP_IMAGE",
        'export APP_IMAGE="${ROLLBACK_APP_IMAGE}"',
        idx_untrap + 1,
    )
    idx_pull_app = _find_line_index(fall_b_lines, "Fall B pull app", "docker compose pull app", idx_export_app + 1)
    idx_recreate_app = _find_line_index(
        fall_b_lines,
        "Fall B force-recreate app",
        "docker compose up -d --force-recreate --no-deps app",
        idx_pull_app + 1,
    )
    idx_healthz = _find_line_index(
        fall_b_lines,
        "Fall B healthz check",
        "curl -fsS http://127.0.0.1:8000/healthz/",
        idx_recreate_app + 1,
    )
    idx_inspect = _find_line_index(fall_b_lines, "Fall B image inspect", "docker image inspect", idx_healthz + 1)
    inspect_stmt = fall_b_lines[idx_inspect]
    for token in ("RepoDigests", "python3 -c", "expected not in digests", '"${ROLLBACK_APP_IMAGE}"'):
        assert token in inspect_stmt, (
            f"Fall B Step 6 must strictly verify RepoDigests against ROLLBACK_APP_IMAGE ({token!r}): {inspect_stmt!r}"
        )
    idx_pull_updater = _find_line_index(
        fall_b_lines,
        "Fall B pull updater",
        "docker compose pull updater",
        idx_inspect + 1,
    )
    idx_recreate_updater = _find_line_index(
        fall_b_lines,
        "Fall B force-recreate updater",
        "docker compose up -d --force-recreate updater",
        idx_pull_updater + 1,
    )

    assert (
        idx_compose_config
        < idx_rollback_digest_check
        < idx_preflight_dir
        < preflight_indices["preflight_dir_r"]
        < preflight_indices["preflight_dir_w"]
        < idx_preflight_file
        < preflight_indices["preflight_file_r"]
        < preflight_indices["preflight_file_s"]
        < idx_stop
        < idx_mkdtemp
        < idx_subdir_prefix_guard
        < idx_subdir_traversal_guard
        < idx_tmp_dir_assign
        < idx_tmp_dir_exists
        < idx_tmp_dir_not_symlink
        < idx_trap
        < idx_decrypt
        < idx_restore
        < idx_cleanup
        < idx_untrap
        < idx_export_app
        < idx_pull_app
        < idx_recreate_app
        < idx_healthz
        < idx_inspect
        < idx_pull_updater
        < idx_recreate_updater
    )

    return {
        "compose_config": idx_compose_config,
        "rollback_digest_check": idx_rollback_digest_check,
        "preflight_dir": idx_preflight_dir,
        "preflight_file": idx_preflight_file,
        "stop": idx_stop,
        "mkdtemp": idx_mkdtemp,
        "tmp_dir_exists": idx_tmp_dir_exists,
        "tmp_dir_not_symlink": idx_tmp_dir_not_symlink,
        "trap": idx_trap,
        "decrypt": idx_decrypt,
        "restore": idx_restore,
        "cleanup": idx_cleanup,
        "untrap": idx_untrap,
        "export_app": idx_export_app,
        "pull_app": idx_pull_app,
        "recreate_app": idx_recreate_app,
        "healthz": idx_healthz,
        "inspect": idx_inspect,
        "pull_updater": idx_pull_updater,
        "recreate_updater": idx_recreate_updater,
    }


def _find_line_index(lines: list[str], description: str, needle: str, start: int = 0) -> int:
    """Return the first index >= ``start`` where ``needle`` appears in ``lines``."""
    for idx in range(start, len(lines)):
        if needle in lines[idx]:
            return idx
    raise AssertionError(f"Expected {description!r} ({needle!r}) after index {start} in bash lines: {lines!r}")


def _assert_no_compose_start(commands: list[list[str]]) -> None:
    """Assert no recorded docker CLI invocation ran ``docker compose start``."""
    for argv in commands:
        if argv[:1] != ["compose"]:
            continue
        args = argv[1:]
        while len(args) >= 2 and args[0] == "--profile":
            args = args[2:]
        assert not (args and args[0] == "start"), f"Unexpected docker compose start command recorded: {argv!r}"


def test_release_security_rollback_paths_recreate_containers_and_never_use_compose_start() -> None:
    """Both rollback paths must pull and force-recreate containers instead of running ``docker compose start``."""
    entrypoint_text = (REPO_ROOT / "docker" / "app-entrypoint.sh").read_text(encoding="utf-8")
    assert "python manage.py migrate --noinput" in entrypoint_text

    expected_workers = {
        "daily-settlement-backup",
        "push-worker",
        "email-worker",
        "account-recovery-worker",
        "consent-publication-notice-worker",
    }
    compose_path = REPO_ROOT / "docker-compose.yml"
    example_compose_path = REPO_ROOT / "deploy" / "docker-compose.example.yml"
    workers = _app_image_worker_services(compose_path)
    example_workers = _app_image_worker_services(example_compose_path)
    assert set(workers) == expected_workers, f"Unexpected APP_IMAGE worker services in docker-compose.yml: {workers!r}"
    assert set(example_workers) == expected_workers, (
        f"Unexpected APP_IMAGE worker services in deploy/docker-compose.example.yml: {example_workers!r}"
    )

    for path in (compose_path, example_compose_path):
        compose_data = _load_yaml_base(path)
        consent_worker = compose_data["services"]["consent-publication-notice-worker"]
        assert "entrypoint" not in consent_worker, (
            f"{path.name}: consent-publication-notice-worker unexpectedly overrides entrypoint"
        )

    doc_text = (REPO_ROOT / "docs" / "release-security.md").read_text(encoding="utf-8")
    section = _extract_markdown_section(
        doc_text,
        "### 3.2 Minimaler sicherer Rollback-Pfad",
        "### 3.3",
    )

    for block in _extract_bash_blocks(section):
        for command_line in _shell_statements(block):
            assert not FORBIDDEN_COMPOSE_START.search(command_line), (
                f"Rollback bash block must never use docker compose start: {command_line!r}"
            )

    fall_b_marker = "- **Fall B"
    assert "- **Fall A" in section, "Missing Fall A in section 3.2"
    assert fall_b_marker in section, "Missing Fall B in section 3.2"
    fall_a, fall_b = section.split(fall_b_marker, 1)

    # Fall A: strict ordering on non-comment executable bash lines + Portainer guidance.
    assert "APP_IMAGE" in fall_a
    assert "UPDATER_IMAGE" in fall_a
    assert "repo@sha256:" in fall_a
    assert "Portainer" in fall_a and "neu bereitstellen" in fall_a

    fall_a_lines = [line for block in _extract_bash_blocks(fall_a) for line in _non_comment_shell_lines(block)]
    a_pull_app = _find_line_index(fall_a_lines, "Fall A pull app", "docker compose pull app")
    a_recreate_app = _find_line_index(
        fall_a_lines,
        "Fall A force-recreate app",
        "docker compose up -d --force-recreate --no-deps app",
        a_pull_app + 1,
    )
    a_healthz = _find_line_index(
        fall_a_lines,
        "Fall A healthz check",
        "curl -fsS http://127.0.0.1:8000/healthz/",
        a_recreate_app + 1,
    )
    a_inspect = _find_line_index(fall_a_lines, "Fall A image inspect", "docker image inspect", a_healthz + 1)
    assert "RepoDigests" in fall_a_lines[a_inspect]
    a_pull_updater = _find_line_index(fall_a_lines, "Fall A pull updater", "docker compose pull updater", a_inspect + 1)
    a_recreate_updater = _find_line_index(
        fall_a_lines,
        "Fall A force-recreate updater",
        "docker compose up -d --force-recreate updater",
        a_pull_updater + 1,
    )
    a_recreate_workers = [
        (idx, line)
        for idx, line in enumerate(fall_a_lines)
        if idx > a_recreate_updater and "docker compose" in line and "up -d --force-recreate" in line
    ]
    a_recreate_tokens = " ".join(line for _, line in a_recreate_workers).split()
    for required_worker in workers:
        assert required_worker in a_recreate_tokens, (
            f"Fall A must recreate worker {required_worker!r}: {a_recreate_workers!r}"
        )
    a_daily_idx = next(idx for idx, line in a_recreate_workers if "daily-settlement-backup" in line.split())
    assert a_recreate_updater < a_daily_idx, (
        "Fall A must recreate updater before daily-settlement-backup (depends_on updater healthy)"
    )
    a_consent_lines = [line for _, line in a_recreate_workers if "consent-publication-notice-worker" in line.split()]
    assert a_consent_lines and all("--profile consent-notices" in line for line in a_consent_lines), (
        f"Fall A recreate line for consent-publication-notice-worker must pass --profile consent-notices: "
        f"{a_consent_lines!r}"
    )

    # Fall B: subshell-guarded safe execution, strict ordering on executable statements, warning & Portainer guidance.
    assert "Portainer" in fall_b and "neu deployen" in fall_b
    fall_b_blocks = _extract_bash_blocks(fall_b)
    assert len(fall_b_blocks) == 1, f"Expected exactly 1 fenced bash block in Fall B, found {len(fall_b_blocks)}"
    fall_b_lines = _shell_statements(fall_b_blocks[0])
    indices = _assert_fall_b_safe_statements(fall_b_blocks[0], fall_b_lines)

    stop_line = fall_b_lines[indices["stop"]]
    assert "docker compose" in stop_line
    assert "--profile consent-notices" in stop_line, (
        f"Fall B stop command must include '--profile consent-notices': {stop_line!r}"
    )
    stop_tokens = stop_line.split()
    for required_service in ("app", "updater", *workers):
        assert required_service in stop_tokens, f"Fall B stop command must stop {required_service!r}: {stop_line!r}"
    assert "db" not in stop_tokens, "Fall B must keep 'db' running for postgres-restore.sh"

    b_recreate_rest = indices["recreate_updater"]
    b_recreate_lines = [
        line
        for idx, line in enumerate(fall_b_lines)
        if idx >= b_recreate_rest and "docker compose" in line and "up -d --force-recreate" in line
    ]
    b_recreate_tokens = " ".join(b_recreate_lines).split()
    for required_service in ("updater", *workers):
        assert required_service in b_recreate_tokens, (
            f"Fall B must recreate {required_service!r} on rollback digest: {b_recreate_lines!r}"
        )
    b_consent_lines = [line for line in b_recreate_lines if "consent-publication-notice-worker" in line.split()]
    assert b_consent_lines and all("--profile consent-notices" in line for line in b_consent_lines), (
        f"Fall B recreate line for consent-publication-notice-worker must pass --profile consent-notices: "
        f"{b_consent_lines!r}"
    )

    assert "APP_IMAGE" in fall_b and "repo@sha256:" in fall_b
    assert "docker compose start app" in fall_b
    assert "migrate --noinput" in fall_b
    assert "docker/app-entrypoint.sh" in fall_b


def _write_fake_docker_shim(
    shim_path: Path,
    state_path: Path,
    failed_app_digest: str,
    failed_updater_digest: str,
    *,
    real_docker: str | None = None,
    crypto_python: str | None = None,
    agent_script: Path | None = None,
) -> None:
    """Write a deterministic fake (or hybrid) ``docker`` CLI shim enforcing profile and pull preconditions."""
    script = textwrap.dedent(
        f"""\
        #!{sys.executable}
        from __future__ import annotations

        import json
        import os
        import stat
        import subprocess
        import sys
        from pathlib import Path

        STATE_PATH = Path({str(state_path)!r})
        FAILED_APP_DIGEST = {failed_app_digest!r}
        FAILED_UPDATER_DIGEST = {failed_updater_digest!r}
        MISMATCHED_APP_DIGEST = "ghcr.io/camptower/camptower@sha256:" + "e" * 64
        REAL_DOCKER = {real_docker!r}
        CRYPTO_PYTHON = {crypto_python!r}
        AGENT_SCRIPT = {str(agent_script) if agent_script is not None else None!r}
        PROFILED_SERVICES = {{"consent-publication-notice-worker": "consent-notices"}}


        def load_state() -> dict:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))


        def save_state(state: dict) -> None:
            STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


        def image_id_for(digest: str) -> str:
            return "img-" + digest.split("sha256:")[-1][:16]


        def target_image(service: str) -> str:
            if service == "updater":
                return os.environ.get("UPDATER_IMAGE", FAILED_UPDATER_DIGEST)
            return os.environ.get("APP_IMAGE", FAILED_APP_DIGEST)


        def check_profiles(services: list[str], profiles: list[str]) -> str | None:
            for svc in services:
                required = PROFILED_SERVICES.get(svc)
                if required and required not in profiles:
                    return f"Service {{svc!r}} requires --profile {{required}}"
            return None


        def read_env_value(key: str) -> str:
            env_files_raw = os.environ.get("COMPOSE_ENV_FILES", ".env")
            env_paths = [Path(part.strip()) for part in env_files_raw.split(",") if part.strip()]
            value = ""
            for env_path in env_paths:
                if not env_path.is_file():
                    continue
                for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    lhs, rhs = line.split("=", 1)
                    if lhs.strip() != key:
                        continue
                    val = rhs.strip()
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                        val = val[1:-1]
                    value = val
            return value


        def resolve_updater_backups_host_dir() -> Path:
            assert REAL_DOCKER is not None
            proc = subprocess.run(
                [REAL_DOCKER, "compose", "config", "--format", "json"],
                check=False,
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr or "docker compose config failed")
            data = json.loads(proc.stdout)
            mounts = [
                v.get("source", "")
                for v in data.get("services", {{}}).get("updater", {{}}).get("volumes", [])
                if v.get("type") == "bind" and v.get("target") == "/backups" and v.get("source")
            ]
            if len(mounts) != 1:
                raise RuntimeError(f"Expected exactly 1 bind mount for updater:/backups, found {{len(mounts)}}")
            return Path(mounts[0])


        def positional_args_skipping_format(args: list[str]) -> list[str]:
            positional: list[str] = []
            idx = 0
            while idx < len(args):
                token = args[idx]
                if token in ("--format", "-f"):
                    idx += 2
                    continue
                if token.startswith("--format="):
                    idx += 1
                    continue
                if token.startswith("-"):
                    idx += 1
                    continue
                positional.append(token)
                idx += 1
            return positional


        def main(argv: list[str]) -> int:
            state = load_state()
            state["commands"].append(argv)
            if not argv:
                save_state(state)
                return 2

            if argv[0] == "compose":
                args = argv[1:]
                profiles: list[str] = []
                while len(args) >= 2 and args[0] == "--profile":
                    profiles.append(args[1])
                    args = args[2:]
                if not args:
                    save_state(state)
                    return 2
                subcmd = args[0]
                rest = args[1:]

                if subcmd == "config" and REAL_DOCKER is not None:
                    save_state(state)
                    os.execv(REAL_DOCKER, [REAL_DOCKER, *argv])

                if subcmd == "run" and REAL_DOCKER is not None:
                    mkdtemp_prefix = ["--rm", "--no-deps", "updater", "python", "-c"]
                    if rest[: len(mkdtemp_prefix)] == mkdtemp_prefix and len(rest) == len(mkdtemp_prefix) + 1:
                        snippet = rest[-1]
                        if (
                            "tempfile.mkdtemp" not in snippet
                            or 'dir="/backups"' not in snippet
                            or "os.chmod(path, 0o700)" not in snippet
                        ):
                            print(f"Unexpected mkdtemp snippet: {{snippet!r}}", file=sys.stderr)
                            save_state(state)
                            return 2
                        host_backups = resolve_updater_backups_host_dir()
                        rewritten = snippet.replace('dir="/backups"', f"dir={{str(host_backups)!r}}", 1)
                        save_state(state)
                        proc = subprocess.run(
                            [sys.executable, "-c", rewritten],
                            check=False,
                            capture_output=True,
                            text=True,
                        )
                        if proc.returncode != 0:
                            sys.stderr.write(proc.stderr)
                            return proc.returncode
                        created_name = proc.stdout.strip()
                        created_path = host_backups / created_name
                        if not created_name or "/" in created_name or not created_path.is_dir():
                            print(f"Invalid created temp dir: {{created_name!r}}", file=sys.stderr)
                            return 2
                        if stat.S_IMODE(created_path.stat().st_mode) != 0o700:
                            print(
                                f"Expected mode 0700 on {{created_path}}, "
                                f"got {{oct(stat.S_IMODE(created_path.stat().st_mode))}}",
                                file=sys.stderr,
                            )
                            return 2
                        sys.stdout.write(proc.stdout)
                        return 0

                    if CRYPTO_PYTHON is not None and AGENT_SCRIPT is not None:
                        expected_prefix = [
                            "--rm",
                            "--no-deps",
                            "updater",
                            "python",
                            "/opt/updater/deployment_agent.py",
                            "decrypt-backup",
                        ]
                        if rest[: len(expected_prefix)] != expected_prefix:
                            print(f"Unexpected docker compose run args: {{rest!r}}", file=sys.stderr)
                            save_state(state)
                            return 2
                        cli_args = rest[len(expected_prefix) :]
                        host_backups = resolve_updater_backups_host_dir()
                        mapped_args: list[str] = []
                        idx = 0
                        while idx < len(cli_args):
                            tok = cli_args[idx]
                            if tok in ("--input", "--output") and idx + 1 < len(cli_args):
                                container_path = cli_args[idx + 1]
                                if not container_path.startswith("/backups/"):
                                    print(f"Unsupported container backup path: {{container_path!r}}", file=sys.stderr)
                                    save_state(state)
                                    return 2
                                rel = container_path[len("/backups/") :]
                                parts = rel.split("/")
                                if not rel or rel.startswith("/") or any(p in ("", ".", "..") for p in parts):
                                    print(f"Invalid container backup path: {{rel!r}}", file=sys.stderr)
                                    save_state(state)
                                    return 2
                                mapped_args.extend([tok, str(host_backups.joinpath(*parts))])
                                idx += 2
                            else:
                                mapped_args.append(tok)
                                idx += 1
                        backup_key = read_env_value("BACKUP_ENCRYPTION_KEY")
                        decrypt_env = {{**os.environ, "BACKUP_ENCRYPTION_KEY": backup_key}}
                        save_state(state)
                        proc = subprocess.run(
                            [CRYPTO_PYTHON, AGENT_SCRIPT, "decrypt-backup", *mapped_args],
                            env=decrypt_env,
                            check=False,
                        )
                        return proc.returncode

                if subcmd == "stop":
                    err = check_profiles(rest, profiles)
                    if err:
                        print(err, file=sys.stderr)
                        save_state(state)
                        return 1
                    for svc in rest:
                        if svc not in state["containers"]:
                            print(f"No such container: {{svc}}", file=sys.stderr)
                            save_state(state)
                            return 1
                        state["containers"][svc]["running"] = False
                    save_state(state)
                    return 0

                if subcmd == "start":
                    err = check_profiles(rest, profiles)
                    if err:
                        print(err, file=sys.stderr)
                        save_state(state)
                        return 1
                    for svc in rest:
                        if svc not in state["containers"]:
                            print(f"No such container: {{svc}}", file=sys.stderr)
                            save_state(state)
                            return 1
                        container = state["containers"][svc]
                        container["running"] = True
                        # Existing container keeps its image digest; failed app entrypoint reapplies migration.
                        if svc == "app" and container["image"] == FAILED_APP_DIGEST:
                            state["db_schema"] = "new-irreversible"
                    save_state(state)
                    return 0

                if subcmd == "pull":
                    err = check_profiles(rest, profiles)
                    if err:
                        print(err, file=sys.stderr)
                        save_state(state)
                        return 1
                    for svc in rest:
                        digest = target_image(svc)
                        if digest not in state["pulled"]:
                            state["pulled"].append(digest)
                    save_state(state)
                    return 0

                if subcmd == "up":
                    services = [arg for arg in rest if not arg.startswith("-")]
                    err = check_profiles(services, profiles)
                    if err:
                        print(err, file=sys.stderr)
                        save_state(state)
                        return 1
                    force = "--force-recreate" in rest
                    for svc in services:
                        digest = target_image(svc)
                        if digest not in state["pulled"]:
                            print(f"Image not pulled for {{svc}}: {{digest}}", file=sys.stderr)
                            save_state(state)
                            return 1
                        container = state["containers"].get(svc)
                        if container is None or force or container["image"] != digest:
                            state["next_seq"] += 1
                            img_id = image_id_for(digest)
                            state["containers"][svc] = {{
                                "id": f"cid-{{svc}}-{{state['next_seq']}}",
                                "image": digest,
                                "running": True,
                                "image_id": img_id,
                            }}
                            state["image_digests"][img_id] = [digest]
                        elif not container["running"]:
                            container["running"] = True
                        if svc == "app" and state["containers"][svc]["image"] == FAILED_APP_DIGEST:
                            state["db_schema"] = "new-irreversible"
                    save_state(state)
                    return 0

                if subcmd == "exec":
                    if "-T" in rest and "db" in rest:
                        if os.environ.get("FAIL_RESTORE") == "1":
                            print("Synthetic restore failure", file=sys.stderr)
                            save_state(state)
                            return 1
                        state["db_schema"] = sys.stdin.read().strip()
                        save_state(state)
                        return 0
                    save_state(state)
                    return 2

                if subcmd == "ps":
                    if "-q" in rest:
                        svc = rest[-1]
                        container = state["containers"].get(svc)
                        if container and container["running"]:
                            print(container["id"])
                        save_state(state)
                        return 0
                    for svc, info in state["containers"].items():
                        status = "running" if info["running"] else "exited"
                        print(f"{{svc}} {{status}} {{info['image']}}")
                    save_state(state)
                    return 0

                if subcmd == "logs":
                    save_state(state)
                    return 0

                save_state(state)
                return 2

            if argv[0] == "inspect" and ("--format" in argv or "-f" in argv):
                targets = positional_args_skipping_format(argv[1:])
                if not targets:
                    save_state(state)
                    return 1
                cid = targets[-1]
                for container in state["containers"].values():
                    if container["id"] == cid:
                        print(container["image_id"])
                        save_state(state)
                        return 0
                save_state(state)
                return 1

            if argv[0] == "image" and len(argv) >= 2 and argv[1] == "inspect":
                targets = positional_args_skipping_format(argv[2:])
                if not targets:
                    save_state(state)
                    return 1
                img_id = targets[-1]
                digests = state["image_digests"].get(img_id)
                if digests is None:
                    save_state(state)
                    return 1
                if os.environ.get("MISMATCH_APP_DIGEST") == "1" and img_id == state["containers"].get("app", {{}}).get(
                    "image_id"
                ):
                    digests = [MISMATCHED_APP_DIGEST]
                print(json.dumps(digests))
                save_state(state)
                return 0

            save_state(state)
            return 2


        raise SystemExit(main(sys.argv[1:]))
        """
    )
    shim_path.write_text(script, encoding="utf-8")
    shim_path.chmod(shim_path.stat().st_mode | stat.S_IXUSR)


def _write_fake_curl_shim(shim_path: Path, state_path: Path) -> None:
    """Write a deterministic fake ``curl`` shim that succeeds only when ``app`` is running."""
    script = textwrap.dedent(
        f"""\
        #!{sys.executable}
        from __future__ import annotations

        import json
        import sys
        from pathlib import Path

        STATE_PATH = Path({str(state_path)!r})


        def main(argv: list[str]) -> int:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            urls = [arg for arg in argv if not arg.startswith("-")]
            state.setdefault("curl_urls", []).extend(urls)
            STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
            if state["containers"].get("app", {{}}).get("running"):
                print("ok")
                return 0
            print("connection refused", file=sys.stderr)
            return 7


        raise SystemExit(main(sys.argv[1:]))
        """
    )
    shim_path.write_text(script, encoding="utf-8")
    shim_path.chmod(shim_path.stat().st_mode | stat.S_IXUSR)


def test_rollback_recreate_switches_image_while_compose_start_reapplies_failed_migration(tmp_path: Path) -> None:
    """Contract simulation: ``compose start`` keeps the failed image and reapplies migration; recreate fixes both."""
    failed_app = "ghcr.io/camptower/camptower@sha256:" + "a" * 64
    rollback_app = "ghcr.io/camptower/camptower@sha256:" + "b" * 64
    failed_updater = "ghcr.io/camptower/camptower-updater@sha256:" + "c" * 64
    rollback_updater = "ghcr.io/camptower/camptower-updater@sha256:" + "d" * 64

    workers = _app_image_worker_services(REPO_ROOT / "docker-compose.yml")
    base_workers = [svc for svc in workers if svc != "consent-publication-notice-worker"]
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    with gzip.open(backup_dir / "valid.sql.gz", "wb") as handle:
        handle.write(b"old-restored\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    state_path = tmp_path / "docker-state.json"
    _write_fake_docker_shim(bin_dir / "docker", state_path, failed_app, failed_updater)

    def reset_state(db_schema: str = "new-irreversible") -> None:
        containers: dict[str, dict[str, Any]] = {}
        image_digests: dict[str, list[str]] = {}
        for svc in ("app", *workers):
            img_id = "img-" + failed_app.split("sha256:")[-1][:16]
            containers[svc] = {"id": f"cid-{svc}-1", "image": failed_app, "running": True, "image_id": img_id}
            image_digests[img_id] = [failed_app]
        updater_img_id = "img-" + failed_updater.split("sha256:")[-1][:16]
        containers["updater"] = {
            "id": "cid-updater-1",
            "image": failed_updater,
            "running": True,
            "image_id": updater_img_id,
        }
        image_digests[updater_img_id] = [failed_updater]
        containers["db"] = {"id": "cid-db-1", "image": "postgres:16-alpine", "running": True, "image_id": "img-pg"}
        image_digests["img-pg"] = ["postgres:16-alpine"]
        state_path.write_text(
            json.dumps(
                {
                    "db_schema": db_schema,
                    "pulled": [failed_app, failed_updater],
                    "containers": containers,
                    "image_digests": image_digests,
                    "next_seq": 1,
                    "commands": [],
                }
            ),
            encoding="utf-8",
        )

    def run_cmd(
        cmd: list[str],
        extra_env: dict[str, str] | None = None,
        *,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "BACKUP_DIR": str(backup_dir),
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
            **(extra_env or {}),
        }
        return subprocess.run(cmd, env=env, check=check, capture_output=True, text=True)

    def running_repo_digests(service: str) -> list[str]:
        cid = run_cmd(["docker", "compose", "ps", "-q", service]).stdout.strip()
        assert cid, f"Expected running container for {service}"
        img_id = run_cmd(["docker", "inspect", "--format", "{{.Image}}", cid]).stdout.strip()
        raw = run_cmd(["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", img_id]).stdout.strip()
        parsed = json.loads(raw)
        assert isinstance(parsed, list)
        return [str(item) for item in parsed]

    restore_script = str(REPO_ROOT / "scripts" / "postgres-restore.sh")

    # 0. Shim preconditions: profile enforcement and pull-before-up enforcement.
    reset_state("new-irreversible")
    missing_profile = run_cmd(["docker", "compose", "stop", "consent-publication-notice-worker"], check=False)
    assert missing_profile.returncode == 1
    assert "--profile consent-notices" in missing_profile.stderr
    unpulled_up = run_cmd(
        ["docker", "compose", "up", "-d", "--force-recreate", "--no-deps", "app"],
        {"APP_IMAGE": rollback_app},
        check=False,
    )
    assert unpulled_up.returncode == 1
    assert "not pulled" in unpulled_up.stderr

    # 1. Negative control: docker compose start app ignores new APP_IMAGE and reapplies failed migration.
    reset_state("new-irreversible")
    run_cmd(["docker", "compose", "stop", "app"])
    run_cmd(["bash", restore_script, "valid.sql.gz"], {"RESTORE_CONFIRM": "YES"})
    assert json.loads(state_path.read_text(encoding="utf-8"))["db_schema"] == "old-restored"

    run_cmd(["docker", "compose", "start", "app"], {"APP_IMAGE": rollback_app})
    assert running_repo_digests("app") == [failed_app]
    assert json.loads(state_path.read_text(encoding="utf-8"))["db_schema"] == "new-irreversible"

    # 2. Fall A (image-only rollback): pull + --force-recreate switches app, updater, and all workers cleanly.
    reset_state("old-restored")
    fall_a_env = {"APP_IMAGE": rollback_app, "UPDATER_IMAGE": rollback_updater}
    run_cmd(["docker", "compose", "pull", "app"], fall_a_env)
    run_cmd(["docker", "compose", "up", "-d", "--force-recreate", "--no-deps", "app"], fall_a_env)
    assert running_repo_digests("app") == [rollback_app]
    run_cmd(["docker", "compose", "pull", "updater"], fall_a_env)
    run_cmd(["docker", "compose", "up", "-d", "--force-recreate", "updater"], fall_a_env)
    run_cmd(["docker", "compose", "pull", *base_workers], fall_a_env)
    run_cmd(["docker", "compose", "up", "-d", "--force-recreate", *base_workers], fall_a_env)
    run_cmd(
        ["docker", "compose", "--profile", "consent-notices", "pull", "consent-publication-notice-worker"],
        fall_a_env,
    )
    run_cmd(
        [
            "docker",
            "compose",
            "--profile",
            "consent-notices",
            "up",
            "-d",
            "--force-recreate",
            "consent-publication-notice-worker",
        ],
        fall_a_env,
    )
    for svc in ("app", *workers):
        assert running_repo_digests(svc) == [rollback_app]
    assert running_repo_digests("updater") == [rollback_updater]
    fall_a_commands = json.loads(state_path.read_text(encoding="utf-8"))["commands"]
    _assert_no_compose_start(fall_a_commands)
    assert ["compose", "pull", "app"] in fall_a_commands
    assert ["compose", "pull", "updater"] in fall_a_commands
    assert ["compose", "up", "-d", "--force-recreate", "--no-deps", "app"] in fall_a_commands
    assert ["compose", "up", "-d", "--force-recreate", "updater"] in fall_a_commands

    # 3. Fall B (irreversible migration rollback): stop all DB-connected app/updater/worker containers,
    # restore DB with real postgres-restore.sh, pull & force-recreate app, verify digest, pull updater,
    # then recreate updater and all workers.
    reset_state("new-irreversible")
    run_cmd(["docker", "compose", "--profile", "consent-notices", "stop", "app", "updater", *workers])
    stopped_state = json.loads(state_path.read_text(encoding="utf-8"))
    assert stopped_state["containers"]["db"]["running"] is True
    for svc in ("app", "updater", *workers):
        assert stopped_state["containers"][svc]["running"] is False

    run_cmd(["bash", restore_script, "valid.sql.gz"], {"RESTORE_CONFIRM": "YES"})
    assert json.loads(state_path.read_text(encoding="utf-8"))["db_schema"] == "old-restored"

    fall_b_env = {"APP_IMAGE": rollback_app, "UPDATER_IMAGE": rollback_updater}
    run_cmd(["docker", "compose", "pull", "app"], fall_b_env)
    run_cmd(["docker", "compose", "up", "-d", "--force-recreate", "--no-deps", "app"], fall_b_env)
    assert running_repo_digests("app") == [rollback_app]
    assert json.loads(state_path.read_text(encoding="utf-8"))["db_schema"] == "old-restored"

    run_cmd(["docker", "compose", "pull", "updater"], fall_b_env)
    run_cmd(["docker", "compose", "up", "-d", "--force-recreate", "updater", *base_workers], fall_b_env)
    run_cmd(
        [
            "docker",
            "compose",
            "--profile",
            "consent-notices",
            "up",
            "-d",
            "--force-recreate",
            "consent-publication-notice-worker",
        ],
        fall_b_env,
    )
    final_state = json.loads(state_path.read_text(encoding="utf-8"))
    assert final_state["db_schema"] == "old-restored"
    for svc in ("app", *workers):
        assert running_repo_digests(svc) == [rollback_app]
    assert running_repo_digests("updater") == [rollback_updater]
    fall_b_commands = final_state["commands"]
    _assert_no_compose_start(fall_b_commands)
    assert ["compose", "--profile", "consent-notices", "stop", "app", "updater", *workers] in fall_b_commands
    assert ["compose", "pull", "app"] in fall_b_commands
    assert ["compose", "pull", "updater"] in fall_b_commands
    assert ["compose", "up", "-d", "--force-recreate", "--no-deps", "app"] in fall_b_commands
    assert ["compose", "up", "-d", "--force-recreate", "updater", *base_workers] in fall_b_commands
    assert [
        "compose",
        "--profile",
        "consent-notices",
        "up",
        "-d",
        "--force-recreate",
        "consent-publication-notice-worker",
    ] in fall_b_commands


def _python_with_cryptography() -> str:
    """Return a Python interpreter that can import ``cryptography`` AEAD primitives."""
    candidates: list[str] = [sys.executable]
    system_python = shutil.which("python3")
    if system_python and system_python not in candidates:
        candidates.append(system_python)
    clean_env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    for probe_env in (clean_env, os.environ):
        for candidate in candidates:
            probe = subprocess.run(
                [candidate, "-c", "from cryptography.hazmat.primitives.ciphers.aead import AESGCM"],
                env=probe_env,
                check=False,
                capture_output=True,
                text=True,
            )
            if probe.returncode == 0:
                return candidate
    raise AssertionError(f"No Python interpreter with 'cryptography' found among {candidates!r}")


def test_release_security_documents_encrypted_backup_decrypt_and_cleanup() -> None:
    """``docs/release-security.md`` must document encrypted backup prep, cleanup, and plain ``.trivyignore`` syntax."""
    doc_text = (REPO_ROOT / "docs" / "release-security.md").read_text(encoding="utf-8")

    section_3_1 = _extract_markdown_section(doc_text, "### 3.1 Minimaler sicherer Update-Pfad", "### 3.2")
    assert "BACKUP_ENCRYPTION_KEY" in section_3_1
    assert ".sql.gz.enc" in section_3_1
    assert "updater:/backups" in section_3_1
    assert "docker compose config --format json" in section_3_1
    assert "decrypt-backup" in section_3_1

    fall_b, fall_b_block = _extract_fall_b_block()
    assert "BACKUP_ENCRYPTION_KEY" in fall_b
    assert "0600" in fall_b
    assert "0700" in fall_b
    assert ".restore-tmp-" in fall_b
    assert "--force" in fall_b
    assert "10001:10001" in fall_b
    assert ".sql.gz.enc" in fall_b
    assert "docker compose config --format json" in fall_b
    assert "COMPOSE_PROJECT_NAME" in fall_b
    assert "COMPOSE_FILE" in fall_b
    assert "COMPOSE_ENV_FILES" in fall_b

    fall_b_lines = _shell_statements(fall_b_block)
    indices = _assert_fall_b_safe_statements(fall_b_block, fall_b_lines)

    decrypt_line = fall_b_lines[indices["decrypt"]]
    assert "docker compose run --rm --no-deps updater" in decrypt_line
    assert "python /opt/updater/deployment_agent.py decrypt-backup" in decrypt_line
    assert '--input "/backups/${BACKUP_FILE}"' in decrypt_line
    assert '--output "/backups/${RESTORE_TMP_SUBDIR}/restore.sql.gz"' in decrypt_line
    assert "BACKUP_ENCRYPTION_KEY" not in decrypt_line, "BACKUP_ENCRYPTION_KEY must not be passed on the CLI"

    trap_line = fall_b_lines[indices["trap"]]
    assert 'rm -rf -- "${RESTORE_TMP_DIR}"' in trap_line
    assert "EXIT" in trap_line

    restore_line = fall_b_lines[indices["restore"]]
    assert 'BACKUP_DIR="${RESTORE_TMP_DIR}"' in restore_line
    assert "RESTORE_CONFIRM=YES" in restore_line
    assert "restore.sql.gz" in restore_line

    cleanup_line = fall_b_lines[indices["cleanup"]]
    assert "RESTORE_TMP_DIR" in cleanup_line
    assert ".sql.gz.enc" not in cleanup_line, "Cleanup must preserve the encrypted .sql.gz.enc archive"

    section_6_4 = _extract_markdown_section(doc_text, "### 6.4 Security-Ausnahmenregister", "## 7.")
    assert ".trivyignore" in section_6_4
    assert "exp:YYYY-MM-DD" in section_6_4
    assert "#" in section_6_4
    assert ".trivyignore.yaml" in section_6_4
    assert "statement" in section_6_4
    assert "expired_at" in section_6_4


def _encrypt_synthetic_backup(crypto_python: str, target: Path, payload: str, key: str) -> bytes:
    """Encrypt a synthetic gzipped SQL payload using ``deployment_agent.encrypt_backup_stream``."""
    encrypt_snippet = textwrap.dedent(
        """\
        import gzip
        import io
        import os
        import sys
        from pathlib import Path

        import deployment_agent

        target = Path(sys.argv[1])
        payload = sys.argv[2].encode("utf-8")
        plain_buffer = io.BytesIO(gzip.compress(payload))
        with target.open("wb") as handle:
            deployment_agent.encrypt_backup_stream(plain_buffer, handle, os.environ["BACKUP_ENCRYPTION_KEY"])
        """
    )
    existing_pythonpath = os.environ.get("PYTHONPATH")
    encrypt_env = {
        **os.environ,
        "BACKUP_ENCRYPTION_KEY": key,
        "PYTHONPATH": (f"{REPO_ROOT}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else str(REPO_ROOT)),
    }
    encrypt_result = subprocess.run(
        [crypto_python, "-c", encrypt_snippet, str(target), payload],
        env=encrypt_env,
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert encrypt_result.returncode == 0, encrypt_result.stderr
    enc_bytes = target.read_bytes()
    assert enc_bytes
    return enc_bytes


def test_encrypted_backup_decrypt_prepare_restore_and_cleanup(tmp_path: Path) -> None:
    """Encrypted ``.sql.gz.enc`` fails direct restore, decrypts cleanly with 0600, restores, and cleans up."""
    crypto_python = _python_with_cryptography()
    dummy_key = "synthetic-test-backup-key-32-bytes-ok!"
    wrong_key = "synthetic-wrong-backup-key-32-bytes-x!"
    expected_sql = "SELECT 'encrypted-rollback-ok';\n"

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    enc_path = backup_dir / "pre-update.sql.gz.enc"
    dec_path = backup_dir / "restore-tmp.sql.gz"
    agent_script = REPO_ROOT / "deployment_agent.py"
    restore_script = REPO_ROOT / "scripts" / "postgres-restore.sh"

    enc_bytes = _encrypt_synthetic_backup(crypto_python, enc_path, expected_sql, dummy_key)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    args_log = tmp_path / "docker-args.txt"
    stdin_log = tmp_path / "docker-stdin.sql"
    docker_shim = bin_dir / "docker"
    docker_shim.write_text(
        f'#!/usr/bin/env bash\nset -euo pipefail\nprintf "%s\\n" "$*" > "{args_log}"\ncat > "{stdin_log}"\n',
        encoding="utf-8",
    )
    docker_shim.chmod(docker_shim.stat().st_mode | stat.S_IXUSR)

    restore_env = {
        **os.environ,
        "BACKUP_DIR": str(backup_dir),
        "RESTORE_CONFIRM": "YES",
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
    }

    # Negative control: direct restore on .sql.gz.enc fails because gzip -dc cannot read ciphertext.
    neg_restore = subprocess.run(
        ["bash", str(restore_script), enc_path.name],
        env=restore_env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert neg_restore.returncode != 0

    decrypt_cmd = [
        crypto_python,
        str(agent_script),
        "decrypt-backup",
        "--input",
        str(enc_path),
        "--output",
        str(dec_path),
    ]
    assert dummy_key not in " ".join(decrypt_cmd)
    decrypt_env = {**os.environ, "BACKUP_ENCRYPTION_KEY": dummy_key}

    # First decrypt succeeds with strict 0600 permissions and never leaks the key.
    dec_result = subprocess.run(decrypt_cmd, env=decrypt_env, check=False, capture_output=True, text=True)
    assert dec_result.returncode == 0, dec_result.stderr
    assert stat.S_IMODE(dec_path.stat().st_mode) == 0o600
    assert dummy_key not in dec_result.stdout
    assert dummy_key not in dec_result.stderr
    assert gzip.decompress(dec_path.read_bytes()).decode("utf-8") == expected_sql

    # Overwrite refusal without --force preserves existing content.
    sentinel = b"sentinel-preserve-me"
    dec_path.write_bytes(sentinel)
    dec_path.chmod(0o600)
    refused = subprocess.run(decrypt_cmd, env=decrypt_env, check=False, capture_output=True, text=True)
    assert refused.returncode != 0
    assert dec_path.read_bytes() == sentinel
    assert dummy_key not in refused.stdout + refused.stderr

    # Symlink target refusal without --force preserves both the symlink and its target content.
    sentinel_target = backup_dir / "foreign-sentinel.txt"
    symlink_sentinel = b"foreign-symlink-target-preserve-me"
    sentinel_target.write_bytes(symlink_sentinel)
    sentinel_target.chmod(0o600)
    symlink_out = backup_dir / "existing-link.sql.gz"
    symlink_out.symlink_to(sentinel_target)
    symlink_refused = subprocess.run(
        [crypto_python, str(agent_script), "decrypt-backup", "--input", str(enc_path), "--output", str(symlink_out)],
        env=decrypt_env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert symlink_refused.returncode != 0
    assert symlink_out.is_symlink()
    assert symlink_out.resolve() == sentinel_target.resolve()
    assert sentinel_target.read_bytes() == symlink_sentinel
    assert dummy_key not in symlink_refused.stdout + symlink_refused.stderr

    # Atomic --force overwrite succeeds with 0600 permissions and restores the gzipped payload.
    forced = subprocess.run([*decrypt_cmd, "--force"], env=decrypt_env, check=False, capture_output=True, text=True)
    assert forced.returncode == 0, forced.stderr
    assert stat.S_IMODE(dec_path.stat().st_mode) == 0o600
    assert gzip.decompress(dec_path.read_bytes()).decode("utf-8") == expected_sql
    assert dummy_key not in forced.stdout + forced.stderr

    # Wrong key leaves no target or temporary partial file behind.
    bad_path = backup_dir / "wrong-key.sql.gz"
    before_entries = {entry.name for entry in backup_dir.iterdir()}
    bad_result = subprocess.run(
        [crypto_python, str(agent_script), "decrypt-backup", "--input", str(enc_path), "--output", str(bad_path)],
        env={**os.environ, "BACKUP_ENCRYPTION_KEY": wrong_key},
        check=False,
        capture_output=True,
        text=True,
    )
    assert bad_result.returncode != 0
    assert not bad_path.exists()
    assert {entry.name for entry in backup_dir.iterdir()} == before_entries
    assert wrong_key not in bad_result.stdout + bad_result.stderr

    # Restore succeeds on the decrypted temporary .sql.gz file.
    ok_restore = subprocess.run(
        ["bash", str(restore_script), dec_path.name],
        env=restore_env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert ok_restore.returncode == 0, ok_restore.stderr
    assert "Restore completed from:" in ok_restore.stdout
    logged_args = args_log.read_text(encoding="utf-8")
    assert "compose exec -T db" in logged_args
    assert "psql -v ON_ERROR_STOP=1" in logged_args
    assert stdin_log.read_text(encoding="utf-8") == expected_sql

    # Cleanup removes temporary plaintext while keeping the encrypted archive intact.
    dec_path.unlink()
    assert not dec_path.exists()
    assert enc_path.exists()
    assert enc_path.read_bytes() == enc_bytes


def test_fall_b_runbook_executes_safely_with_env_persistence_dir_preflight_failure_cleanup_and_success(
    tmp_path: Path,
) -> None:
    """Execute the actual Fall B runbook block across preflight, failure-trap, and happy-path scenarios."""
    real_docker = shutil.which("docker")
    assert real_docker is not None, "Real docker binary with Compose support is required for Fall B E2E test"
    crypto_python = _python_with_cryptography()

    _fall_b_md, raw_fall_b_block = _extract_fall_b_block()
    backup_placeholder = 'BACKUP_FILE="fliegerlager-YYYYMMDDTHHMMSSZ.sql.gz.enc"'
    image_placeholder = 'ROLLBACK_APP_IMAGE="ghcr.io/camptower/camptower@sha256:<rollback-app-digest>"'
    assert raw_fall_b_block.count(backup_placeholder) == 1
    assert raw_fall_b_block.count(image_placeholder) == 1

    failed_app = "ghcr.io/camptower/camptower@sha256:" + "a" * 64
    rollback_app = "ghcr.io/camptower/camptower@sha256:" + "b" * 64
    failed_updater = "ghcr.io/camptower/camptower-updater@sha256:" + "c" * 64
    dummy_key = "synthetic-fall-b-backup-key-32-bytes-ok!"
    wrong_key = "synthetic-fall-b-wrong-key-32-bytes-bad!"
    synthetic_pg_password = "synthetic-pg-password-must-not-leak!"
    synthetic_django_secret = "synthetic-django-secret-must-not-leak-0123456789abcdef!"
    secrets_to_check = (dummy_key, wrong_key, synthetic_pg_password, synthetic_django_secret)

    deploy_dir = tmp_path / "deploy"
    deploy_dir.mkdir()
    shutil.copy2(REPO_ROOT / "docker-compose.yml", deploy_dir / "docker-compose.yml")
    scripts_dir = deploy_dir / "scripts"
    scripts_dir.mkdir()
    restore_target = scripts_dir / "postgres-restore.sh"
    shutil.copy2(REPO_ROOT / "scripts" / "postgres-restore.sh", restore_target)
    restore_target.chmod(restore_target.stat().st_mode | stat.S_IXUSR)

    # Non-bind override compose file (named volume for updater:/backups) for scenario 2.
    compose_raw = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    updater_vols = list(compose_raw["services"]["updater"]["volumes"])
    compose_raw["services"]["updater"]["volumes"] = [
        "updater_backups:/backups" if str(entry).endswith(":/backups") else entry for entry in updater_vols
    ]
    compose_raw.setdefault("volumes", {})["updater_backups"] = {}
    nonbind_compose = deploy_dir / "docker-compose.nonbind.yml"
    nonbind_compose.write_text(yaml.safe_dump(compose_raw, sort_keys=False), encoding="utf-8")

    custom_persist = tmp_path / "custom-persist"
    custom_backups = custom_persist / "backups"
    custom_backups.mkdir(parents=True, mode=0o700)
    custom_backups.chmod(0o700)
    canary_path = tmp_path / "env-was-sourced-canary"

    enc_path = custom_backups / "pre-update.sql.gz.enc"
    enc_bytes = _encrypt_synthetic_backup(crypto_python, enc_path, "old-restored\n", dummy_key)

    # Pre-seed foreign regular file, symlink + target, and concurrent sibling temp dir.
    regular_sentinel = custom_backups / "restore-tmp.sql.gz"
    regular_sentinel_bytes = b"foreign-regular-sentinel"
    regular_sentinel.write_bytes(regular_sentinel_bytes)
    regular_sentinel.chmod(0o600)

    symlink_target = custom_backups / "foreign-sentinel.txt"
    symlink_target_bytes = b"foreign-symlink-sentinel"
    symlink_target.write_bytes(symlink_target_bytes)
    symlink_target.chmod(0o600)

    symlink_sentinel = custom_backups / "restore.sql.gz"
    symlink_sentinel.symlink_to(symlink_target)

    concurrent_dir = custom_backups / ".restore-tmp-concurrent"
    concurrent_dir.mkdir(mode=0o700)
    concurrent_file = concurrent_dir / "peer.sql.gz"
    concurrent_file_bytes = b"concurrent-peer"
    concurrent_file.write_bytes(concurrent_file_bytes)
    concurrent_file.chmod(0o600)

    expected_backup_entries = {
        "pre-update.sql.gz.enc",
        "restore-tmp.sql.gz",
        "foreign-sentinel.txt",
        "restore.sql.gz",
        ".restore-tmp-concurrent",
    }

    def assert_sentinels_intact() -> None:
        actual_entries = {entry.name for entry in custom_backups.iterdir()}
        assert actual_entries == expected_backup_entries, (
            f"Unexpected entries in custom_backups: {sorted(actual_entries)!r}"
        )
        assert enc_path.exists() and enc_path.read_bytes() == enc_bytes
        assert regular_sentinel.is_file() and not regular_sentinel.is_symlink()
        assert regular_sentinel.read_bytes() == regular_sentinel_bytes
        assert symlink_target.is_file() and not symlink_target.is_symlink()
        assert symlink_target.read_bytes() == symlink_target_bytes
        assert symlink_sentinel.is_symlink()
        assert symlink_sentinel.resolve() == symlink_target.resolve()
        assert concurrent_dir.is_dir() and not concurrent_dir.is_symlink()
        assert {entry.name for entry in concurrent_dir.iterdir()} == {"peer.sql.gz"}
        assert concurrent_file.read_bytes() == concurrent_file_bytes

    def write_env_file(*, backup_key: str) -> None:
        env_lines: list[str] = []
        for raw_line in (REPO_ROOT / "deploy" / ".env.example").read_text(encoding="utf-8").splitlines():
            if raw_line.startswith("PERSISTENCE_DIR="):
                env_lines.append(f"PERSISTENCE_DIR={custom_persist}")
            elif raw_line.startswith("BACKUP_ENCRYPTION_KEY="):
                env_lines.append(f"BACKUP_ENCRYPTION_KEY={backup_key}")
            elif raw_line.startswith("POSTGRES_PASSWORD="):
                env_lines.append(f"POSTGRES_PASSWORD={synthetic_pg_password}")
            elif raw_line.startswith("DATABASE_URL="):
                env_lines.append(f"DATABASE_URL=postgres://fliegerlager:{synthetic_pg_password}@db:5432/fliegerlager")
            elif raw_line.startswith("DJANGO_SECRET_KEY="):
                env_lines.append(f"DJANGO_SECRET_KEY={synthetic_django_secret}")
            else:
                env_lines.append(raw_line)
        env_lines.append(f"CANARY_NOT_SHELL=$(touch {canary_path})")
        (deploy_dir / ".env").write_text("\n".join(env_lines) + "\n", encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    state_path = tmp_path / "docker-state.json"
    _write_fake_docker_shim(
        bin_dir / "docker",
        state_path,
        failed_app,
        failed_updater,
        real_docker=real_docker,
        crypto_python=crypto_python,
        agent_script=REPO_ROOT / "deployment_agent.py",
    )
    _write_fake_curl_shim(bin_dir / "curl", state_path)

    workers = _app_image_worker_services(REPO_ROOT / "docker-compose.yml")
    mismatched_app = "ghcr.io/camptower/camptower@sha256:" + "e" * 64

    def reset_state() -> None:
        containers: dict[str, dict[str, Any]] = {}
        image_digests: dict[str, list[str]] = {}
        failed_app_img = "img-" + failed_app.split("sha256:")[-1][:16]
        for svc in ("app", *workers):
            containers[svc] = {"id": f"cid-{svc}-1", "image": failed_app, "running": True, "image_id": failed_app_img}
        image_digests[failed_app_img] = [failed_app]
        failed_updater_img = "img-" + failed_updater.split("sha256:")[-1][:16]
        containers["updater"] = {
            "id": "cid-updater-1",
            "image": failed_updater,
            "running": True,
            "image_id": failed_updater_img,
        }
        image_digests[failed_updater_img] = [failed_updater]
        containers["db"] = {"id": "cid-db-1", "image": "postgres:16-alpine", "running": True, "image_id": "img-pg"}
        image_digests["img-pg"] = ["postgres:16-alpine"]
        state_path.write_text(
            json.dumps(
                {
                    "db_schema": "new-irreversible",
                    "pulled": [failed_app, failed_updater],
                    "containers": containers,
                    "image_digests": image_digests,
                    "next_seq": 1,
                    "commands": [],
                    "curl_urls": [],
                }
            ),
            encoding="utf-8",
        )

    def render_fall_b(backup_filename: str, rollback_image: str | None = rollback_app) -> str:
        rendered = raw_fall_b_block.replace(backup_placeholder, f'BACKUP_FILE="{backup_filename}"', 1)
        if rollback_image is not None:
            rendered = rendered.replace(image_placeholder, f'ROLLBACK_APP_IMAGE="{rollback_image}"', 1)
        return rendered

    def run_fall_b(
        backup_filename: str,
        *,
        rollback_image: str | None = rollback_app,
        interactive: bool = False,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
        env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
            "HOME": str(fake_home),
            "HISTFILE": "/dev/null",
            "COMPOSE_PROJECT_NAME": "fallb-e2e-test",
            **(extra_env or {}),
        }
        for key in (
            "PERSISTENCE_DIR",
            "BACKUP_ENCRYPTION_KEY",
            "APP_IMAGE",
            "UPDATER_IMAGE",
            "BACKUP_DIR",
            "MISMATCH_APP_DIGEST",
            "FAIL_RESTORE",
        ):
            if extra_env is None or key not in extra_env:
                env.pop(key, None)
        env.pop("RESTORE_CONFIRM", None)
        cmd = ["bash", "-i"] if interactive else ["bash"]
        proc = subprocess.run(
            cmd,
            input=render_fall_b(backup_filename, rollback_image=rollback_image),
            cwd=deploy_dir,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        state = json.loads(state_path.read_text(encoding="utf-8"))
        combined_output = proc.stdout + proc.stderr
        for secret in secrets_to_check:
            assert secret not in combined_output, "Synthetic .env secret leaked into Fall B output"
        for argv in state["commands"]:
            joined = " ".join(argv)
            for secret in secrets_to_check:
                assert secret not in joined, "Synthetic .env secret passed on docker CLI"
        assert not canary_path.exists(), ".env was executed as shell code!"
        assert_sentinels_intact()
        return proc, state

    def compose_subcommands(commands: list[list[str]]) -> list[str]:
        found: list[str] = []
        for argv in commands:
            if argv[:1] != ["compose"]:
                continue
            args = argv[1:]
            while len(args) >= 2 and args[0] == "--profile":
                args = args[2:]
            if args:
                found.append(args[0])
        return found

    # 1. Invalid/placeholder ROLLBACK_APP_IMAGE aborts BEFORE downtime.
    write_env_file(backup_key=dummy_key)
    reset_state()
    proc1, state1 = run_fall_b("pre-update.sql.gz.enc", rollback_image=None)
    assert proc1.returncode != 0
    subcmds1 = compose_subcommands(state1["commands"])
    assert "config" in subcmds1
    assert not (set(subcmds1) & {"stop", "run", "exec", "pull", "up", "start"}), f"Unexpected commands: {subcmds1!r}"
    for info in state1["containers"].values():
        assert info["running"] is True

    # 2a. Missing backup file aborts BEFORE downtime (zero stop/run/exec/pull/up/start).
    write_env_file(backup_key=dummy_key)
    reset_state()
    proc2a, state2a = run_fall_b("missing.sql.gz.enc")
    assert proc2a.returncode != 0
    subcmds2a = compose_subcommands(state2a["commands"])
    assert "config" in subcmds2a
    assert not (set(subcmds2a) & {"stop", "run", "exec", "pull", "up", "start"}), f"Unexpected commands: {subcmds2a!r}"
    for info in state2a["containers"].values():
        assert info["running"] is True

    # 2b. Non-bind (named volume) updater:/backups mount aborts BEFORE downtime.
    write_env_file(backup_key=dummy_key)
    reset_state()
    proc2b, state2b = run_fall_b("pre-update.sql.gz.enc", extra_env={"COMPOSE_FILE": nonbind_compose.name})
    assert proc2b.returncode != 0
    subcmds2b = compose_subcommands(state2b["commands"])
    assert "config" in subcmds2b
    assert not (set(subcmds2b) & {"stop", "run", "exec", "pull", "up", "start"}), f"Unexpected commands: {subcmds2b!r}"
    for info in state2b["containers"].values():
        assert info["running"] is True

    # 3. Deliberately failed restore inside interactive bash (`bash -i`):
    #    trap deletes ONLY own .restore-tmp-* dir, preserves sentinels & sibling dir, aborts recreate.
    write_env_file(backup_key=dummy_key)
    reset_state()
    proc3, state3 = run_fall_b("pre-update.sql.gz.enc", interactive=True, extra_env={"FAIL_RESTORE": "1"})
    assert proc3.returncode != 0
    subcmds3 = compose_subcommands(state3["commands"])
    assert "run" in subcmds3 and "exec" in subcmds3
    assert not (set(subcmds3) & {"pull", "up", "start"}), f"Unexpected recreate after failed restore: {subcmds3!r}"
    assert_sentinels_intact()

    # 4. Deliberately failed decrypt-backup (wrong key in .env) inside interactive bash (`bash -i`):
    #    trap deletes ONLY own .restore-tmp-* dir, preserves sentinels & sibling dir, aborts exec/recreate.
    write_env_file(backup_key=wrong_key)
    reset_state()
    proc4, state4 = run_fall_b("pre-update.sql.gz.enc", interactive=True)
    assert proc4.returncode != 0
    subcmds4 = compose_subcommands(state4["commands"])
    assert "run" in subcmds4
    assert not (set(subcmds4) & {"exec", "pull", "up", "start"}), f"Unexpected steps after failed decrypt: {subcmds4!r}"
    assert_sentinels_intact()

    # 5. RepoDigests mismatch (MISMATCH_APP_DIGEST=1) inside interactive bash (`bash -i`):
    #    restore succeeds & own temp dir cleaned up, app recreated & healthz called,
    #    then RepoDigests verification aborts BEFORE pull updater and any updater/worker recreation.
    write_env_file(backup_key=dummy_key)
    reset_state()
    proc5, state5 = run_fall_b("pre-update.sql.gz.enc", interactive=True, extra_env={"MISMATCH_APP_DIGEST": "1"})
    assert proc5.returncode != 0
    assert state5["db_schema"] == "old-restored"
    assert state5["containers"]["app"]["running"] is True
    assert state5["containers"]["app"]["image"] == rollback_app
    assert "http://127.0.0.1:8000/healthz/" in state5["curl_urls"]
    assert mismatched_app in proc5.stdout + proc5.stderr, (
        f"Expected mismatched digest {mismatched_app} in output: stdout={proc5.stdout!r} stderr={proc5.stderr!r}"
    )
    assert ["compose", "pull", "updater"] not in state5["commands"], (
        f"Unexpected pull updater after RepoDigests mismatch: {state5['commands']!r}"
    )
    for argv in state5["commands"]:
        if argv[:1] == ["compose"] and "up" in argv:
            for svc in ("updater", *workers):
                assert svc not in argv, f"Unexpected up for {svc!r} after RepoDigests mismatch: {argv!r}"
    assert state5["containers"]["updater"]["running"] is False
    for svc in workers:
        assert state5["containers"][svc]["running"] is False
    assert_sentinels_intact()

    # 6. Happy path with non-standard PERSISTENCE_DIR ONLY in .env.
    write_env_file(backup_key=dummy_key)
    reset_state()
    proc6, state6 = run_fall_b("pre-update.sql.gz.enc")
    assert proc6.returncode == 0, f"stdout={proc6.stdout}\nstderr={proc6.stderr}"
    assert state6["db_schema"] == "old-restored"
    for svc in ("app", *workers):
        assert state6["containers"][svc]["image"] == rollback_app
        assert state6["containers"][svc]["running"] is True
    assert state6["containers"]["updater"]["running"] is True
    assert "http://127.0.0.1:8000/healthz/" in state6["curl_urls"]
    inspect_idx = next(idx for idx, argv in enumerate(state6["commands"]) if argv[:2] == ["image", "inspect"])
    pull_updater_idx = state6["commands"].index(["compose", "pull", "updater"])
    assert inspect_idx < pull_updater_idx
    _assert_no_compose_start(state6["commands"])
    assert_sentinels_intact()
    assert not (deploy_dir / "data").exists(), "Fall B unexpectedly fell back to ./data"
