import secrets
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from tests.factories import SuperUserFactory

pytestmark = pytest.mark.django_db
URL = "/settings/operator/branding/"


def logo(color="red", size=(800, 400), fmt="PNG"):
    stream = BytesIO()
    Image.new("RGB", size, color).save(stream, fmt)
    return SimpleUploadedFile("logo.png", stream.getvalue(), content_type="image/png")


@pytest.fixture
def operator(client):
    password = secrets.token_urlsafe()
    client.force_login(SuperUserFactory(password=password))
    return {"display_name": "Bungalowfahrt", "current_password": password, "revision": 0}


def test_branding(client, operator):
    assert client.post(URL, {**operator, "logo": logo()}).status_code == 302
    html = client.get("/settings/operator/").content.decode()
    assert "Bungalowfahrt" in html
    assert html.index("Jetzt abgleichen") < html.index("Symbol entfernen")


def test_manifest_and_icon_lifecycle(client, operator):
    from billing.models import InstanceBranding

    paths = [f"{prefix}/manifest.webmanifest" for prefix in ("", "/kiosk", "/central/kiosk")]
    defaults = [client.get(path).json() for path in paths]
    assert [(app["name"], app["short_name"]) for app in defaults] == [
        ("CampTower Verwaltung", "Verwaltung"),
        ("CampTower", "CampTower"),
        ("CampTower Zentralkiosk", "Kiosk"),
    ]
    assert client.post(URL, {**operator, "logo": logo()}).status_code == 302
    names, short_names = set(), set()
    for path, default in zip(paths, defaults, strict=True):
        response = client.get(path)
        assert "no-store" in response["Cache-Control"]
        app = response.json()
        assert app["name"].startswith("Bungalowfahrt")
        names.add(app["name"])
        short_names.add(app["short_name"])
        assert {
            **app,
            "name": default["name"],
            "short_name": default["short_name"],
            "icons": default["icons"],
        } == default
        for entry, size in zip(app["icons"], [192, 512, 512], strict=True):
            asset = client.get(entry["src"])
            assert asset["Content-Type"] == "image/png"
            assert "no-store" in asset["Cache-Control"]
            image = Image.open(BytesIO(asset.content))
            assert image.size == (size, size)
            assert image.getpixel((size // 2, size // 2)) == (255, 0, 0, 255)
            if entry["purpose"] == "maskable":
                assert image.getpixel((0, 0)) == (247, 247, 245, 255)
                assert image.getpixel((100, 256)) == (247, 247, 245, 255)
            else:
                left, top, right, bottom = image.getbbox()
                assert abs(right - left - 2 * (bottom - top)) <= 1 and left > 0 and top > 0
    assert len(names) == len(short_names) == 3
    old = app["icons"][0]["src"]
    for url in ("/favicon.ico", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"):
        assert client.get(url).url == old
    assert client.post(URL, operator).status_code == 409
    assert client.post(URL, {**operator, "revision": 1, "display_name": "<b>Test</b>"}).status_code == 302
    assert client.get("/favicon.ico").url == old
    assert b"&lt;b&gt;Test&lt;/b&gt;" in client.get("/settings/operator/").content
    assert client.post(URL, {**operator, "revision": 2, "logo": logo("blue", fmt="JPEG")}).status_code == 302
    new = client.get("/favicon.ico").url
    assert old != new
    assert client.get(old).url.endswith("camptower-icon-192.png")
    assert client.get(new.replace("192.png", "100.png")).status_code == 404
    assert client.post(new).status_code == 405
    InstanceBranding.objects.update(large=b"")
    assert client.get(new.replace("192.png", "512.png")).url.endswith("camptower-icon-512.png")
    assert client.post(URL, {**operator, "revision": 3, "reset_brand": "yes", "logo": ""}).status_code == 302
    assert [client.get(path).json() for path in paths] == defaults
    assert client.get(new).url.endswith("camptower-icon-192.png")
    assert client.get("/favicon.ico").url.endswith("camptower-logo.svg")


def test_refuse_unsafe_updates(client, operator):
    from django.test import Client

    from billing.models import InstanceBranding
    from tests.factories import UserFactory

    guest = Client()
    assert guest.post(URL, operator).url.startswith("/login/")
    guest.force_login(UserFactory())
    assert guest.post(URL, operator).url.startswith("/login/")
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(client.get("/settings/operator/").wsgi_request.user)
    assert csrf.post(URL, operator).status_code == 403
    assert client.get(URL).status_code == 405
    for data in (
        {"current_password": "bad"},
        {"display_name": "bad\nname"},
        {"display_name": "x" * 41},
        {"logo": "https://example.test/image"},
        {"instance": 2},
        {"logo": [logo(), logo()]},
        {"logo": SimpleUploadedFile("fake.png", b"<svg onload='alert(1)'/>")},
        {"logo": SimpleUploadedFile("huge.png", b"x" * (2 * 1024 * 1024 + 1))},
        {"logo": logo(size=(2050, 2050))},
        {"logo": logo(fmt="GIF")},
        {"logo": SimpleUploadedFile("broken.png", logo().read()[:100])},
    ):
        response = client.post(URL, {**operator, **data})
        assert response.status_code == 200 and response.context["branding_form"].errors
        assert not InstanceBranding.objects.exists()


def test_visible_raster_only_and_no_metadata():
    from django.core.exceptions import ValidationError
    from PIL.PngImagePlugin import PngInfo

    from billing.branding import prepare_logo

    image = Image.new("RGBA", (48, 96))
    output = BytesIO()
    image.save(output, "PNG")
    with pytest.raises(ValidationError):
        prepare_logo(SimpleUploadedFile("transparent.png", output.getvalue()))
    image.paste("blue", (0, 0, 48, 96))
    output = BytesIO()
    image.save(output, "PNG", save_all=True, append_images=[Image.new("RGBA", image.size, "red")])
    with pytest.raises(ValidationError):
        prepare_logo(SimpleUploadedFile("animated.png", output.getvalue()))
    metadata = PngInfo()
    metadata.add_text("Comment", "synthetic-marker")
    output = BytesIO()
    image.save(output, "PNG", pnginfo=metadata)
    for data in prepare_logo(SimpleUploadedFile("portrait.png", output.getvalue())):
        assert b"synthetic-marker" not in data


def test_name_only_preserves_icons_and_escapes_titles(client, operator):
    assert client.post(URL, {**operator, "display_name": 'Test "A" & B'}).status_code == 302
    client.logout()
    html = client.get("/login/").content.decode()
    assert 'content="Test &quot;A&quot; &amp; B Verwaltung"' in html
    assert 'href="/static/billing/camptower-logo.svg"' in html
    assert client.get("/manifest.webmanifest").json()["icons"][0]["src"].endswith("camptower-icon-192.png")
