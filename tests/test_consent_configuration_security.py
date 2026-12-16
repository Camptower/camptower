"""Security regression coverage for consent version copying and camp scoping."""

import pytest
from django.urls import reverse

from billing.models import CampConsentDefinitionVersion
from tests.factories import CampFactory, SuperUserFactory

pytestmark = pytest.mark.django_db


def test_copy_published_definition_preserves_pdf_and_form_schema(client):
    camp = CampFactory()
    pdf_data = b"%PDF-1.7\nsynthetic rules\n%%EOF"
    original = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="camp-rules",
        version=1,
        kind="declaration",
        title="Rules",
        text="Example",
        pdf_data=pdf_data,
        target_group="minors",
        declarant_role="guardian",
        input_mode="upload",
        form_schema=[{"key": "name", "type": "text", "label": "Name", "required": True}],
    )
    original.publish()
    client.force_login(SuperUserFactory())

    response = client.post(
        reverse("consent-rules-manage", args=[camp.pk]),
        {"action": "new-version", "version": original.pk},
    )

    assert response.status_code == 302
    copied = CampConsentDefinitionVersion.objects.get(camp=camp, key=original.key, version=2)
    assert copied.status == "draft"
    assert bytes(copied.pdf_data) == pdf_data
    assert copied.form_schema == original.form_schema
    assert copied.target_group == original.target_group
    assert copied.declarant_role == original.declarant_role
    assert copied.input_mode == original.input_mode


def test_publish_post_for_another_camp_version_is_not_found_and_preserves_draft(client):
    camp = CampFactory(name="Current camp")
    other_camp = CampFactory(name="Other camp", year=2026)
    foreign_draft = CampConsentDefinitionVersion.objects.create(
        camp=other_camp,
        key="private-rules",
        version=1,
        kind="rule",
        title="Private draft",
        text="Example",
    )
    client.force_login(SuperUserFactory())

    response = client.post(
        reverse("consent-rules-manage", args=[camp.pk]),
        {"action": "publish", "version": foreign_draft.pk},
    )

    assert response.status_code == 404
    foreign_draft.refresh_from_db()
    assert foreign_draft.status == CampConsentDefinitionVersion.Status.DRAFT
