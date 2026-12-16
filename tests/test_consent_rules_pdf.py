from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction
from django.urls import reverse
from reportlab.pdfgen.canvas import Canvas

from billing.consent_admin import MAX_PDF_BYTES, RuleVersionForm
from billing.models import CampConsentDefinitionVersion, CampFeatureOverride
from tests.factories import ParticipantFactory, SuperUserFactory
from tests.kiosk_helpers import authenticate_kiosk_session

pytestmark = pytest.mark.django_db


def pdf():
    output = BytesIO()
    canvas = Canvas(output)
    canvas.drawString(40, 100, "Synthetische Lagerregeln")
    canvas.save()
    return output.getvalue()


@pytest.mark.parametrize("route", ["kiosk-consent-pdf", "central-kiosk-consent-pdf"])
def test_pdf_draft_publication_download_and_immutability(client, kiosk_client, route):
    person = ParticipantFactory()
    client.force_login(SuperUserFactory())
    url = reverse("consent-rules-manage", args=[person.camp_id])
    data = pdf()
    assert (
        client.post(
            url, {"title": "Regeln", "pdf": SimpleUploadedFile("rules.pdf", data, "application/pdf")}
        ).status_code
        == 302
    )
    draft = CampConsentDefinitionVersion.objects.get()
    assert bytes(draft.pdf_data) == data
    assert draft.status == "draft"
    assert client.get(url).status_code == 200
    session = kiosk_client.session
    authenticate_kiosk_session(session, person)
    session.save()
    CampFeatureOverride.objects.create(camp=person.camp, feature_id="consent", enabled=True)
    download = reverse(route, args=[draft.pk])
    assert kiosk_client.get(download).status_code == 404
    assert client.post(url, {"action": "publish", "version": draft.pk}).status_code == 302
    response = kiosk_client.get(download)
    assert response.status_code == 200
    assert response.content == data
    assert "no-store" in response["Cache-Control"]
    assert response["Content-Disposition"].startswith("attachment")
    with transaction.atomic(), pytest.raises(DatabaseError):
        CampConsentDefinitionVersion._base_manager.filter(pk=draft.pk).update(pdf_data=b"changed")
    client.logout()
    assert client.get(reverse("consent-rules-pdf", args=[draft.pk])).status_code == 403
    assert client.post(url, {"title": "Unauthorised"}).status_code == 302


@pytest.mark.parametrize(
    "name,data", [("file.html", b"%PDF-1.7\n%%EOF"), ("file.pdf", b"invalid"), ("huge.pdf", b"x" * (MAX_PDF_BYTES + 1))]
)
def test_pdf_rejects_bad_type_content_and_size(name, data):
    form = RuleVersionForm({"title": "Regeln"}, {"pdf": SimpleUploadedFile(name, data, "application/pdf")})
    assert not form.is_valid()
    assert "pdf" in form.errors


def test_rule_pdf_requires_valid_structure_beyond_pdf_markers():
    upload = SimpleUploadedFile("rules.pdf", b"%PDF-1.7\n%%EOF", "application/pdf")
    form = RuleVersionForm({"title": "Regeln"}, {"pdf": upload})

    assert not form.is_valid()
    assert "pdf" in form.errors
