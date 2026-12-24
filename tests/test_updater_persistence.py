"""Updater policy integrity checks use temporary, synthetic operator state only."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from config.updater_policy import DEFAULTS, PolicyStorageError, StaleRevision, UpdaterPolicyStore


def store(tmp_path):
    return UpdaterPolicyStore(tmp_path / "operator-settings.json", baseline=dict(DEFAULTS), ceiling="prod")


def test_rejects_malformed_or_stale_policies_and_preserves_previous_file(tmp_path, monkeypatch):
    policy = store(tmp_path)
    policy.save(expected_revision=0, actor_id=1, overrides={"UPDATE_HEALTH_TIMEOUT": 210})
    original = policy.path.read_bytes()
    with pytest.raises(ValueError):
        policy.change(expected_revision=1, actor_id=1, action=[], overrides={})
    with pytest.raises(ValueError):
        policy.save(expected_revision=1, actor_id=1, overrides={})
    assert policy.path.read_bytes() == original
    assert policy.path.stat().st_mode & 0o777 == 0o600
    for invalid in (
        dict(previous={"UPDATE_ENVIRONMENT": "dev"}),
        dict(version=True),
        dict(audit=[{}]),
        dict(unexpected=123),
    ):
        policy.path.write_text(json.dumps({**json.loads(original), **invalid}))
        with pytest.raises(PolicyStorageError):
            store(tmp_path).snapshot()
    policy.path.write_bytes(original)

    def unavailable(*args):
        raise OSError("read-only")

    monkeypatch.setattr("config.updater_policy.os.replace", unavailable)
    with pytest.raises(PolicyStorageError):
        policy.reset(expected_revision=1, actor_id=1)
    assert policy.path.read_bytes() == original


def test_backoff_groups_validate_as_a_whole_and_keep_other_changes(tmp_path):
    policy = store(tmp_path)
    policy.save(expected_revision=0, actor_id=7, overrides={"PORTAINER_STARTUP_TIMEOUT_SECONDS": 60})
    saved = policy.save(expected_revision=1, actor_id=7, overrides={"PORTAINER_STARTUP_MAX_BACKOFF_SECONDS": 45})
    assert saved.values["PORTAINER_STARTUP_TIMEOUT_SECONDS"] == 60
    assert saved.values["PORTAINER_STARTUP_MAX_BACKOFF_SECONDS"] == 45
    assert json.loads(policy.path.read_text())["audit"][-1]["changed"] == ["PORTAINER_STARTUP_MAX_BACKOFF_SECONDS"]


def test_concurrent_writers_preserve_exactly_one_revision(tmp_path):
    def save(actor):
        try:
            return (
                store(tmp_path).save(expected_revision=0, actor_id=actor, overrides={"LOG_LEVEL": "WARNING"}).revision
            )
        except StaleRevision:
            return 0

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, (1, 2))) == [0, 1]


def test_offline_recovery_help_does_not_require_healthy_agent_storage(tmp_path):
    import os
    import subprocess
    import sys

    policy = store(tmp_path)
    policy.path.write_text("invalid")
    result = subprocess.run(
        [sys.executable, "deployment_agent.py", "decrypt-backup", "--help"],
        env={**os.environ, "UPDATE_STATE_FILE": str(tmp_path / "status.json")},
        capture_output=True,
    )
    assert result.returncode == 0


def test_agent_reloads_verified_values_only_on_process_start(tmp_path):
    import os
    import subprocess
    import sys

    policy = store(tmp_path)
    policy.save(
        expected_revision=0,
        actor_id=1,
        overrides={
            "MAX_AGENT_CONCURRENT_REQUESTS": 4,
            "PORTAINER_REQUEST_TIMEOUT_SECONDS": 12,
            "UPDATE_HEALTH_TIMEOUT": 240,
            "LOG_LEVEL": "WARNING",
        },
    )
    code = """import deployment_agent as a
import logging
assert a.MAX_AGENT_CONCURRENT_REQUESTS == 4 and a.PORTAINER_REQUEST_TIMEOUT_SECONDS == 12
assert a.HEALTH_TIMEOUT == 240 and logging.getLogger().level == logging.WARNING
assert a._ACTIVE_POLICY.values["UPDATE_ENVIRONMENT"]=="prod"
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "UPDATE_STATE_FILE": str(tmp_path / "status.json"), "UPDATE_ENVIRONMENT": "prod"},
        capture_output=True,
    )
    assert result.returncode == 0


@pytest.mark.parametrize("restart", [False, True])
def test_agent_only_reexecutes_fixed_script_after_explicit_restart(monkeypatch, tmp_path, restart):
    from pathlib import Path
    from unittest.mock import Mock

    import deployment_agent

    server = Mock(restart_requested=restart)
    calls = []
    monkeypatch.setattr(deployment_agent, "TOKEN", "test-token")
    monkeypatch.setattr(deployment_agent, "STATE_FILE", tmp_path / "status.json")
    monkeypatch.setattr(deployment_agent, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(deployment_agent, "wait_for_portainer_startup", lambda _: None)
    monkeypatch.setattr(deployment_agent, "PortainerClient", object)
    monkeypatch.setattr(deployment_agent, "reconcile_interrupted_update", lambda: None)
    monkeypatch.setattr(deployment_agent, "BoundedThreadingHTTPServer", lambda *a, **kw: server)
    monkeypatch.setattr(deployment_agent.os, "execv", lambda *args: calls.append(args))
    deployment_agent.run_agent()
    server.serve_forever.assert_called_once_with()
    if restart:
        server.server_close.assert_called_once_with()
        python = deployment_agent.sys.executable
        assert calls == [(python, [python, str(Path(deployment_agent.__file__).resolve())])]
    else:
        assert calls == []


@pytest.mark.parametrize("revision", [False, 2**63 - 1])
def test_restart_never_writes_invalid_revision(tmp_path, revision):
    policy = store(tmp_path)
    with pytest.raises(ValueError, match="Invalid"):
        policy.record_restart(expected_revision=revision, actor_id=1)
    assert not policy.path.exists()
