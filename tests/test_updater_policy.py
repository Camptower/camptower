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
        server.shutdown()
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
