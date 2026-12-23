"""HTTP contracts for installation limits, including first enrollment."""

import secrets
from io import StringIO

import pytest
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from billing.models import RuntimeLimits
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db

VALUES = {"consent_mib": 1001, "camp_mib": 999, "person_mib": 333, "receipt_count": 3, "pending_count": 2}


@pytest.fixture
def enrollment(settings):
    settings.FIRST_ADMIN_SETUP_TOKEN = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(24)
    return {
        "username": "setup-example",
        "email": "setup@example.test",
        "password1": password,
        "password2": password,
        "setup_token": settings.FIRST_ADMIN_SETUP_TOKEN,
    }


@pytest.fixture
def operator(client):
    password = secrets.token_urlsafe(24)
    user = SuperUserFactory(password=password)
    client.force_login(user)
    return user, {**VALUES, "revision": 0, "current_password": password}


def test_setup_uses_deployment_defaults_without_prompts(client, enrollment, settings):
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 99123
    url = reverse("setup")
    page = client.get(url).content.decode()
    assert "Speicher und Kiosk" not in page
    assert "99123" not in page
    assert all(f'name="{name}"' not in page for name in VALUES)
    assert client.post(url, enrollment).status_code == 302
    limits = RuntimeLimits.objects.get()
    assert (limits.source, limits.actor_id) == ("setup", User.objects.get().pk)
    assert (limits.camp_bytes, limits.person_bytes) == (99123, 64 * 1024**2)
    assert client.get(url).url == reverse("camp-list")
    User.objects.all().delete()
    assert client.get(url).url == reverse("login")
    assert client.get(reverse("login")).status_code == 200
    assert client.post(url, enrollment).url == reverse("login")
    assert not User.objects.exists()


@pytest.mark.parametrize(
    "extra",
    [{"person_bytes": 721}, {"person_mib": 721}, {"person_mib": 0}, {"pending_count": -1}, {"DATABASE_URL": "bad"}],
)
def test_bad_limit_rejects_entire_enrollment(client, enrollment, extra):
    response = client.post(reverse("setup"), {**enrollment, **extra})
    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    assert enrollment["setup_token"] not in response.content.decode()
    assert not User.objects.exists()
    assert not RuntimeLimits.objects.exists()


def test_bad_enrollment_token_never_writes_limits(client, enrollment):
    response = client.post(reverse("setup"), {**enrollment, "setup_token": "invalid"})
    assert response.status_code == 200
    assert not User.objects.exists()
    assert not RuntimeLimits.objects.exists()


@pytest.mark.parametrize("role", [None, ADMIN_GROUP, EDITOR_GROUP])
def test_limits_denied_outside_operator_role(client, role):
    url = reverse("limit-settings")
    if role:
        user = UserFactory()
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        client.force_login(user)
        assert url not in client.get(reverse("camp-list")).content.decode()
    for response in (client.get(url), client.post(url, VALUES)):
        assert response.url == f"{reverse('login')}?next={url}"
    assert not RuntimeLimits.objects.exists()


def test_operator_requires_csrf_password_and_fresh_revision(client, operator, caplog):
    user, payload = operator
    url = reverse("limit-settings")
    assert f'href="{url}"' in client.get(reverse("operator-settings")).content.decode()
    page = client.get(url)
    assert "no-store" in page["Cache-Control"]
    assert 'autocomplete="current-password"' in page.content.decode()
    checked = Client(enforce_csrf_checks=True)
    checked.force_login(user)
    assert checked.post(url, payload).status_code == 403
    wrong = secrets.token_urlsafe(20)
    rejected = client.post(url, {**payload, "current_password": wrong})
    assert rejected.status_code == 200
    assert "current_password" in rejected.context["form"].errors
    assert wrong not in rejected.content.decode()
    assert not RuntimeLimits.objects.exists()
    assert client.post(url, payload).url == url
    first = RuntimeLimits.objects.get()
    assert (first.actor_id, first.source, first.pending_count) == (user.pk, "admin", 2)
    stale = client.post(url, {**payload, "pending_count": 5})
    assert stale.status_code == 409
    assert payload["current_password"] not in stale.content.decode()
    assert RuntimeLimits.objects.count() == 1
    assert client.post(url, {**payload, "revision": first.pk, "pending_count": 4}).url == url
    assert list(RuntimeLimits.objects.order_by("pk").values_list("pending_count", flat=True)) == [2, 4]
    export = StringIO()
    call_command("dumpdata", "billing.RuntimeLimits", stdout=export)
    for secret in (wrong, payload["current_password"]):
        assert secret not in export.getvalue() + caplog.text + client.get(url).content.decode()


@pytest.mark.parametrize(
    "extra",
    [
        {"camp_bytes": 1024},
        {"camp_mib": "nan"},
        {"camp_mib": "0.1"},
        {"camp_mib": "1e9999999"},
        {"consent_mib": 2**63},
        {"person_mib": 0},
        {"pending_count": 2**31},
        {"receipt_count": [1, 2]},
        {"revision": ""},
        {"WEB_PUSH_VAPID_PRIVATE_KEY": "bad"},
        {"file": "../example"},
        {"current_password": ""},
    ],
)
def test_invalid_or_unexpected_limits_do_not_write(client, operator, extra):
    _, payload = operator
    response = client.post(reverse("limit-settings"), {**payload, **extra})
    assert response.status_code == 200
    assert response.context["form"].errors
    assert payload["current_password"] not in response.content.decode()
    assert not RuntimeLimits.objects.exists()


def test_authelia_identity_does_not_replace_reauthentication(client, settings):
    settings.AUTHELIA_SSO_ENABLED = True
    user = SuperUserFactory()
    user.set_unusable_password()
    user.save()
    result = client.post(
        reverse("limit-settings"),
        {**VALUES, "revision": 0, "current_password": "no-local-password"},
        HTTP_REMOTE_EMAIL=user.email,
    )
    assert result.status_code == 200
    assert "current_password" in result.context["form"].errors
    assert not RuntimeLimits.objects.exists()


def test_unrepresentable_environment_default_fails_enrollment_safely(client, enrollment, settings):
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 2**63
    response = client.post(reverse("setup"), enrollment)
    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    assert not User.objects.exists()
    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = 4000
    assert client.post(reverse("setup"), enrollment).status_code == 302


@pytest.mark.parametrize("size", [1, 99123, 2**63 - 1])
def test_odd_byte_values_round_trip_without_rounding(client, operator, settings, size):
    from decimal import Decimal, localcontext

    settings.EXPENSE_RECEIPT_CAMP_QUOTA_BYTES = size
    _, payload = operator
    url = reverse("limit-settings")
    with localcontext() as ctx:
        ctx.prec = 50
        exact = format(Decimal(size) / 1048576, "f")
    assert f'value="{exact}"' in client.get(url).content.decode()
    assert client.post(url, {**payload, "camp_mib": exact.replace(".", ","), "person_mib": "1.5"}).url == url
    saved = RuntimeLimits.objects.get()
    assert (saved.camp_bytes, saved.person_bytes) == (size, 1572864)
    assert f"{exact} MiB" in client.get(url).content.decode()


@pytest.mark.parametrize("role", [None, ADMIN_GROUP, EDITOR_GROUP, "inactive"])
def test_operator_routes_reject_unauthorized_read_and_write(client, role):
    if role == "inactive":
        client.force_login(SuperUserFactory(is_active=False))
    elif role:
        user = UserFactory()
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        client.force_login(user)
    assert reverse("operator-settings") not in client.get(reverse("camp-list")).content.decode()
    for route in (
        "operator-settings",
        "limit-settings",
        "deployment-update",
        "deployment-update-status-json",
        "deployment-update-check",
        "deployment-update-install",
        "deployment-daily-backup-settings",
    ):
        url = reverse(route)
        for method in (client.get, client.post):
            assert method(url).url == f"{reverse('login')}?next={url}"


def test_operator_overview_is_read_only_and_never_returns_credentials(client, operator, settings):
    marker = secrets.token_urlsafe(24)
    settings.UPDATE_AGENT_TOKEN = marker
    settings.WEB_PUSH_VAPID_PRIVATE_KEY = marker
    settings.FIRST_ADMIN_SETUP_TOKEN = marker
    url = reverse("operator-settings")
    menu = client.get(reverse("camp-list")).content.decode()
    assert url in menu and reverse("limit-settings") not in menu
    response = client.get(url)
    html = response.content.decode()
    assert "no-store" in response["Cache-Control"]
    assert marker not in html
    assert "Konfiguration und Integrationen" in html and "Status und Wartung" in html
    assert reverse("deployment-update") in html
    assert "Erweitert" in html and reverse("limit-settings") in html
    assert client.post(url, {"PASSKEY_ENABLED": "1"}).status_code == 405
