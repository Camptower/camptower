import re
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session


def test_app_stylesheets_do_not_transition_all_properties():
    styles = Path(__file__).resolve().parents[1] / "src/static/billing"
    broad_transition = re.compile(r"\btransition(?:-property)?\s*:[^;{}]*\ball\b", re.IGNORECASE)
    for path in styles.rglob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
        assert not broad_transition.search(css), path


@pytest.mark.django_db
def test_price_rule_scroll_regions_are_distinct_and_keyboard_accessible(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    page = client.get(reverse("price-rules-manage", args=[camp.pk]))
    assert page.status_code == 200
    regions = re.findall(r'<div class="admin-table-scroll[^"]*"[^>]*>', page.content.decode())
    for name in ("Getränke", "Abweichende Tagespreise", "Weitere Standardpreise"):
        region = next(tag for tag in regions if f'aria-label="{name}"' in tag)
        assert 'role="region"' in region
        assert 'tabindex="0"' in region


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "central-"])
def test_receipt_hint_and_validation_are_linked_before_javascript(kiosk_client, prefix):
    participant = ParticipantFactory()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    url = reverse(f"{prefix}kiosk-shared-expense-request")
    page = kiosk_client.get(url)
    assert page.status_code == 200
    assert 'aria-describedby="id_receipt_helptext"' in page.content.decode()
    assert 'id="id_receipt_helptext"' in page.content.decode()
    assert "PDF, JPG, PNG oder HEIC" in page.content.decode()
    bad = kiosk_client.post(
        url, {"amount": "5", "description": "Testbeleg", "receipt": SimpleUploadedFile("test.txt", b"test")}
    )
    assert bad.status_code == 200
    html = bad.content.decode()
    field = next(tag for tag in re.findall(r"<input [^>]+>", html) if 'name="receipt"' in tag)
    assert 'aria-invalid="true"' in field
    assert 'aria-describedby="id_receipt_helptext id_receipt_error"' in field
    assert 'id="id_receipt_error"' in html


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "central-"])
def test_only_central_kiosk_has_a_separate_live_warning(kiosk_client, prefix):
    participant = ParticipantFactory()
    session = kiosk_client.session
    authenticate_kiosk_session(session, participant)
    session.save()
    page = kiosk_client.get(reverse(f"{prefix}kiosk-home"))
    assert page.status_code == 200
    html = page.content.decode()
    roots = re.findall(r"<div[^>]*data-kiosk-countdown-root[^>]*>", html)
    warnings = re.findall(r"<span[^>]*data-kiosk-countdown-announcer[^>]*>", html)
    if prefix:
        assert len(roots) == len(warnings) == 1
        assert 'aria-live="off"' in roots[0]
        assert 'aria-live="polite"' in warnings[0]
        assert 'data-timeout-ms="120000"' in roots[0]
    else:
        assert not roots and not warnings
