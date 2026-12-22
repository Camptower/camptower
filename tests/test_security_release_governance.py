"""Governance tests for release security workflows, exceptions, and disclosure docs."""

from __future__ import annotations

import datetime as dt
import gzip
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).parents[1]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
FULL_LOWERCASE_SHA = re.compile(r"^[0-9a-f]{40}$")
PINNED_ACTION = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@([0-9a-f]{40})$")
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

        comment_parts = [*pending_comments]
        if inline_comment:
            comment_parts.append(inline_comment)
        comment_metadata = " ".join(part for part in comment_parts if part).strip()

        # Explicit expiry directives may live inline on the entry line (Trivy exp:...) or in attached comments.
        directive_matches = list(EXPIRY_DIRECTIVE.finditer(entry_part)) + list(
            EXPIRY_DIRECTIVE.finditer(comment_metadata)
        )
        parsed_values: list[dt.date | dt.datetime] = []
        invalid_tokens: list[str] = []
        for match in directive_matches:
            token = _normalize_expiry_token(match.group(1))
            parsed = _parse_trivy_expiry(token)
            if parsed is None:
                invalid_tokens.append(token)
            else:
                parsed_values.append(parsed)

        if not directive_matches:
            errors.append(f"{path.name}:{line_number}: {entry_part} missing explicit expiry directive")
        elif invalid_tokens:
            errors.append(
                f"{path.name}:{line_number}: {entry_part} invalid expiry date(s): {', '.join(invalid_tokens)}"
            )
        elif len({value.isoformat() for value in parsed_values}) > 1:
            errors.append(f"{path.name}:{line_number}: {entry_part} ambiguous multiple expiry directives")

        # Rationale must come from comment metadata, never from the CVE/entry line itself.
        rationale_text = EXPIRY_DIRECTIVE.sub("", comment_metadata)
        rationale_text = EXPIRY_LABEL_WORD.sub("", rationale_text)
        rationale_text = re.sub(r"[\s:;,()\-]+", " ", rationale_text).strip()

        if not rationale_text:
            errors.append(f"{path.name}:{line_number}: {entry_part} missing rationale comment")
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
    """The reusable validator must enforce unambiguous expiry directives, RFC3339 support, and rationale."""
    missing_rationale = tmp_path / ".trivyignore"
    missing_rationale.write_text("CVE-2026-0001 # exp:2027-01-31\n", encoding="utf-8")
    assert validate_trivyignore_file(missing_rationale)

    missing_expiry = tmp_path / "missing_expiry.trivyignore"
    missing_expiry.write_text("# Temporary upstream delay\nCVE-2026-0002\n", encoding="utf-8")
    assert validate_trivyignore_file(missing_expiry)

    prose_date_only = tmp_path / "prose_date_only.trivyignore"
    prose_date_only.write_text("# Checked 2026-12-22, waiting for upstream\nCVE-2026-0003\n", encoding="utf-8")
    assert any("missing explicit expiry directive" in err for err in validate_trivyignore_file(prose_date_only))

    valid_plain = tmp_path / "valid.trivyignore"
    valid_plain.write_text("# False positive on test fixture, exp:2027-06-30\nCVE-2026-0004\n", encoding="utf-8")
    assert validate_trivyignore_file(valid_plain) == []

    valid_inline_trivy = tmp_path / "inline.trivyignore"
    valid_inline_trivy.write_text(
        "CVE-2026-0005 exp:2027-06-30 # False positive on fixture\n",
        encoding="utf-8",
    )
    assert validate_trivyignore_file(valid_inline_trivy) == []

    valid_prose_and_directive = tmp_path / "prose_plus_exp.trivyignore"
    valid_prose_and_directive.write_text(
        "# Audit 2026-02-30 note, reported 2026-12-22\nCVE-2026-0006 exp:2027-06-30\n",
        encoding="utf-8",
    )
    assert validate_trivyignore_file(valid_prose_and_directive) == []

    valid_rfc3339_plain = tmp_path / "rfc3339.trivyignore"
    valid_rfc3339_plain.write_text(
        "CVE-2026-0007 exp:2027-06-30T23:59:59Z # Awaiting upstream patch\n",
        encoding="utf-8",
    )
    assert validate_trivyignore_file(valid_rfc3339_plain) == []

    invalid_calendar = tmp_path / "invalid_calendar.trivyignore"
    invalid_calendar.write_text(
        "CVE-2026-0008 exp:2027-02-30 # Awaiting upstream patch\n",
        encoding="utf-8",
    )
    assert any("invalid expiry date" in err for err in validate_trivyignore_file(invalid_calendar))

    ambiguous_exp = tmp_path / "ambiguous.trivyignore"
    ambiguous_exp.write_text(
        "# exp:2027-06-30 awaiting patch\nCVE-2026-0009 exp:2027-07-01\n",
        encoding="utf-8",
    )
    assert any("ambiguous multiple expiry directives" in err for err in validate_trivyignore_file(ambiguous_exp))

    bare_expires_comment = tmp_path / "bare_expires.trivyignore"
    bare_expires_comment.write_text("CVE-2026-0010 exp:2027-06-30 # expires\n", encoding="utf-8")
    assert any("missing rationale comment" in err for err in validate_trivyignore_file(bare_expires_comment))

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
