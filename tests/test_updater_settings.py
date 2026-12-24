"""Browser boundary for settings owned by the isolated deployment service."""

import secrets
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import reverse

from billing.deployment_updates import UpdateAgentError
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db
URL = "/deployment/update/advanced/"


@pytest.fixture
def operator(client):
    password = secrets.token_urlsafe(24)
    actor = SuperUserFactory(password=password)
    client.force_login(actor)
    return actor, password


@pytest.fixture
def api():
    from config.updater_policy import DEFAULTS

    snapshot = dict(revision=5, effective=dict(DEFAULTS), values=dict(DEFAULTS), ceiling="prod", can_rollback=True)
    with patch("billing.updater_settings.exchange", return_value=snapshot) as exchange:
        yield exchange, snapshot


@pytest.mark.parametrize("role", [None, ADMIN_GROUP, EDITOR_GROUP, "inactive"])
def test_updater_rejects_unauthorized_get_post_before_contacting_agent(client, role):
    if role == "inactive":
        client.force_login(SuperUserFactory(is_active=False))
    elif role:
        user = UserFactory()
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        client.force_login(user)
    for method in (client.get, client.post):
        assert method(URL).url == f"{reverse('login')}?next={URL}"


def test_updater_requires_confirmed_secure_reauth_csrf_and_rejects_tampering(client, operator, api):
    user, password = operator
    exchange, state = api
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    assert strict.post(URL, {}, secure=True).status_code == 403
    exchange.assert_not_called()
    valid = dict(revision=5, action="save", current_password=password, confirm="on", **state["values"])
    for invalid in (
        dict(current_password="wrong"),
        dict(confirm=""),
        dict(LOG_LEVEL="DEBUG"),
        dict(UPDATE_ENVIRONMENT="dev"),
        dict(PORTAINER_URL="https://other.test"),
        dict(AGENT_READ_TIMEOUT_SECONDS=0),
        dict(PORTAINER_STARTUP_TIMEOUT_SECONDS=2),
        dict(MAX_AGENT_BODY_BYTES=[120000, 130000]),
        dict(action="install"),
        dict(revision=4),
    ):
        response = client.post(URL, {**valid, **invalid}, secure=True)
        assert response.status_code in (200, 409)
        assert password.encode() not in response.content
    assert client.post(URL, valid).status_code == 403
    assert all(not call.args for call in exchange.call_args_list)


def test_updater_only_sends_changed_allowed_fields_and_shows_pending_after_restart(client, operator, api, caplog):
    user, password = operator
    exchange, state = api
    assert URL not in client.get("/settings/operator/").content.decode()
    page = client.get(URL, secure=True)
    assert b"Neustart" in page.content and "no-store" in page["Cache-Control"]
    assert page.content.count(b'class="setting-help"') == 14
    data = dict(revision=5, current_password=password, confirm="on", **state["values"])
    data["UPDATE_HEALTH_TIMEOUT"] = 200
    for action in ("save", "rollback", "reset"):
        exchange.side_effect = [state, {**state, "revision": 6}]
        response = client.post(URL, {**data, "action": action}, secure=True)
        assert response.url == URL
        exchange.assert_called_with(
            dict(
                action=action,
                revision=5,
                actor_id=user.pk,
                values={"UPDATE_HEALTH_TIMEOUT": 200} if action == "save" else {},
            )
        )
    assert password not in caplog.text
    exchange.side_effect = None
    state["values"]["UPDATE_HEALTH_TIMEOUT"] = 200
    assert "Neustart ausstehend" in client.get(URL, secure=True).content.decode()


def test_invalid_or_unavailable_updater_fails_closed(client, operator, api):
    exchange, state = api
    secret = secrets.token_urlsafe(32)
    for invalid in (
        {"token": secret},
        {**state, "values": {**state["values"], "LOG_LEVEL": secret}},
        {**state, "effective": {}},
        {**state, "revision": True},
    ):
        exchange.return_value = invalid
        response = client.get(URL, secure=True)
        assert response.status_code == 503 and secret.encode() not in response.content
        assert b'name="current_password"' not in response.content
    exchange.side_effect = UpdateAgentError(secret)
    response = client.post(URL, {}, secure=True)
    assert response.status_code == 503 and secret.encode() not in response.content


def test_insecure_page_never_requests_agent_data_or_password(client, operator, api):
    exchange, state = api
    response = client.get(URL)
    assert response.status_code == 403
    assert b'name="current_password"' not in response.content
    exchange.assert_not_called()


def test_confirmation_requires_explicit_checkbox_value(client, operator, api):
    user, password = operator
    exchange, state = api
    data = dict(revision=5, current_password=password, confirm="no", action="reset", **state["values"])
    response = client.post(URL, data, secure=True)
    assert response.status_code == 200
    assert all(not call.args for call in exchange.call_args_list)
