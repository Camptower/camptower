"""Product labels must not replace event names or change existing download contracts."""

from io import BytesIO
from pathlib import Path

import pytest
from django.urls import reverse
from openpyxl import load_workbook
from pypdf import PdfReader

from billing.models import CampKioskAccess, InstanceBranding, LegalPageContent
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory


@pytest.mark.django_db
@pytest.mark.parametrize("custom_name", ["", "Sommer & See"])
def test_tab_titles_use_the_task_and_one_escaped_instance_name(client, custom_name):
    client.force_login(SuperUserFactory())
    camp = CampFactory(is_active=True)
    access = CampKioskAccess(camp=camp)
    access.set_pin("246810")
    access.save()
    person = ParticipantFactory(camp=camp)
    if custom_name:
        InstanceBranding.objects.create(pk=1, display_name=custom_name)
    brand = "Sommer &amp; See" if custom_name else "CampTower"
    overview = reverse("camp-detail", args=[camp.pk])
    for url, task in (
        (overview, f"Übersicht · {camp.name}"),
        (overview + "?bereich=teilnehmende", "Teilnehmerverwaltung"),
        (reverse("participant-detail", args=[person.pk]), "Teilnehmerdetails"),
        (reverse("camp-meal-overview", args=[camp.pk]), "Essensübersicht"),
        (reverse("price-rules-manage", args=[camp.pk]), "Preisregeln"),
        (reverse("camp-finance-details", args=[camp.pk]), "Abrechnungsläufe und Kostenstellen"),
        (reverse("own-profile"), "Profileinstellungen"),
        (reverse("kiosk-access"), "Lagerzugang"),
        (reverse("central-kiosk-access"), "Lagerzugang"),
    ):
        response = client.get(url)
        assert response.status_code == 200, url
        assert f"<title>{task} | {brand}</title>" in response.content.decode(), url
    client.logout()
    assert f"<title>Anmelden | {brand}</title>" in client.get(reverse("login")).content.decode()
    technical = client.get(reverse("admin:login")).content.decode()
    assert f"<title>Anmelden | {brand} · Administration</title>" in technical
    assert f"{brand} · Administration</a>" in technical


@pytest.mark.django_db
def test_visible_exports_preserve_event_and_direct_download(client):
    client.force_login(SuperUserFactory())
    camp = CampFactory(name="Fliegerlager Süd", year=2026)
    participant = ParticipantFactory(camp=camp)
    InstanceBranding.objects.create(pk=1, display_name="Sommer & See")
    path = reverse("export-workbook", args=[camp.pk])
    page = client.get(reverse("camp-downloads", args=[camp.pk]))
    link = f"{path}?filename=camptower"
    assert f'href="{link}"' in page.content.decode()
    download = client.get(link)
    assert download["Content-Disposition"] == 'attachment; filename="camptower-2026.xlsx"'
    book = load_workbook(BytesIO(download.content))
    assert book.properties.title == "Sommer & See · Fliegerlager Süd 2026"
    for url in (path, f"{path}?filename=evil.exe"):
        legacy = client.get(url)
        assert legacy["Content-Disposition"] == 'attachment; filename="fliegerlager-2026.xlsx"'
        original = load_workbook(BytesIO(legacy.content))
        assert original.properties.title is None
        assert original.sheetnames == book.sheetnames
        for sheet in original:
            assert list(sheet.values) == list(book[sheet.title].values)

    response = client.get(reverse("export-participant-pdf", args=[participant.pk]))
    text = PdfReader(BytesIO(response.content)).pages[0].extract_text()
    assert "Fliegerlager Süd 2026" in text
    assert "Erstellt mit CampTower" in text
    assert "Wesel" not in text
    assert "Luftsportfreunde" not in text


@pytest.mark.django_db
def test_examples_leave_existing_text_alone(client):
    client.force_login(SuperUserFactory())
    text = "Historischer Hinweis zur Fliegerlager-App"
    LegalPageContent.objects.create(pk=1, imprint_text=text)
    settings = client.get(reverse("legal-page-settings")).content.decode()
    assert "CampTower ist eine webbasierte Anwendung" in settings
    assert "dieser Installation von CampTower" in settings
    assert text in client.get(reverse("legal-page", args=["impressum"])).content.decode()
    assert LegalPageContent.load().imprint_text == text


@pytest.mark.parametrize(
    "icon,title", [("admin", "CampTower Verwaltung"), ("central", "CampTower Zentralkiosk"), ("kiosk", "CampTower")]
)
def test_public_icon_labels(icon, title):
    svg = Path(__file__).parents[1] / "src/static/billing/icons" / f"{icon}-icon.svg"
    assert f'<title id="title">{title}</title>' in svg.read_text()


@pytest.mark.parametrize("surface", ["admin", "kiosk", "central"])
def test_push_fallback_keeps_explicit_titles(client, surface):
    script = client.get(reverse(f"pwa-worker-{surface}")).content.decode()
    assert 'showNotification(data.title || "CampTower",' in script


@pytest.mark.django_db
def test_download_title_handles_historical_control_characters(client):
    client.force_login(SuperUserFactory())
    camp = CampFactory(name="Fliegerlager\x0b Süd", year=2026)
    response = client.get(reverse("export-workbook", args=[camp.pk]), {"filename": "camptower"})
    assert load_workbook(BytesIO(response.content)).properties.title == "CampTower · Fliegerlager Süd 2026"
