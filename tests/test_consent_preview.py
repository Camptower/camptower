import pytest
from django.urls import reverse

from billing.models import CampConsentDefinitionVersion
from tests.factories import CampFactory, SuperUserFactory, UserFactory


@pytest.mark.django_db
def test_admin_can_preview_saved_definition_read_only_and_camp_scoped(client):
    camp = CampFactory()
    other = CampFactory(name="Other camp", year=2026)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=3,
        kind="declaration",
        title="Synthetische Reiseerklärung",
        text="Nur Vorschau, keine Einreichung.",
        target_group="minors",
        declarant_role="guardian",
        input_mode="online",
        form_schema=[{"key": "contact_name", "type": "text", "label": "Kontaktperson", "required": True}],
    )
    client.force_login(SuperUserFactory())
    url = f"/camps/{camp.pk}/consent/definitions/{definition.pk}/preview/"

    response = client.get(url)
    assert response.status_code == 200
    assert "Synthetische Reiseerklärung" in response.content.decode()
    assert "Kontaktperson" in response.content.decode()
    assert "keine Einreichung" in response.content.decode()
    assert CampConsentDefinitionVersion.objects.filter(pk=definition.pk, camp=other).count() == 0
    assert client.get(f"/camps/{other.pk}/consent/definitions/{definition.pk}/preview/").status_code == 404

    client.force_login(UserFactory())
    assert client.get(url).status_code == 302


@pytest.mark.django_db
def test_saved_definition_card_links_to_its_saved_preview(client):
    camp = CampFactory()
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="travel", version=1, kind="declaration", title="Saved version", text="Saved text"
    )
    client.force_login(SuperUserFactory())

    response = client.get(reverse("consent-rules-manage", args=[camp.pk]))

    assert response.status_code == 200
    assert reverse("consent-definition-preview", args=[camp.pk, definition.pk]) in response.content.decode()


@pytest.mark.django_db
def test_draft_field_reorder_is_saved_for_owning_camp_and_invalid_indices_are_rejected(client):
    camp = CampFactory()
    other_camp = CampFactory(name="Other camp", year=2026)
    fields = [
        {"key": key, "type": "text", "label": label, "required": True}
        for key, label in (("first", "First"), ("second", "Second"), ("third", "Third"))
    ]
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind="declaration",
        title="Travel",
        text="Example",
        form_schema=fields,
    )
    foreign = CampConsentDefinitionVersion.objects.create(
        camp=other_camp,
        key="travel",
        version=1,
        kind="declaration",
        title="Foreign",
        text="Example",
        form_schema=fields,
    )
    published = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="published",
        version=1,
        kind="declaration",
        title="Published",
        text="Example",
        form_schema=fields,
    )
    published.publish()
    client.force_login(SuperUserFactory())
    url = reverse("consent-rules-manage", args=[camp.pk])

    moved = client.post(url, {"action": "reorder-field", "version": draft.pk, "index": "1", "direction": "up"})

    assert moved.status_code == 302
    draft.refresh_from_db()
    assert [field["key"] for field in draft.form_schema] == ["second", "first", "third"]
    assert (
        client.post(url, {"action": "reorder-field", "version": draft.pk, "index": "0", "direction": "up"}).status_code
        == 400
    )
    assert (
        client.post(url, {"action": "reorder-field", "version": draft.pk, "index": "8", "direction": "up"}).status_code
        == 400
    )
    assert (
        client.post(
            url, {"action": "reorder-field", "version": foreign.pk, "index": "1", "direction": "up"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            url, {"action": "reorder-field", "version": published.pk, "index": "1", "direction": "up"}
        ).status_code
        == 400
    )
    draft.refresh_from_db()
    foreign.refresh_from_db()
    assert [field["key"] for field in draft.form_schema] == ["second", "first", "third"]
    assert [field["key"] for field in foreign.form_schema] == ["first", "second", "third"]
    published.refresh_from_db()
    assert [field["key"] for field in published.form_schema] == ["first", "second", "third"]
