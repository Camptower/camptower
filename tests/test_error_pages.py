from unittest.mock import patch

import pytest
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.base import Message
from django.db import OperationalError
from django.template.loader import render_to_string
from django.test import Client, override_settings
from django.urls import reverse

from billing.models import AccountRecoveryDeliveryRequest, Camp
from tests.factories import SuperUserFactory, UserFactory


@pytest.mark.parametrize("template", ["base.html", "billing/kiosk_base.html"])
def test_messages_use_each_level_once_without_duplicate_live_regions(template):
    levels = (messages.ERROR, messages.WARNING, messages.INFO, messages.SUCCESS)
    html = render_to_string(
        template, {"user": AnonymousUser(), "messages": [Message(level, f"Probe {level}") for level in levels]}
    )
    for level in levels:
        message = Message(level, f"Probe {level}")
        role = "alert" if level == messages.ERROR else "status"
        assert html.count(str(message)) == 1
        section = html.split(f'class="message {message.level_tag}"', 1)[1].split("</section>", 1)[0]
        assert f'role="{role}"' in section
        assert str(message) in section
        assert "aria-live" not in section


@pytest.mark.django_db
@pytest.mark.parametrize("debug", [False, True])
def test_stale_form_shows_safe_reentry_without_echoing_details_or_replaying_post(settings, debug):
    settings.DEBUG = debug
    client = Client(enforce_csrf_checks=True)
    client.force_login(SuperUserFactory())
    response = client.post(
        reverse("camp-create") + "?next=https://untrusted.invalid",
        {"name": "Vertraulicher Inhalt", "year": "2026", "shift_ratio_per_night": "0"},
        HTTP_REFERER="https://untrusted.invalid/",
    )
    assert response.status_code == 403
    assert not Camp.objects.exists()
    html = response.content.decode()
    assert "Formular erneut öffnen" in html
    assert f'href="{reverse("camp-list")}"' in html
    assert 'http-equiv="refresh"' not in html
    for detail in ("untrusted.invalid", "Vertraulicher Inhalt", "CSRF", "DEBUG", "Forbidden", "Referer"):
        assert detail not in html
    assert "no-store" in response["Cache-Control"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "route",
    [
        "account-recovery-confirm",
        "account-email-change-confirm",
        "kiosk-pin-recovery-confirm",
        "central-kiosk-pin-recovery-confirm",
    ],
)
def test_csrf_failure_protects_token_path_before_the_view_runs(route):
    client = Client(enforce_csrf_checks=True)
    response = client.post(reverse(route, args=["nicht-weitergeben"]))
    assert response.status_code == 403
    assert response["Referrer-Policy"] == "strict-origin"
    assert "no-store" in response["Cache-Control"]
    assert b"nicht-weitergeben" not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_stale_pin_request_returns_to_the_corresponding_kiosk_without_queueing(prefix):
    client = Client(enforce_csrf_checks=True)
    response = client.post(reverse(f"{prefix}-pin-recovery-request"))
    assert response.status_code == 403
    html = response.content.decode()
    assert f'href="{reverse(f"{prefix}-login")}"' in html
    assert 'form="kiosk-logout-form"' not in html
    assert not AccountRecoveryDeliveryRequest.objects.exists()


@pytest.mark.django_db
def test_guest_csrf_failure_and_json_request_keep_separate_responses():
    client = Client(enforce_csrf_checks=True)
    url = reverse("account-recovery-request")
    response = client.post(url)
    assert response.status_code == 403
    assert f'href="{reverse("login")}"' in response.content.decode()
    assert b"CSRF" not in response.content
    api = client.post(url, {}, content_type="application/json", headers={"Accept": "application/json"})
    assert api.status_code == 403
    assert api.json() == {"error": "Bitte öffne das Formular erneut."}


def test_healthcheck_reports_ready(client, db):
    response = client.get(reverse("healthcheck"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthcheck_reports_database_failure_without_details(client):
    with patch("config.views.connection.cursor", side_effect=OperationalError("secret database detail")):
        response = client.get(reverse("healthcheck"))

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert b"secret" not in response.content


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
def test_unknown_url_renders_custom_not_found_page(client):
    response = client.get("/diese-url-gibt-es-nicht/")

    assert response.status_code == 404
    assert b"Seite nicht gefunden" in response.content
    assert b"Die angeforderte Adresse existiert nicht" in response.content
    assert b"Using the URLconf defined in" not in response.content
    assert f'href="{reverse("kiosk-home")}"'.encode() in response.content
    assert b">Zum Kiosk<" in response.content
    assert b">Zur \xc3\x9cbersicht<" not in response.content


@override_settings(DEBUG=True, ALLOWED_HOSTS=["testserver"])
def test_unknown_url_renders_custom_not_found_page_in_debug_mode(client):
    response = client.get("/auch-im-debug-modus-unbekannt/")

    assert response.status_code == 404
    assert b"Seite nicht gefunden" in response.content
    assert b"Using the URLconf defined in" not in response.content


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
def test_unknown_url_links_authenticated_users_to_overview(client, db):
    client.force_login(UserFactory())

    response = client.get("/angemeldet-aber-unbekannt/")

    assert response.status_code == 404
    assert f'href="{reverse("camp-list")}"'.encode() in response.content
    assert b">Zur \xc3\x9cbersicht<" in response.content
    assert b">Zum Kiosk<" not in response.content
