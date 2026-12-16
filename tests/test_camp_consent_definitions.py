"""Tests for camp-scoped, immutable consent definition versions."""

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, transaction

from billing.models import CampConsentDefinitionVersion
from tests.factories import CampFactory


def make_definition(*, camp=None, **overrides):
    values = {
        "camp": camp or CampFactory(),
        "key": "photo-consent",
        "version": 1,
        "kind": CampConsentDefinitionVersion.Kind.DECLARATION,
        "title": "Fotoerklärung",
        "text": "Ich stimme der Verwendung von Fotos zu.",
    }
    values.update(overrides)
    return CampConsentDefinitionVersion.objects.create(**values)


@pytest.mark.django_db
def test_same_key_and_version_are_scoped_to_each_camp():
    first_camp = CampFactory(name="Lager A")
    second_camp = CampFactory(name="Lager B")

    first = make_definition(camp=first_camp)
    second = make_definition(camp=second_camp)

    assert first.key == second.key
    assert first.version == second.version
    assert first.camp_id != second.camp_id
    assert list(first_camp.consent_definitions.all()) == [first]
    assert list(second_camp.consent_definitions.all()) == [second]


@pytest.mark.django_db
def test_key_and_version_must_be_unique_within_a_camp():
    camp = CampFactory()
    make_definition(camp=camp)

    with pytest.raises(IntegrityError), transaction.atomic():
        make_definition(camp=camp)


@pytest.mark.django_db
def test_draft_can_be_published_once_and_cannot_be_published_again():
    definition = make_definition()

    assert definition.status == CampConsentDefinitionVersion.Status.DRAFT

    definition.publish()
    definition.refresh_from_db()

    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED
    with pytest.raises(ValidationError):
        definition.publish()


@pytest.mark.django_db
def test_draft_can_be_edited_then_published_and_new_version_preserves_v1():
    camp = CampFactory()
    version_one = make_definition(camp=camp)
    version_one.text = "Aktualisierter Entwurf"
    version_one.save()
    version_one.publish()

    version_two = make_definition(camp=camp, version=2, title="Neue Fassung")
    version_two.publish()

    version_one.refresh_from_db()
    version_two.refresh_from_db()
    assert list(camp.consent_definitions.values_list("version", "status")) == [
        (1, CampConsentDefinitionVersion.Status.PUBLISHED),
        (2, CampConsentDefinitionVersion.Status.PUBLISHED),
    ]
    assert version_one.text == "Aktualisierter Entwurf"
    assert version_one.title == "Fotoerklärung"
    assert version_two.title == "Neue Fassung"


@pytest.mark.django_db
def test_publish_rejects_invalid_kind():
    definition = make_definition(kind="unknown")

    with pytest.raises(ValidationError):
        definition.publish()

    definition.refresh_from_db()
    assert definition.status == CampConsentDefinitionVersion.Status.DRAFT


@pytest.mark.django_db
def test_publish_rejects_empty_text():
    definition = make_definition(text="")

    with pytest.raises(ValidationError):
        definition.publish()

    definition.refresh_from_db()
    assert definition.status == CampConsentDefinitionVersion.Status.DRAFT


@pytest.mark.django_db
def test_bulk_create_cannot_insert_published_version():
    definition = CampConsentDefinitionVersion(
        camp=CampFactory(),
        key="bulk-published",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title="Regel",
        text="Regeltext",
        status=CampConsentDefinitionVersion.Status.PUBLISHED,
    )

    with pytest.raises(ValidationError):
        CampConsentDefinitionVersion.objects.bulk_create([definition])


@pytest.mark.django_db
def test_published_version_rejects_instance_edits_and_deletion():
    definition = make_definition()
    definition.publish()

    definition.title = "Geänderte Erklärung"
    with pytest.raises(ValidationError):
        definition.save()
    with pytest.raises(ValidationError):
        definition.delete()

    definition.refresh_from_db()
    assert definition.title == "Fotoerklärung"
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED


@pytest.mark.django_db
def test_published_version_rejects_queryset_updates_and_deletion():
    definition = make_definition()
    definition.publish()
    queryset = CampConsentDefinitionVersion.objects.filter(pk=definition.pk)

    with pytest.raises(ValidationError):
        queryset.update(title="Geänderte Erklärung")
    with pytest.raises(ValidationError):
        queryset.update(status=CampConsentDefinitionVersion.Status.DRAFT)
    with pytest.raises(ValidationError):
        queryset.delete()

    definition.refresh_from_db()
    assert definition.title == "Fotoerklärung"
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED


@pytest.mark.django_db
def test_stale_draft_instance_cannot_overwrite_published_version():
    definition = make_definition()
    stale_draft = CampConsentDefinitionVersion.objects.get(pk=definition.pk)

    definition.publish()
    stale_draft.title = "Veralteter Entwurf"
    with pytest.raises(ValidationError):
        stale_draft.save()

    definition.refresh_from_db()
    assert definition.title == "Fotoerklärung"
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED


@pytest.mark.django_db
def test_database_guards_published_update_and_delete_below_model_manager():
    definition = make_definition()
    definition.publish()
    base_queryset = CampConsentDefinitionVersion._base_manager.filter(pk=definition.pk)

    with transaction.atomic(), pytest.raises(DatabaseError):
        base_queryset.update(title="Bypass attempt")
    with transaction.atomic(), pytest.raises(DatabaseError):
        base_queryset.delete()

    definition.refresh_from_db()
    assert definition.title == "Fotoerklärung"
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED


@pytest.mark.django_db
def test_publishing_must_use_explicit_transition_method():
    definition = make_definition()
    definition.status = CampConsentDefinitionVersion.Status.PUBLISHED

    with pytest.raises(ValidationError):
        definition.save()
