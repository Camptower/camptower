"""Authenticated, revisioned updater policy storage contracts."""

import http.client
import json
import threading

import pytest
from src.config import updater_policy


@pytest.fixture
def agent(monkeypatch, tmp_path):
    import deployment_agent

    monkeypatch.setattr(deployment_agent, "TOKEN", "test-token")
    monkeypatch.setattr(deployment_agent, "update_lock", threading.Lock())
    monkeypatch.setattr(deployment_agent, "backup_lock", threading.Lock())
    monkeypatch.setattr(deployment_agent, "STATE_FILE", tmp_path / "status.json")
    store = updater_policy.UpdaterPolicyStore(
        tmp_path / "operator-settings.json", baseline=dict(updater_policy.DEFAULTS), ceiling="prod"
    )
    monkeypatch.setattr(deployment_agent, "_POLICY_STORE", store)
    monkeypatch.setattr(deployment_agent, "_ACTIVE_POLICY", store.snapshot())
    server = deployment_agent.BoundedThreadingHTTPServer(
        ("127.0.0.1", 0), deployment_agent.RequestHandler, max_concurrent_requests=2
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        type(server).shutdown(server)
        server.server_close()
        thread.join(timeout=2)


def request(server, method, path, *, payload=None, token="test-token"):
    connection = http.client.HTTPConnection(*server.server_address, timeout=2)
    headers = {"Authorization": f"Bearer {token}"}
    body = None
    if payload is not None:
        body = json.dumps(payload)
        headers["Content-Type"] = "application/json"
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    result = response.status, json.loads(response.read() or b"{}")
    connection.close()
    return result


def test_policy_validates_typed_allowlisted_overrides():
    baseline = dict(updater_policy.DEFAULTS)
    assert updater_policy.validate_overrides({"LOG_LEVEL": "WARNING"}, baseline)["LOG_LEVEL"] == "WARNING"
    for invalid in ({"PORTAINER_URL": "https://bad.test"}, {"LOG_LEVEL": "DEBUG"}, {"MAX_AGENT_BODY_BYTES": True}):
        with pytest.raises(ValueError):
            updater_policy.validate_overrides(invalid, baseline)


def test_policy_cross_validates_backoffs_and_channel_ceiling():
    baseline = dict(updater_policy.DEFAULTS)
    with pytest.raises(ValueError):
        updater_policy.validate_overrides({"PORTAINER_STARTUP_MAX_BACKOFF_SECONDS": 31}, baseline)
    with pytest.raises(ValueError):
        updater_policy.validate_overrides({"UPDATE_ENVIRONMENT": "dev"}, {**baseline, "UPDATE_ENVIRONMENT": "prod"})


def test_storage_save_is_revisioned_resettable_and_rollbackable(tmp_path, monkeypatch):
    store = updater_policy.UpdaterPolicyStore(
        tmp_path / "operator-settings.json", baseline=dict(updater_policy.DEFAULTS), ceiling="dev"
    )
    saved = store.save(expected_revision=0, actor_id=3, overrides={"LOG_LEVEL": "ERROR"})
    assert saved.revision == 1 and saved.values["LOG_LEVEL"] == "ERROR"
    with pytest.raises(updater_policy.StaleRevision):
        store.save(expected_revision=0, actor_id=3, overrides={})
    reset = store.reset(expected_revision=1, actor_id=3)
    assert reset.values["LOG_LEVEL"] == updater_policy.DEFAULTS["LOG_LEVEL"]
    rolled_back = store.rollback(expected_revision=2, actor_id=3)
    assert rolled_back.values["LOG_LEVEL"] == "ERROR"


def test_broken_storage_fails_closed(tmp_path):
    path = tmp_path / "operator-settings.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(updater_policy.PolicyStorageError):
        updater_policy.UpdaterPolicyStore(path, baseline=dict(updater_policy.DEFAULTS), ceiling="prod").snapshot()


def test_settings_http_auth_save_stale_and_restart(agent):
    import deployment_agent

    assert request(agent, "GET", "/settings", token="wrong")[0] == 401
    status, before = request(agent, "GET", "/settings")
    assert status == 200 and before["revision"] == 0
    post = {"revision": 0, "actor_id": 5, "action": "save", "values": {"LOG_LEVEL": "WARNING"}}
    status, saved = request(agent, "POST", "/settings", payload=post)
    assert status == 200 and saved["values"]["LOG_LEVEL"] == "WARNING"
    assert saved["effective"]["LOG_LEVEL"] == "INFO"
    assert request(agent, "POST", "/settings", payload=post)[0] == 409
    restarted = updater_policy.UpdaterPolicyStore(
        deployment_agent._POLICY_STORE.path, baseline=dict(updater_policy.DEFAULTS), ceiling="prod"
    ).snapshot()
    assert restarted.values["LOG_LEVEL"] == "WARNING"


def test_settings_http_rejects_unknown_payload_and_reset(agent):
    bad = {"revision": 0, "actor_id": 2, "action": "save", "values": {"PORTAINER_URL": "x"}}
    assert request(agent, "POST", "/settings", payload=bad)[0] == 400
    reset = {"revision": 0, "actor_id": 2, "action": "reset", "values": {}}
    status, result = request(agent, "POST", "/settings", payload=reset)
    assert status == 200 and result["revision"] == 1


def test_restart_requires_exact_authenticated_revision_and_pending_changes(agent):
    assert request(agent, "POST", "/settings/restart", token="bad", payload={})[0] == 401
    assert request(agent, "POST", "/settings/restart?x=1", payload={})[0] == 400
    for body in (
        {"revision": 0, "actor_id": 2, "extra": 1},
        {"revision": 0, "actor_id": 0},
        {"revision": True, "actor_id": 2},
        {"revision": 0, "actor_id": 2, "values": {"path": "/tmp"}},
    ):
        assert request(agent, "POST", "/settings/restart", payload=body)[0] == 400
    assert request(agent, "POST", "/settings/restart", payload={"revision": 0, "actor_id": 2})[0] == 409


def test_restart_is_synthetic_only_and_returns_accepted(agent, monkeypatch):
    import deployment_agent

    shutdown = threading.Event()
    monkeypatch.setattr(agent, "shutdown", shutdown.set)
    monkeypatch.setattr(deployment_agent.os, "execv", lambda *args: None)
    save = {"revision": 0, "actor_id": 4, "action": "save", "values": {"UPDATE_HEALTH_TIMEOUT": 220}}
    assert request(agent, "POST", "/settings", payload=save)[0] == 200
    status, response = request(agent, "POST", "/settings/restart", payload={"revision": 1, "actor_id": 4})
    assert status == 202
    assert response == {"accepted": True, "revision": 2}
    assert shutdown.wait(2) and agent.restart_requested
    assert deployment_agent.update_lock.locked() and deployment_agent.backup_lock.locked()
    assert request(agent, "POST", "/settings/restart", payload={"revision": 2, "actor_id": 4})[0] == 409
    assert request(agent, "POST", "/settings", payload={**save, "revision": 2})[0] == 409
    monkeypatch.delattr(agent, "shutdown")
    snapshot = deployment_agent._POLICY_STORE.snapshot()
    assert snapshot.revision == 2 and snapshot.values["UPDATE_HEALTH_TIMEOUT"] == 220
    document = json.loads(deployment_agent._POLICY_STORE.path.read_text())
    assert document["audit"][-1]["action"] == "restart"
    assert document["audit"][-1]["changed"] == []
    assert snapshot.can_rollback
    restored = deployment_agent._POLICY_STORE.rollback(expected_revision=2, actor_id=4)
    assert restored.values["UPDATE_HEALTH_TIMEOUT"] == 180


@pytest.mark.parametrize("busy_lock", ["update_lock", "backup_lock"])
def test_restart_refuses_busy_update_or_backup_lock(agent, monkeypatch, busy_lock):
    import deployment_agent

    save = {"revision": 0, "actor_id": 4, "action": "save", "values": {"UPDATE_HEALTH_TIMEOUT": 220}}
    assert request(agent, "POST", "/settings", payload=save)[0] == 200
    lock = getattr(deployment_agent, busy_lock)
    lock.acquire()
    try:
        status, _ = request(agent, "POST", "/settings/restart", payload={"revision": 1, "actor_id": 5})
        assert status == 409
    finally:
        lock.release()


@pytest.mark.parametrize("phase", ["installing", "rollback", "recovery_required"])
def test_restart_refuses_recovery_state(agent, monkeypatch, phase):
    import deployment_agent

    save = {"revision": 0, "actor_id": 4, "action": "save", "values": {"UPDATE_HEALTH_TIMEOUT": 220}}
    assert request(agent, "POST", "/settings", payload=save)[0] == 200
    monkeypatch.setattr(deployment_agent, "load_state", lambda: {"phase": phase})
    status, _ = request(agent, "POST", "/settings/restart", payload={"revision": 1, "actor_id": 5})
    assert status == 409
