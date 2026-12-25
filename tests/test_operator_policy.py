"""Operator-facing policy contracts including worker consumers and HTTPS binding."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from billing.models import AccountRecoveryDeliveryRequest, EmailBatch, EmailDelivery
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from config.webpush_keys import generate_webpush_keys
from tests.factories import CampFactory, SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db
HUB = "/settings/operator/"
TLS = {"secure": True, "HTTP_HOST": "camp.example.test"}
PASS = {"enabled": "on", "rp_name": "CampTower Test"}
PUSH = {"enabled": "on", "subject": "mailto:ops@example.test", "interval": 45}
KEEP = {"email_days": 120, "recovery_hours": 48}


@pytest.fixture
def actor(client):
    password = secrets.token_urlsafe(24)
    user = SuperUserFactory(password=password)
    client.force_login(user)
    return {"revision": 0, "current_password": password}


@pytest.fixture
def tls(settings):
    settings.ALLOWED_HOSTS = ["camp.example.test", "testserver"]
    settings.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://camp.example.test"
    settings.HTTPS_ENABLED = settings.CSRF_COOKIE_SECURE = settings.SESSION_COOKIE_SECURE = True
    settings.PASSKEY_RP_ID = settings.PASSKEY_ORIGIN = ""
    settings.WEB_PUSH_ALLOWED_ORIGINS = ("https://push.example.test",)
    keys = generate_webpush_keys()
    settings.WEB_PUSH_VAPID_PRIVATE_KEY = keys.private_key
    settings.WEB_PUSH_VAPID_PUBLIC_KEY = keys.public_key
    return settings


@pytest.mark.parametrize("role", [None, ADMIN_GROUP, EDITOR_GROUP, "inactive"])
def test_operator_mutations_are_server_protected(client, role):
    if role == "inactive":
        client.force_login(SuperUserFactory(is_active=False))
    elif role:
        user = UserFactory()
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        client.force_login(user)
    for section in ("passkeys", "push", "retention", "backup"):
        url = HUB + section + "/"
        for method in (client.get, client.post):
            assert method(url).url == f"{reverse('login')}?next={url}"


def test_all_sections_recheck_credentials_csrf_and_do_not_accept_secret_names(client, actor, caplog):
    from billing.models import OperatorPolicy

    checked = Client(enforce_csrf_checks=True)
    checked.force_login(User.objects.get())
    assert client.post(HUB + "other/", actor).status_code == 404
    for section, values in [
        ("passkeys", dict(PASS, enabled="off")),
        ("push", dict(PUSH, enabled="off")),
        ("retention", KEEP),
        ("backup", {"interval": 90}),
    ]:
        url = HUB + section + "/"
        payload = {**actor, **values}
        assert client.get(url).status_code == 405
        assert checked.post(url, payload).status_code == 403
        for extra in [
            {"current_password": "bad"},
            {"revision": [0, 0]},
            {"VAPID_PRIVATE_KEY": actor["current_password"]},
            {"path": "/tmp/x"},
        ]:
            response = client.post(url, {**payload, **extra})
            assert response.status_code == 200
            assert actor["current_password"] not in response.content.decode() + caplog.text
    assert not OperatorPolicy.objects.exists()


def test_activation_requires_exact_secure_origin_and_stable_rp(client, actor, tls):
    from billing.models import OperatorPolicy

    url = HUB + "passkeys/"
    data = {**actor, **PASS}
    assert client.post(url, data).status_code == 200
    assert client.post(url, data, secure=True).status_code == 200
    tls.PASSKEY_RP_ID = "example.test"
    assert client.post(url, data, **TLS).status_code == 200
    assert not OperatorPolicy.objects.exists()
    tls.PASSKEY_RP_ID = ""
    assert client.post(url, data, **TLS).url == HUB
    row = OperatorPolicy.objects.get()
    options = reverse("passkey-registration-options")
    res = client.post(options, **TLS)
    assert res.status_code == 200
    assert res.json()["rp"] == {"id": "camp.example.test", "name": "CampTower Test"}
    tls.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://other.example.test"
    assert client.post(options, **TLS).status_code == 404
    tls.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://camp.example.test"
    assert client.post(url, {**data, "enabled": "off", "revision": row.pk}, **TLS).url == HUB
    assert client.post(options, **TLS).status_code == 404


def test_push_requires_external_pair_and_origins_and_stops_on_drift(client, actor, tls, caplog):
    from billing.models import OperatorPolicy
    from billing.operator_policy import push_policy

    url = HUB + "push/"
    data = {**actor, **PUSH}
    private = tls.WEB_PUSH_VAPID_PRIVATE_KEY
    assert client.post(url, data).status_code == 200
    for key, value in [
        ("WEB_PUSH_ALLOWED_ORIGINS", ()),
        ("WEB_PUSH_ALLOWED_ORIGINS", ("https://*.test",)),
        ("WEB_PUSH_VAPID_PRIVATE_KEY", ""),
        ("WEB_PUSH_VAPID_PRIVATE_KEY", generate_webpush_keys().private_key),
    ]:
        old = getattr(tls, key)
        setattr(tls, key, value)
        assert client.post(url, data, **TLS).status_code == 200
        setattr(tls, key, old)
    assert not OperatorPolicy.objects.exists()
    assert client.post(url, data, **TLS).url == HUB
    assert push_policy().enabled and push_policy().subject == PUSH["subject"]
    assert push_policy().interval == 45
    assert client.post(url, data, **TLS).status_code == 409
    tls.WEB_PUSH_ENABLED = True
    tls.WEB_PUSH_VAPID_PRIVATE_KEY = ""
    assert not push_policy().enabled
    pair = generate_webpush_keys()
    tls.WEB_PUSH_VAPID_PRIVATE_KEY, tls.WEB_PUSH_VAPID_PUBLIC_KEY = pair.private_key, pair.public_key
    assert not push_policy().enabled
    output = StringIO()
    call_command("dumpdata", "billing.OperatorPolicy", stdout=output)
    for secret in (private, pair.private_key, actor["current_password"]):
        assert secret not in output.getvalue() + caplog.text + client.get(HUB, **TLS).content.decode()


@pytest.mark.parametrize(
    ("section", "data"),
    [
        ("passkeys", dict(PASS, enabled="true")),
        ("passkeys", dict(PASS, rp_name="Ops\nBad")),
        ("push", dict(PUSH, interval=1)),
        ("push", dict(PUSH, subject="https://other.test")),
        ("push", dict(PUSH, subject="mailto:a@x.test?bcc=a@y.test")),
        ("push", dict(PUSH, subject="mailto:a@x.test\r\nBcc:x")),
        ("retention", dict(KEEP, email_days=1)),
        ("retention", dict(KEEP, recovery_hours=999)),
        ("backup", {"interval": -1}),
        ("backup", {"interval": 99999}),
    ],
)
def test_policy_rejects_bad_input(client, actor, tls, section, data):
    from billing.models import OperatorPolicy

    assert client.post(HUB + section + "/", {**actor, **data}, **TLS).status_code == 200
    assert not OperatorPolicy.objects.exists()


def test_retention_shortening_needs_bound_preview_and_workers_use_saved_values(client, actor, settings):
    from billing.models import OperatorPolicy
    from billing.operator_policy import retention_policy
    from billing.recovery_tokens import cleanup_account_recovery_artifacts
    from billing.retention import cleanup_email_deliveries, cleanup_sensitive_records

    settings.EMAIL_DELIVERY_RETENTION_DAYS = 100
    settings.ACCOUNT_RECOVERY_REQUEST_TTL_HOURS = 72
    assert retention_policy().email_days == 100
    assert reverse("email-settings") in client.get(HUB).content.decode()
    assert not OperatorPolicy.objects.exists()
    batch = EmailBatch.objects.create(camp=CampFactory(), kind=EmailBatch.Kind.INFORMATION, subject="Test", body="Body")
    delivery = EmailDelivery.objects.create(
        batch=batch,
        recipient_email="test@example.test",
        dedupe_key="test",
        status=EmailDelivery.Status.SENT,
        sent_at=timezone.now() - timedelta(days=60),
    )
    req = AccountRecoveryDeliveryRequest.objects.create(identifier="synthetic", status="failed")
    AccountRecoveryDeliveryRequest.objects.update(created_at=timezone.now() - timedelta(hours=50))
    url = HUB + "retention/"
    data = {**actor, "email_days": 30, "recovery_hours": 48}
    response = client.post(url, data)
    assert response.status_code == 200
    token = response.context["preview_token"]
    assert token and "unwiderruflich" in response.content.decode()
    assert client.post(url, {**data, "preview": token, "confirm": "on", "email_days": 15}).status_code == 200
    assert not OperatorPolicy.objects.exists()
    assert client.post(url, {**data, "preview": token, "confirm": "on"}).url == HUB
    settings.EMAIL_DELIVERY_RETENTION_DAYS = 365
    assert retention_policy().email_days == 30
    assert EmailDelivery.objects.filter(pk=delivery.pk).exists()
    assert AccountRecoveryDeliveryRequest.objects.filter(pk=req.pk).exists()
    result = cleanup_sensitive_records(dry_run=True)
    assert result.deleted_email_deliveries == result.deleted_recovery_requests == 1
    assert cleanup_email_deliveries(dry_run=True, retention_days=90).deleted_deliveries == 0
    assert cleanup_email_deliveries().deleted_deliveries == 1
    assert cleanup_account_recovery_artifacts() == 1
    assert client.post(url, data).status_code == 409


def test_backup_worker_reloads_between_passes_and_cli_override_wins(client, actor):
    from billing.management.commands import run_daily_settlement_backup as worker

    url = HUB + "backup/"
    assert client.post(url, {**actor, "interval": 90}).url == HUB
    with (
        patch.object(worker, "run_due_daily_settlement_backup", return_value=None),
        patch.object(worker.time, "sleep", side_effect=InterruptedError) as sleep,
    ):
        for options, expected in [({}, 90), ({"interval": 77}, 77)]:
            with pytest.raises(InterruptedError):
                call_command("run_daily_settlement_backup", loop=True, **options)
            sleep.assert_called_with(expected)


@pytest.mark.django_db(transaction=True)
def test_postgres_concurrent_policy_writes_only_one_winner():
    if connection.vendor != "postgresql":
        pytest.skip("row locking requires PostgreSQL")
    from billing.models import OperatorPolicy

    barrier = Barrier(2)
    password = secrets.token_urlsafe(24)
    clients = []
    for _ in range(2):
        session = Client()
        session.force_login(SuperUserFactory(password=password))
        clients.append(session)

    def write(session):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return session.post(HUB + "backup/", dict(interval=120, current_password=password, revision=0)).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(write, clients)) == [302, 409]
    assert OperatorPolicy.objects.count() == 1


def test_repair_invalid_restored_policy_without_cleanup(client, actor):
    from django.core.exceptions import ImproperlyConfigured

    from billing.models import OperatorPolicy
    from billing.operator_policy import retention_policy

    bad = OperatorPolicy.objects.create(section="retention", actor_id=1, email_days=None, recovery_hours=1)
    with pytest.raises(ImproperlyConfigured):
        retention_policy()
    data = {**actor, **KEEP, "revision": bad.pk}
    url = HUB + "retention/"
    preview = client.post(url, data)
    assert preview.status_code == 200
    token = preview.context["preview_token"]
    assert token
    assert client.post(url, {**data, "confirm": "on", "preview": token}).url == HUB
    assert retention_policy().email_days == 120


def test_disabling_legacy_passkeys_preserves_original_identity(client, actor, tls):
    from billing.models import OperatorPolicy

    tls.PASSKEY_ENABLED = True
    tls.PASSKEY_RP_ID = "camp.example.test"
    tls.PASSKEY_ORIGIN = "https://camp.example.test"
    url = HUB + "passkeys/"
    assert client.post(url, {**actor, **PASS, "enabled": "off"}, **TLS).url == HUB
    row = OperatorPolicy.objects.get()
    tls.PASSKEY_RP_ID = "other.example.test"
    tls.PASSKEY_ORIGIN = tls.ACCOUNT_RECOVERY_PUBLIC_ORIGIN = "https://other.example.test"
    tls.ALLOWED_HOSTS = ["other.example.test"]
    assert (
        client.post(url, {**actor, **PASS, "revision": row.pk}, secure=True, HTTP_HOST="other.example.test").status_code
        == 200
    )
    assert OperatorPolicy.objects.count() == 1


def test_push_contact_and_interval_validated_on_restore(tls):
    from billing.models import OperatorPolicy
    from billing.operator_policy import push_binding, push_policy

    OperatorPolicy.objects.create(
        section="push",
        actor_id=1,
        enabled=True,
        binding=push_binding(),
        interval=1,
        subject="mailto:ops@example.test?bcc=x",
    )
    assert not push_policy().enabled
    assert push_policy().interval == 60


def test_legacy_secret_like_subject_is_not_reflected(client, actor, settings):
    settings.WEB_PUSH_VAPID_SUBJECT = "mailto:ops@example.test?token=private-data-marker"
    assert "private-data-marker" not in client.get(HUB).content.decode()


def test_operator_help_is_collapsible_and_specific_to_each_control(client, actor):
    html = client.get(HUB).content.decode()
    assert html.count('class="setting-help"') == 9
    assert "E-Mail und Push" in html and "Standardwert" in html
    assert "180 Sekunden" not in html
    limits = client.get(reverse("limit-settings")).content.decode()
    assert limits.count('class="setting-help"') == 5
    assert "512 MiB" in limits and "64 MiB" in limits


def test_operator_may_only_narrow_external_push_destinations(client, actor, tls):
    from billing.models import OperatorPolicy
    from billing.operator_policy import push_policy
    from billing.push_endpoints import is_allowed_push_endpoint

    tls.WEB_PUSH_ALLOWED_ORIGINS = ("https://first.example.test", "https://second.example.test")
    url = HUB + "push/"
    data = {**actor, **PUSH}
    for untrusted in ("https://third.example.test", "https://first.example.test/path", "http://first.example.test"):
        assert client.post(url, {**data, "provider": untrusted}, **TLS).status_code == 200
    assert not OperatorPolicy.objects.exists()
    assert client.post(url, {**data, "provider": "https://first.example.test"}, **TLS).url == HUB
    assert push_policy().enabled
    assert is_allowed_push_endpoint("https://first.example.test/send/1")
    assert not is_allowed_push_endpoint("https://second.example.test/send/2")
    assert not is_allowed_push_endpoint("https://third.example.test/send/3")
    tls.WEB_PUSH_ALLOWED_ORIGINS = ("https://second.example.test",)
    assert not push_policy().enabled
    assert not is_allowed_push_endpoint("https://first.example.test/send/1")
    assert not is_allowed_push_endpoint("https://second.example.test/send/2")
    assert "Gesperrt" in client.get(HUB, **TLS).content.decode()
