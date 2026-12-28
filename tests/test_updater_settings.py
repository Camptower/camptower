"""Browser boundary for settings owned by the isolated deployment service."""

import secrets
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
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


def test_updater_insecure_entry_displays_safe_return_without_agent_call(client, operator, api):
    exchange, _ = api
    response = client.get(URL + "?next=https://untrusted.invalid")
    assert response.status_code == 403
    html = response.content.decode()
    assert "sichere Verbindung" in html
    assert f'href="{reverse("camp-list")}"' in html
    assert "untrusted.invalid" not in html
    assert operator[1] not in html
    exchange.assert_not_called()


def test_updater_rejects_files_even_over_https_without_disclosing_the_submission(client, operator, api):
    exchange, _ = api
    upload = SimpleUploadedFile("testdatei.txt", b"internal-test-content")
    response = client.post(URL, {"upload": upload, "current_password": operator[1]}, secure=True)
    assert response.status_code == 403
    html = response.content.decode()
    assert "Zugriff gesperrt" in html
    assert "testdatei.txt" not in html and "internal-test-content" not in html
    assert operator[1] not in html
    exchange.assert_not_called()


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


RESTART = URL + "restart/"


class Capable(dict):
    restart_supported = True


@pytest.mark.parametrize("role", [None, ADMIN_GROUP, EDITOR_GROUP, "inactive"])
def test_restart_denies_direct_access_without_contact(client, role, api):
    if role == "inactive":
        client.force_login(SuperUserFactory(is_active=False))
    elif role:
        user = UserFactory()
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        client.force_login(user)
    for method in (client.get, client.post):
        assert method(RESTART, secure=True).url == f"{reverse('login')}?next={RESTART}"
    api[0].assert_not_called()


def restart_data(client, api, password):
    exchange, state = api
    exchange.return_value = Capable(state)
    assert RESTART.encode() not in client.get(URL, secure=True).content
    state["values"]["UPDATE_HEALTH_TIMEOUT"] = 220
    exchange.return_value = state
    legacy = client.get(URL, secure=True)
    assert RESTART.encode() not in legacy.content and b"manuell" in legacy.content
    exchange.return_value = Capable(state)
    page = client.get(URL, secure=True)
    assert RESTART.encode() in page.content and b"Unterbrechung" in page.content
    return dict(ticket=page.context["restart_ticket"], current_password=password, confirm="on")


def test_restart_requires_post_tls_csrf_confirmation_fresh_reauth_and_exact_input(client, operator, api, caplog):
    actor, password = operator
    exchange, state = api
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(actor)
    assert strict.post(RESTART, {}, secure=True).status_code == 403
    assert client.get(RESTART, secure=True).status_code == 405
    assert client.post(RESTART).status_code == 403
    exchange.assert_not_called()
    data = restart_data(client, api, password)
    for patch_data in (
        dict(confirm="yes"),
        dict(confirm=""),
        dict(current_password="wrong"),
        dict(ticket="invalid"),
        dict(confirm=["on", "on"]),
        dict(service="app"),
        dict(revision=5),
    ):
        response = client.post(RESTART, {**data, **patch_data}, secure=True)
        assert response.status_code == 403 and password.encode() not in response.content
    assert client.post(RESTART + "?service=db", data, secure=True).status_code == 403
    with patch("django.core.signing.time.time", return_value=2**33):
        assert client.post(RESTART, data, secure=True).status_code == 403
    client.force_login(SuperUserFactory(password=password))
    assert client.post(RESTART, data, secure=True).status_code == 403
    assert all(not call.args for call in exchange.call_args_list)
    assert password not in caplog.text


def test_restart_requires_pending_capability_and_exact_acknowledgement(client, operator, api, caplog):
    actor, password = operator
    exchange, state = api
    data = restart_data(client, api, password)
    for invalid in (state, Capable(state, revision=6), Capable(state, effective=state["values"])):
        exchange.return_value = invalid
        assert client.post(RESTART, data, secure=True).status_code == 409
    assert all(not call.args for call in exchange.call_args_list)
    for ack in (
        {"accepted": True, "revision": 7},
        {"accepted": 1, "revision": 6},
        {"accepted": True, "revision": 6.0},
        {"accepted": True, "revision": 6, "secret": password},
        UpdateAgentError(password),
    ):
        exchange.side_effect = [Capable(state), ack]
        response = client.post(RESTART, data, secure=True)
        assert response.status_code == 503 and password.encode() not in response.content
    exchange.side_effect = [Capable(state), UpdateAgentError("busy", public_code="conflict")]
    assert client.post(RESTART, data, secure=True).status_code == 409
    exchange.side_effect = [Capable(state), {"accepted": True, "revision": 6}]
    assert client.post(RESTART, data, secure=True).url == URL
    exchange.assert_called_with({"actor_id": actor.pk, "revision": 5}, restart=True)
    accepted = client.get(URL, secure=True)
    assert accepted.status_code == 200 and b"Neustart angefordert" in accepted.content
    assert RESTART.encode() not in accepted.content
    exchange.side_effect = [Capable(state, revision=6, effective=state["values"])]
    assert b"Aktuelle Konfiguration" in client.get(URL, secure=True).content
    assert password not in caplog.text


def test_restart_transport_checks_capability_and_202(settings):
    from billing.updater_settings import exchange

    settings.UPDATE_AGENT_URL = "http://updater:8090"
    settings.UPDATE_AGENT_TOKEN = secrets.token_urlsafe(32)
    with patch("urllib.request.build_opener") as opener:
        send = opener.return_value.open
        response = send.return_value.__enter__.return_value
        response.read.return_value = b"{}"
        response.headers = {"X-CampTower-Updater-Restart": "1"}
        response.status = 200
        assert exchange().restart_supported
        with pytest.raises(UpdateAgentError):
            exchange({"revision": 5, "actor_id": 1}, restart=True)
        response.status = 202
        exchange({"revision": 5, "actor_id": 1}, restart=True)
        req = send.call_args.args[0]
        assert req.full_url == settings.UPDATE_AGENT_URL + "/settings/restart" and req.get_method() == "POST"
