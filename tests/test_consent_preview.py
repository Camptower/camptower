from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from billing.models import CampConsentDefinitionVersion, CampFeatureOverride, ConsentSubmission
from tests.factories import (
    CampFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    SuperUserFactory,
    UserFactory,
)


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
    assert moved["Location"] == f"{url}?edit={draft.pk}"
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


@pytest.mark.django_db
def test_rules_manage_redirects_only_supported_submission_state(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    source = reverse("consent-rules-manage", args=[camp.pk])

    response = client.get(
        source,
        {
            "status": "submitted",
            "page": "2",
            "history": "17",
            "history_page": "3",
            "position": "4",
            "reviewed": "29",
            "next": "/camps/",
            "unrelated": "demo",
        },
    )

    assert response.status_code == 302
    assert response["Location"] == (
        f"{reverse('consent-submissions', args=[camp.pk])}"
        "?status=submitted&page=2&history=17&history_page=3&position=4&reviewed=29"
    )
    invalid_filter = client.get(source, {"status": "legacy-value", "unused": "demo"})
    assert invalid_filter["Location"] == f"{reverse('consent-submissions', args=[camp.pk])}?status=legacy-value"


@pytest.mark.django_db
def test_draft_preview_reports_hypothetical_scope_without_saving_or_publishing(client):
    camp = CampFactory(starts_on=date(2026, 7, 1))
    minor = ParticipantFactory(camp=camp, birth_date=date(2016, 6, 30))
    ParticipantFamilyMemberFactory(guardian=minor, birth_date=date(2018, 1, 1), is_active=True)
    ParticipantFactory(camp=camp, birth_date=date(1990, 1, 1))
    ParticipantFactory(camp=camp, birth_date=None)
    ParticipantFactory(camp=camp, birth_date=date(2016, 1, 1), status="cancelled")
    archived = ParticipantFactory(camp=camp, birth_date=date(2016, 1, 1))
    archived.archived_at = timezone.now()
    archived.save(update_fields=["archived_at"])
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=2,
        kind="declaration",
        title="Synthetische Vertretungserklärung",
        text="Nur Testinhalt.",
        target_group="minors",
        declarant_role="guardian",
        required=True,
    )
    client.force_login(SuperUserFactory())

    response = client.get(reverse("consent-definition-preview", args=[camp.pk, draft.pk]))

    assert response.status_code == 200
    assert response.context["impact"]["affected"] == 2
    assert response.context["impact"]["unknown"] == 1
    assert response.context["impact"]["consent_enabled"] is False
    assert "aktive Personen wären von dieser Fassung betroffen." in response.content.decode()
    assert "weitere Personen lassen sich" in response.content.decode()
    assert (
        "betroffene Personen würde die neue Fassung eine eigene Vertretungserklärung erfordern"
        in response.content.decode()
    )
    draft.refresh_from_db()
    assert draft.status == CampConsentDefinitionVersion.Status.DRAFT
    assert ConsentSubmission.objects.filter(definition=draft).count() == 0
    assert not CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").exists()


@pytest.mark.django_db
def test_draft_preview_marks_optional_and_superseded_versions(client):
    camp = CampFactory()
    optional = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="optional", version=1, kind="declaration", title="Optional", text="Text", required=False
    )
    stale = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="stale", version=1, kind="declaration", title="Alt", text="Text"
    )
    newer = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="stale",
        version=2,
        kind="declaration",
        title="Neu",
        text="Text",
    )
    newer.publish()
    client.force_login(SuperUserFactory())

    optional_response = client.get(reverse("consent-definition-preview", args=[camp.pk, optional.pk]))
    stale_response = client.get(reverse("consent-definition-preview", args=[camp.pk, stale.pk]))

    assert "optionale Erklärung löst keine zusätzliche Pflicht aus" in optional_response.content.decode()
    assert "durch eine neuere veröffentlichte Fassung überholt" in stale_response.content.decode()
    assert newer.status == CampConsentDefinitionVersion.Status.PUBLISHED


@pytest.mark.django_db
def test_preview_only_uses_pdf_presence_metadata_and_does_not_load_pdf_bytes(client):
    camp = CampFactory()
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind="rule",
        title="Synthetische Lagerregel",
        text="Beispieltext.",
        pdf_data=b"synthetic-pdf-payload",
    )
    client.force_login(SuperUserFactory())

    response = client.get(reverse("consent-definition-preview", args=[camp.pk, definition.pk]))

    assert response.status_code == 200
    preview = response.context["definition"]
    assert preview.has_pdf is True
    assert "pdf_data" in preview.get_deferred_fields()
    assert "Vorlage als PDF ansehen" in response.content.decode()


@pytest.mark.django_db
def test_rule_preview_counts_required_active_scope_and_gate_effect(client):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    ParticipantFamilyMemberFactory(guardian=participant, is_active=True)
    rule = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="rules", version=1, kind="rule", title="Synthetische Lagerregel", text="Beispieltext"
    )
    client.force_login(SuperUserFactory())

    response = client.get(reverse("consent-definition-preview", args=[camp.pk, rule.pk]))

    assert response.status_code == 200
    assert response.context["impact"]["affected"] == 2
    assert response.context["impact"]["rule"] is True
    body = response.content.decode()
    assert "Für diese verpflichtende Regel wäre eine neue Bestätigung erforderlich." in body


@pytest.mark.django_db
def test_admin_cannot_publish_older_draft_after_newer_version(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    earlier, later = [
        CampConsentDefinitionVersion.objects.create(
            camp=camp, key="rules", version=version, kind="rule", title="Regel", text="Beispiel"
        )
        for version in (2, 3)
    ]
    url = reverse("consent-rules-manage", args=[camp.pk])
    assert client.post(url, {"action": "publish", "version": later.pk}).status_code == 302
    response = client.post(url, {"action": "publish", "version": earlier.pk}, follow=True)
    earlier.refresh_from_db()
    later.refresh_from_db()
    assert earlier.status == "draft"
    assert later.status == "published"
    assert "Eine neuere Fassung ist bereits veröffentlicht." in response.content.decode()
    assert "Version 2 veröffentlichen" not in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("enabled", "required", "hint"),
    [
        (False, True, "Das Lagerfeature ist ausgeschaltet."),
        (True, False, "Diese freiwillige Fassung löst keine zusätzliche Zugangssperre aus."),
        (True, True, "Eine Zugangssperre kann nur Personen betreffen, für die diese Fassung verpflichtend ist."),
    ],
)
def test_admin_publication_card_explains_scope_and_links_draft_impact(client, enabled, required, hint):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=enabled)
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="declaration", version=1, kind="declaration", title="Entwurf", text="Beispiel", required=required
    )
    body = client.get(reverse("consent-rules-manage", args=[camp.pk])).content.decode()
    assert hint in body
    assert reverse("consent-definition-preview", args=[camp.pk, draft.pk]) in body
    assert "Auswirkung dieses Entwurfs prüfen" in body
    assert "müssen Teilnehmende die neue Fassung erneut bestätigen" not in body


@pytest.mark.django_db
def test_disabled_consent_links_to_same_camp_feature_and_groups_editor_fields(client):
    camp = CampFactory()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=False)
    client.force_login(SuperUserFactory())
    response = client.get(reverse("consent-rules-manage", args=[camp.pk]))
    body = response.content.decode()
    assert response.status_code == 200
    assert f'href="{reverse("camp-features", args=[camp.pk])}">Regeln aktivieren' in body
    assert 'class="consent-field"' in body
    assert "<legend>Online-Felder</legend>" in body
    assert not CampFeatureOverride.objects.get(camp=camp, feature_id="consent").enabled
    assert not CampConsentDefinitionVersion.objects.filter(camp=camp).exists()


@pytest.mark.django_db
def test_preview_states_and_field_types_in_one_main_landmark(client):
    camp = CampFactory()
    client.force_login(SuperUserFactory())
    schema = [
        {"key": "memo", "type": "textarea", "label": "Anmerkungen", "required": False},
        {"key": "travel_date", "type": "date", "label": "Abfahrt", "required": True},
        {"key": "check", "type": "checkbox", "label": "Abholung", "required": False},
    ]
    data = dict(camp=camp, key="travel", kind="declaration", title="Reise", text="Abfahrt", form_schema=schema)
    item = CampConsentDefinitionVersion.objects.create(**data, version=1)
    url = f"/camps/{camp.pk}/consent/definitions/{item.pk}/preview/"
    draft = client.get(url).content.decode()
    assert draft.count("<main") == 1 and "Entwurfsvorschau" in draft
    assert "Mehrzeiliger Text" in draft and "Datum" in draft and "Kontrollkästchen" in draft
    assert "· textarea" not in draft and "· checkbox" not in draft
    item.publish()
    current = client.get(url).content.decode()
    assert "Veröffentlicht" in current and "Entwurfsvorschau" not in current
    CampConsentDefinitionVersion.objects.create(**data, version=2).publish()
    previous = client.get(url).content.decode()
    assert "Fassung abgelöst" in previous and "Version 1" in previous
    assert "Entwurfsvorschau" not in previous
    assert not ConsentSubmission.objects.exists()


@pytest.mark.django_db
def test_activation_entry_and_switch_remain_unavailable_to_editors(client):
    from billing.permissions import EDITOR_GROUP
    from tests.factories import GroupFactory

    camp = CampFactory()
    editor = UserFactory()
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)
    for name in ("consent-rules-manage", "camp-features", "consent-guardian-contacts"):
        response = client.get(reverse(name, args=[camp.pk]))
        assert response.status_code == 302
        assert "Regeln aktivieren" not in response.content.decode()
    response = client.post(reverse("camp-quick-feature", args=[camp.pk, "consent"]), {"enabled": "1", "confirmed": "1"})
    assert response.status_code == 302
    assert not CampFeatureOverride.objects.filter(camp=camp, feature_id="consent").exists()
    assert not CampConsentDefinitionVersion.objects.filter(camp=camp).exists()
