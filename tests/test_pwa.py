import json
import struct
from pathlib import Path

import pytest
from django.templatetags.static import static
from django.test import SimpleTestCase
from django.urls import reverse

from billing.models import CampFeatureOverride
from billing.pwa_views import PWA_CACHE_VERSION
from billing.views import KIOSK_PARTICIPANT_SESSION_KEY
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory, UserFactory
from tests.kiosk_helpers import authenticate_kiosk_session


@pytest.mark.django_db
def test_root_redirects_to_private_kiosk(kiosk_client):
    response = kiosk_client.get("/")

    assert response.status_code == 302
    assert response["Location"] == reverse("kiosk-home")


@pytest.mark.django_db
def test_central_kiosk_keeps_central_route_prefix(kiosk_client):
    response = kiosk_client.get(reverse("central-kiosk-home"))

    assert response.status_code == 302
    assert response["Location"] == reverse("central-kiosk-login")


def _assert_no_kiosk_autologout(response):
    assert response.context["kiosk_autologout"] is False
    assert b"data-kiosk-countdown-root" not in response.content
    assert b'data-timeout-ms="120000"' not in response.content
    assert b"Abmeldung in" not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("surface", ["admin", "private", "central"])
def test_login_shell_pwa_contract(client, kiosk_client, surface):
    if surface == "admin":
        UserFactory()
        response = client.get(reverse("login"))
    else:
        route = "kiosk-login" if surface == "private" else "central-kiosk-login"
        response = kiosk_client.get(reverse(route))

    assert response.status_code == 200
    if surface in {"admin", "private"}:
        if surface == "admin":
            assert b"login-card" in response.content
            assert b"camptower-logo.svg" in response.content
        assert b"/static/billing/app-v8.css" in response.content
        assert b"viewport-fit=cover" in response.content
        assert b"dialog-scroll-lock.js" in response.content
    if surface == "private":
        assert b"data-pwa-install" in response.content
        assert b"data-pwa-install-dialog" in response.content
        SimpleTestCase().assertContains(
            response,
            f'<link rel="apple-touch-icon" sizes="192x192" href="{static("billing/icons/camptower-icon-192.png")}">',
            count=1,
            html=True,
        )
    if surface == "central":
        assert b"data-pwa-install" not in response.content
        assert b"data-pwa-install-dialog" not in response.content
        _assert_no_kiosk_autologout(response)


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["kiosk", "central-kiosk"])
def test_kiosk_tab_icon_uses_camptower_on_shared_pages(client, kiosk_client, prefix):
    camp = CampFactory(is_active=True)
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    participant = ParticipantFactory(camp=camp)
    login_response = kiosk_client.get(reverse(f"{prefix}-login"))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    assertion = SimpleTestCase()
    icon = f'<link rel="icon" type="image/svg+xml" href="{static("billing/camptower-logo.svg")}">'
    responses = [
        login_response,
        client.get(reverse(f"{prefix}-access")),
        kiosk_client.get(reverse(f"{prefix}-home")),
        kiosk_client.get(reverse(f"{prefix}-shifts")),
        kiosk_client.get(reverse(f"{prefix}-consent")),
        kiosk_client.get(reverse(f"{prefix}-legal-page", kwargs={"page_slug": "impressum"})),
    ]
    camp.kiosk_maintenance_enabled = True
    camp.save(update_fields=["kiosk_maintenance_enabled"])
    for response in responses:
        assertion.assertContains(response, icon, count=1, html=True, msg_prefix=response.wsgi_request.path)
        assert response.content.count(b'rel="icon"') == 1
    maintenance = client.get(reverse(f"{prefix}-login"))
    assertion.assertContains(maintenance, icon, count=1, html=True, status_code=503)


@pytest.mark.django_db
def test_invalid_central_kiosk_login_does_not_start_autologout_timer(kiosk_client):
    response = kiosk_client.post(reverse("central-kiosk-login"), data={})

    assert response.status_code == 200
    _assert_no_kiosk_autologout(response)


@pytest.mark.parametrize("path", ["/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/favicon.ico"])
@pytest.mark.django_db
def test_platform_icon_fallbacks_redirect_to_app_icon(client, path):
    response = client.get(path)

    assert response.status_code == 301
    asset = "billing/camptower-logo.svg" if path == "/favicon.ico" else "billing/icons/camptower-icon-192.png"
    assert response["Location"] == static(asset)


@pytest.mark.django_db
def test_private_kiosk_login_uses_persistent_session_without_autologout(kiosk_client, settings):
    participant = ParticipantFactory(camp=CampFactory(is_active=True))
    participant.pin.set_pin("1234")
    participant.pin.save()
    session = kiosk_client.session
    session["kiosk_mode"] = "central"
    session.set_expiry(120)
    session.save()

    response = kiosk_client.post(
        reverse("kiosk-login"),
        {"participant": f"participant-{participant.pk}", "pin": "1234"},
        follow=True,
    )

    assert response.status_code == 200
    assert response.context["kiosk_mode"] == "private"
    assert response.context["kiosk_autologout"] is False
    assert kiosk_client.session.get_expire_at_browser_close() is False
    assert kiosk_client.session.get_expiry_age() == settings.SESSION_COOKIE_AGE
    assert kiosk_client.session[KIOSK_PARTICIPANT_SESSION_KEY] == participant.pk


@pytest.mark.django_db
def test_central_kiosk_login_enforces_short_autologout(kiosk_client):
    participant = ParticipantFactory(camp=CampFactory(is_active=True))
    participant.pin.set_pin("1234")
    participant.pin.save()

    response = kiosk_client.post(
        reverse("central-kiosk-login"),
        {"participant": f"participant-{participant.pk}", "pin": "1234"},
        follow=True,
    )

    assert response.status_code == 200
    assert response.context["kiosk_mode"] == "central"
    assert response.context["kiosk_autologout"] is True
    assert b"data-kiosk-countdown-root" in response.content
    assert b'data-timeout-ms="120000"' in response.content
    assert reverse("central-kiosk-logout").encode() in response.content
    assert kiosk_client.session.get_expiry_age() == 120


@pytest.mark.django_db
def test_switching_kiosk_modes_clears_participant_session(kiosk_client):
    participant = ParticipantFactory(camp=CampFactory(is_active=True))
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session["kiosk_mode"] = "private"
    session.save()

    response = kiosk_client.get(reverse("central-kiosk-home"))

    assert response.status_code == 302
    assert response["Location"] == reverse("central-kiosk-login")
    assert KIOSK_PARTICIPANT_SESSION_KEY not in kiosk_client.session


@pytest.mark.parametrize(
    ("route_name", "expected_scope", "expected_start", "expected_icon"),
    [
        ("pwa-manifest-admin", "/", "/camps/", "camptower-icon"),
        ("pwa-manifest-kiosk", "/kiosk/", "/kiosk/", "camptower-icon"),
        ("pwa-manifest-central", "/central/kiosk/", "/central/kiosk/", "camptower-icon"),
    ],
)
@pytest.mark.django_db
def test_pwa_manifests_are_surface_specific(client, route_name, expected_scope, expected_start, expected_icon):
    response = client.get(reverse(route_name))

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/manifest+json")
    manifest = json.loads(response.content)
    assert manifest["scope"] == expected_scope
    assert manifest["start_url"] == expected_start
    assert manifest["lang"] == "de-DE"
    assert {icon["sizes"] for icon in manifest["icons"]} >= {"192x192", "512x512"}
    assert next(icon for icon in manifest["icons"] if icon["sizes"] == "192x192")["purpose"] == "any"
    assert all(expected_icon in icon["src"] for icon in manifest["icons"])
    for size in (192, 512):
        assert {icon["src"] for icon in manifest["icons"] if icon["sizes"] == f"{size}x{size}"} == {
            static(f"billing/icons/{expected_icon}-{size}.png")
        }


@pytest.mark.django_db
def test_admin_table_assets_use_the_current_cache_version(client):
    client.force_login(SuperUserFactory())
    response = client.get(reverse("user-list"))
    assert response.status_code == 200
    html = response.content.decode()
    for attribute, asset in (("href", "admin-redesign.css"), ("href", "camp-list.css"), ("src", "table_tools.js")):
        url = static(f"billing/{asset}")
        assert f'{attribute}="{url}?v={PWA_CACHE_VERSION}"' in html


def test_camptower_install_assets_have_expected_dimensions():
    icons_dir = Path(__file__).resolve().parents[1] / "src/static/billing/icons"
    for size in (192, 512):
        png = (icons_dir / f"camptower-icon-{size}.png").read_bytes()
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        assert struct.unpack(">II", png[16:24]) == (size, size)


@pytest.mark.parametrize(
    ("route_name", "expected_scope", "expected_cache_name"),
    [
        ("pwa-worker-admin", "/", "fliegerlager-admin-v109"),
        ("pwa-worker-kiosk", "/kiosk/", "fliegerlager-kiosk-v107"),
        ("pwa-worker-central", "/central/kiosk/", "fliegerlager-central-v106"),
    ],
)
def test_service_workers_have_explicit_scopes(client, route_name, expected_scope, expected_cache_name):
    response = client.get(reverse(route_name))

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/javascript")
    assert response["Service-Worker-Allowed"] == expected_scope
    assert response["Cache-Control"] == "no-cache"
    javascript = response.content.decode().replace("\\u002D", "-")
    assert f'const CACHE_NAME = "{expected_cache_name}";' in javascript
    assert f'icon: "{static("billing/icons/camptower-icon-192.png")}"' in javascript
    assert "kiosk-icon" not in javascript
    assert "/static/billing/app-v8.css" in javascript
    assert "/static/billing/theme.js" in javascript
    assert "/static/billing/admin-redesign.css" in javascript
    assert "/static/billing/dialog-scroll-lock.js" in javascript
    assert "/static/billing/table_tools.js" in javascript
    assert '"/static/billing/app.css"' not in javascript
    assert b"offline" in response.content
    assert b'request.method !== "GET"' in response.content
    assert b'lang: "de-DE"' in response.content


def test_offline_page_contains_no_business_data(client):
    response = client.get(reverse("pwa-offline"))

    assert response.status_code == 200
    assert b"Keine Internetverbindung" in response.content
    assert b"offline-page__card" in response.content
    assert b"billing/theme.js" in response.content
    assert b"logo.jpg" not in response.content
    assert b"participant" not in response.content.lower()


@pytest.mark.parametrize("surface", ["admin", "kiosk", "central"])
def test_offline_card_always_identifies_the_write_stop(client, surface):
    response = client.get(reverse("pwa-offline"), {"surface": surface})
    assert response.status_code == 200
    html = response.content.decode()
    assert "offline-page__status" in html and "Offline · Eingaben gesperrt" in html
    assert "Kein automatischer Versand" in html and "<form" not in html


@pytest.mark.django_db
def test_security_policy_allows_same_origin_manifests_and_workers(kiosk_client):
    response = kiosk_client.get(reverse("kiosk-login"))

    policy = response["Content-Security-Policy"]
    assert "manifest-src 'self'" in policy
    assert "worker-src 'self'" in policy
