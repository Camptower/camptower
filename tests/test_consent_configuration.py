import pytest
from django.core.exceptions import ValidationError

from billing.consent_admin import ConsentDefinitionForm
from billing.models import CampConsentDefinitionVersion


@pytest.mark.django_db
def test_legacy_rule_form_defaults_to_rule_configuration():
    form = ConsentDefinitionForm({"title": "Regeln", "text": "Synthetischer Regeltext", "kind": "rule"})

    assert form.is_valid(), form.errors
    assert form.cleaned_data["target_group"] == CampConsentDefinitionVersion.TargetGroup.ALL
    assert form.cleaned_data["declarant_role"] == CampConsentDefinitionVersion.DeclarantRole.SELF
    assert form.cleaned_data["required"] is True
    assert form.cleaned_data["input_mode"] == CampConsentDefinitionVersion.InputMode.ONLINE
    assert form.cleaned_data["form_schema"] == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("target_group", "minors"),
        ("declarant_role", "guardian"),
        ("input_mode", "upload"),
        ("field_count", "1"),
    ],
)
def test_rule_form_rejects_declaration_only_configuration(field, value):
    data = {"title": "Regeln", "text": "Synthetischer Regeltext", "kind": "rule", field: value}
    if field == "field_count":
        data.update(field_0_key="name", field_0_type="text", field_0_label="Name")

    form = ConsentDefinitionForm(data)

    assert not form.is_valid()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field,value",
    [
        ("target_group", CampConsentDefinitionVersion.TargetGroup.MINORS),
        ("declarant_role", CampConsentDefinitionVersion.DeclarantRole.GUARDIAN),
        ("required", ""),
        ("input_mode", CampConsentDefinitionVersion.InputMode.UPLOAD),
    ],
)
def test_rule_definition_model_rejects_declaration_only_configuration(field, value):
    from tests.factories import CampFactory

    definition = CampConsentDefinitionVersion(
        camp=CampFactory(),
        key="rule",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title="Regeln",
        text="Synthetischer Regeltext",
    )
    setattr(definition, field, value)

    with pytest.raises(ValidationError):
        definition.full_clean()


def test_definition_form_parses_bounded_field_schema_without_json_input():
    form = ConsentDefinitionForm(
        {
            "title": "Abholung nach dem Lager",
            "text": "Synthetischer Erklärungstext",
            "kind": "declaration",
            "key": "pickup_permission",
            "target_group": "minors",
            "declarant_role": "guardian",
            "required": "on",
            "input_mode": "online",
            "field_count": "1",
            "field_0_key": "pickup_person",
            "field_0_type": "text",
            "field_0_label": "Name der abholenden Person",
            "field_0_required": "on",
        }
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["form_schema"] == [
        {
            "key": "pickup_person",
            "type": "text",
            "label": "Name der abholenden Person",
            "required": True,
        }
    ]


def test_definition_form_rejects_duplicate_schema_keys():
    form = ConsentDefinitionForm(
        {
            "title": "Erklärung",
            "text": "Synthetischer Text",
            "kind": "declaration",
            "key": "pickup_permission",
            "target_group": "minors",
            "declarant_role": "guardian",
            "input_mode": "online",
            "field_count": "2",
            "field_0_key": "pickup_person",
            "field_0_type": "text",
            "field_0_label": "Erste Angabe",
            "field_1_key": "pickup_person",
            "field_1_type": "text",
            "field_1_label": "Zweite Angabe",
        }
    )

    assert not form.is_valid()
    assert form.non_field_errors()


def test_definition_form_rejects_more_than_twenty_fields():
    form = ConsentDefinitionForm(
        {
            "title": "Erklärung",
            "text": "Synthetischer Text",
            "kind": "declaration",
            "key": "pickup_permission",
            "target_group": "minors",
            "declarant_role": "guardian",
            "input_mode": "online",
            "field_count": "21",
        }
    )

    assert not form.is_valid()
    assert "field_count" in form.errors


@pytest.mark.django_db
def test_admin_can_save_guardian_declaration_as_configured_draft(client):
    from django.urls import reverse

    from billing.models import CampConsentDefinitionVersion
    from tests.factories import CampFactory, SuperUserFactory

    camp = CampFactory()
    client.force_login(SuperUserFactory())
    response = client.post(
        reverse("consent-rules-manage", args=[camp.pk]),
        {
            "title": "Abholung nach dem Lager",
            "text": "Synthetischer Erklärungstext",
            "kind": "declaration",
            "key": "pickup_permission",
            "target_group": "minors",
            "declarant_role": "guardian",
            "required": "on",
            "input_mode": "online",
            "field_count": "1",
            "field_0_key": "pickup_person",
            "field_0_type": "text",
            "field_0_label": "Name der abholenden Person",
            "field_0_required": "on",
        },
    )
    assert response.status_code == 302
    definition = CampConsentDefinitionVersion.objects.get(camp=camp)
    assert definition.kind == CampConsentDefinitionVersion.Kind.DECLARATION


@pytest.mark.django_db
def test_admin_get_shows_configuration_controls_without_raw_json(client):
    from django.urls import reverse

    from tests.factories import CampFactory, SuperUserFactory

    camp = CampFactory()
    client.force_login(SuperUserFactory())
    response = client.get(reverse("consent-rules-manage", args=[camp.pk]))
    body = response.content.decode()

    assert response.status_code == 200
    for label in ("Art der Fassung", "Zielgruppe", "Wer erklärt?", "Erklärung ist erforderlich", "Einreichungsweg"):
        assert label in body
    assert "Erziehungsberechtigte können die Unterlagen von zu Hause erledigen" in body
    assert 'name="form_schema"' not in body


@pytest.mark.django_db
def test_admin_can_edit_own_draft_without_creating_new_version(client):
    from django.urls import reverse

    from billing.models import CampConsentDefinitionVersion
    from tests.factories import CampFactory, SuperUserFactory

    camp = CampFactory()
    draft = CampConsentDefinitionVersion.objects.create(
        camp=camp, key="pickup", version=1, kind="declaration", title="Alt", text="Text"
    )
    client.force_login(SuperUserFactory())
    response = client.post(
        reverse("consent-rules-manage", args=[camp.pk]),
        {
            "action": "save",
            "version": draft.pk,
            "title": "Neu",
            "text": "Text neu",
            "kind": "declaration",
            "key": "pickup",
            "target_group": "minors",
            "declarant_role": "guardian",
            "required": "on",
            "input_mode": "upload",
            "field_count": "0",
        },
    )
    draft.refresh_from_db()
    assert response.status_code == 302
    assert (draft.title, draft.version, draft.status) == ("Neu", 1, "draft")
    assert CampConsentDefinitionVersion.objects.filter(camp=camp, key="pickup").count() == 1


@pytest.mark.django_db
def test_published_version_is_not_editable_and_new_version_copies_configuration(client):
    from django.urls import reverse

    from billing.models import CampConsentDefinitionVersion
    from tests.factories import CampFactory, SuperUserFactory

    camp = CampFactory()
    old = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="pickup",
        version=1,
        kind="declaration",
        title="Freigegeben",
        text="Original",
        target_group="minors",
        declarant_role="guardian",
        input_mode="either",
        form_schema=[{"key": "name", "type": "text", "label": "Name", "required": True}],
    )
    old.publish()
    client.force_login(SuperUserFactory())
    url = reverse("consent-rules-manage", args=[camp.pk])
    denied = client.post(url, {"action": "save", "version": old.pk, "title": "Änderung", "text": "changed"})
    created = client.post(url, {"action": "new-version", "version": old.pk})
    old.refresh_from_db()
    new = CampConsentDefinitionVersion.objects.get(camp=camp, key="pickup", version=2)
    assert denied.status_code == 400
    assert (old.title, old.text, old.status) == ("Freigegeben", "Original", "published")
    assert created.status_code == 302
    assert (new.title, new.text, new.status, new.form_schema) == ("Freigegeben", "Original", "draft", old.form_schema)


@pytest.mark.django_db
def test_draft_edit_is_camp_scoped_and_admin_only(client):
    from django.urls import reverse

    from billing.models import CampConsentDefinitionVersion
    from tests.factories import CampFactory, SuperUserFactory, UserFactory

    camp = CampFactory()
    other = CampFactory(name="Other camp", year=2026)
    draft = CampConsentDefinitionVersion.objects.create(
        camp=other, key="x", version=1, kind="rule", title="X", text="Y"
    )
    client.force_login(SuperUserFactory())
    response = client.post(reverse("consent-rules-manage", args=[camp.pk]), {"action": "save", "version": draft.pk})
    assert response.status_code == 404
    client.force_login(UserFactory())
    assert (
        client.post(
            reverse("consent-rules-manage", args=[camp.pk]), {"action": "new-version", "version": draft.pk}
        ).status_code
        == 302
    )
