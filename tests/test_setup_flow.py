import secrets

import pytest
from django.contrib.auth.models import Group, User
from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse

from billing.models import FirstAdminBootstrapLock
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP, HUEBERS_GROUP
from tests.factories import UserFactory


@pytest.fixture
def setup_token(settings):
    settings.FIRST_ADMIN_SETUP_TOKEN = secrets.token_urlsafe(32)
    return settings.FIRST_ADMIN_SETUP_TOKEN


@pytest.mark.django_db
@pytest.mark.parametrize("configured", ["", "too-short", " " * 40])
def test_browser_setup_closed_without_operator_configuration(client, settings, configured):
    settings.FIRST_ADMIN_SETUP_TOKEN = configured
    assert client.get(reverse("login")).status_code == 200
    assert client.get(reverse("setup")).status_code == 403
    assert client.post(reverse("setup"), {"setup_token": configured}).status_code == 403
    assert not User.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("submitted", ["", "invalid", "ü" * 36])
def test_setup_requires_operator_token_and_never_redisplays_it(client, setup_token, submitted):
    response = client.post(
        reverse("setup"),
        {
            "username": "setup-test",
            "email": "setup@example.test",
            "password1": "strong-test-pass-123",
            "password2": "strong-test-pass-123",
            "setup_token": submitted,
        },
    )
    assert response.status_code == 200
    assert "setup_token" in response.context["form"].errors
    assert setup_token not in response.content.decode()
    assert not User.objects.exists()
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_setup_token_is_never_echoed_and_csrf_is_required(setup_token, client):
    response = client.post(reverse("setup"), {"setup_token": setup_token})
    assert setup_token not in response.content.decode()
    assert Client(enforce_csrf_checks=True).post(reverse("setup"), {"setup_token": setup_token}).status_code == 403
    assert not User.objects.exists()


@pytest.mark.django_db
def test_login_redirects_to_setup_before_first_user(client, setup_token):
    response = client.get(reverse("login"))

    assert response.status_code == 302
    assert response["Location"] == reverse("setup")


@pytest.mark.django_db
def test_setup_creates_first_admin_and_logs_in(client, setup_token):
    response = client.post(
        reverse("setup"),
        {
            "setup_token": setup_token,
            "username": "admin",
            "email": "admin@example.org",
            "password1": "strong-test-pass-123",
            "password2": "strong-test-pass-123",
        },
    )

    user = User.objects.get(username="admin")
    assert response.status_code == 302
    assert response["Location"] == reverse("camp-list")
    assert user.email == "admin@example.org"
    assert user.is_staff is True
    assert user.is_superuser is True
    assert user.groups.filter(name=ADMIN_GROUP).exists()
    assert Group.objects.filter(name=EDITOR_GROUP).exists()
    assert Group.objects.filter(name=HUEBERS_GROUP).exists()

    response = client.get(reverse("camp-list"))
    assert response.status_code == 200


@pytest.mark.django_db
def test_setup_recreates_missing_bootstrap_lock_after_data_reset(client, setup_token):
    FirstAdminBootstrapLock.objects.all().delete()

    response = client.post(
        reverse("setup"),
        {
            "setup_token": setup_token,
            "username": "admin-after-reset",
            "email": "admin-after-reset@example.org",
            "password1": "strong-test-pass-123",
            "password2": "strong-test-pass-123",
        },
    )

    assert response.status_code == 302
    assert response["Location"] == reverse("camp-list")
    assert User.objects.filter(username="admin-after-reset", is_superuser=True).exists()
    assert FirstAdminBootstrapLock.objects.filter(pk=1).exists()


@pytest.mark.django_db
def test_setup_form_escapes_rejected_user_input(client, setup_token):
    response = client.post(
        reverse("setup"),
        {
            "setup_token": setup_token,
            "username": '"><script>alert(1)</script>',
            "email": "not-an-email",
            "password1": "strong-test-pass-123",
            "password2": "different-pass-123",
        },
    )
    content = response.content.decode("utf-8")

    assert response.status_code == 200
    assert '"><script>alert(1)</script>' not in content
    assert "&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;" in content


@pytest.mark.django_db
def test_root_requires_shared_camp_access(client):
    response = client.get("/")

    assert response.status_code == 302
    assert response["Location"] == "/kiosk/access/?next=%2F"


@pytest.mark.django_db
def test_setup_is_disabled_after_user_exists(client):
    UserFactory(username="existing")

    response = client.get(reverse("setup"))

    assert response.status_code == 302
    assert response["Location"] == reverse("login")


@pytest.mark.django_db
def test_first_admin_setup_rechecks_user_table_inside_bootstrap_transaction(client, setup_token, monkeypatch):
    real_exists = User.objects.exists
    injected_competing_user = False

    def exists_with_competing_bootstrap() -> bool:
        nonlocal injected_competing_user
        if not injected_competing_user:
            injected_competing_user = True
            User.objects.create_user(username="competing-admin", password="strong-test-pass-123")
            return False
        return real_exists()

    monkeypatch.setattr(User.objects, "exists", exists_with_competing_bootstrap)
    response = client.post(
        reverse("setup"),
        {
            "setup_token": setup_token,
            "username": "second-admin",
            "email": "second@example.org",
            "password1": "strong-test-pass-123",
            "password2": "strong-test-pass-123",
        },
    )

    assert response.status_code == 200
    assert User.objects.count() == 1
    assert User.objects.filter(username="second-admin").exists() is False


def test_app_stylesheet_is_discoverable_by_staticfiles():
    assert finders.find("billing/app-v8.css")
