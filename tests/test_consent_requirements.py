"""Requirement calculation and definition configuration contracts."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from billing.consent_requirements import get_consent_requirements
from billing.models import CampConsentDefinitionVersion, ConsentProfile, ConsentSubmission
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory


@pytest.mark.django_db
def test_existing_definitions_default_to_self_service_for_everyone():
    defaults = {
        field.name: field.default
        for field in CampConsentDefinitionVersion._meta.fields
        if field.name in {"target_group", "declarant_role", "required", "input_mode"}
    }

    assert defaults == {
        "target_group": "all",
        "declarant_role": "self",
        "required": True,
        "input_mode": "online",
    }


def make_definition(camp, **overrides):
    values = {
        "camp": camp,
        "key": "permission",
        "version": 1,
        "kind": CampConsentDefinitionVersion.Kind.DECLARATION,
        "title": "Erklärung",
        "text": "Beispieltext",
    }
    values.update(overrides)
    definition = CampConsentDefinitionVersion.objects.create(**values)
    definition.publish()
    return definition


@pytest.mark.django_db
def test_minor_alone_has_separate_unresolved_guardian_requirement_not_satisfied_by_self_submission():
    camp = CampFactory(starts_on=date(2026, 8, 1))
    child = ParticipantFactory(camp=camp, birth_date=date(2010, 9, 1))
    profile = ConsentProfile.objects.create(participant=child)
    definition = make_definition(
        camp,
        key="guardian-permission",
        target_group="minors",
        declarant_role="guardian",
    )
    historic_self_submission = ConsentSubmission.objects.create(
        profile=profile, definition=definition, revision=1, status="submitted"
    )

    requirement = get_consent_requirements(child)[0]

    assert requirement.status == "pending"
    assert requirement.role == "guardian"
    assert requirement.submission is None
    assert requirement.submission != historic_self_submission


@pytest.mark.django_db
def test_missing_birth_or_camp_start_is_unresolved_for_minor_target():
    camp = CampFactory(starts_on=None)
    child = ParticipantFactory(camp=camp, birth_date=None)
    make_definition(camp, target_group="minors")

    assert get_consent_requirements(child)[0].status == "unresolved"


@pytest.mark.django_db
def test_minor_target_uses_completed_age_for_participants_and_family_members():
    camp = CampFactory(starts_on=date(2026, 8, 1))
    turned_eighteen = ParticipantFactory(camp=camp, birth_date=date(2008, 8, 1))
    still_seventeen = ParticipantFamilyMemberFactory(
        guardian=ParticipantFactory(camp=camp), birth_date=date(2008, 8, 2)
    )
    future_dated_member = ParticipantFamilyMemberFactory(
        guardian=ParticipantFactory(camp=camp), birth_date=date(2026, 8, 2)
    )
    make_definition(camp, target_group="minors")

    assert get_consent_requirements(turned_eighteen)[0].status == "not_required"
    assert get_consent_requirements(still_seventeen)[0].status == "missing"
    assert get_consent_requirements(future_dated_member)[0].status == "unresolved"


@pytest.mark.django_db
def test_self_requirement_uses_only_latest_published_version_and_latest_revision():
    camp = CampFactory(starts_on=date(2026, 8, 1))
    child = ParticipantFactory(camp=camp, birth_date=date(2000, 1, 1))
    profile = ConsentProfile.objects.create(participant=child)
    old = make_definition(camp, key="agreement")
    new = make_definition(camp, key="agreement", version=2, title="Neu")
    ConsentSubmission.objects.create(profile=profile, definition=old, status="approved", reviewed_at=timezone.now())
    latest = ConsentSubmission.objects.create(
        profile=profile,
        definition=new,
        revision=1,
        status="rejected",
        reviewed_at=timezone.now(),
        rejection_reason="Bitte erneut einreichen.",
    )

    requirement = get_consent_requirements(child)[0]

    assert requirement.definition == new
    assert requirement.status == "rejected"
    assert requirement.submission == latest


@pytest.mark.django_db
def test_required_camp_rule_applies_to_active_family_identity():
    camp = CampFactory(starts_on=date(2026, 8, 1))
    guardian = ParticipantFactory(camp=camp)
    family_member = ParticipantFamilyMemberFactory(guardian=guardian, is_active=True)
    rule = make_definition(camp, key="camp-rule", kind=CampConsentDefinitionVersion.Kind.RULE)

    requirement = get_consent_requirements(family_member)[0]

    assert requirement.definition == rule
    assert requirement.role == CampConsentDefinitionVersion.DeclarantRole.SELF
    assert requirement.status == "missing"


@pytest.mark.django_db
def test_requirement_status_queries_do_not_select_attachment_blob():
    camp = CampFactory(starts_on=date(2026, 8, 1))
    participant = ParticipantFactory(camp=camp, birth_date=date(2000, 1, 1))
    profile = ConsentProfile.objects.create(participant=participant)
    definition = make_definition(camp)
    rule = make_definition(camp, key="required-rule", kind=CampConsentDefinitionVersion.Kind.RULE)
    ConsentSubmission.objects.create(profile=profile, definition=definition, answers={"ack": True})

    with CaptureQueriesContext(connection) as queries:
        requirements = get_consent_requirements(participant)

    assert {item.definition.pk: item.status for item in requirements} == {
        definition.pk: "submitted",
        rule.pk: "missing",
    }
    submission_queries = [
        query["sql"].lower() for query in queries if '"billing_consentsubmission"' in query["sql"].lower()
    ]
    definition_queries = [
        query["sql"].lower() for query in queries if '"billing_campconsentdefinitionversion"' in query["sql"].lower()
    ]
    assert len(definition_queries) == 1
    assert len(submission_queries) == 1
    assert submission_queries
    assert all("attachment_data" not in query for query in submission_queries)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "schema",
    [
        [{"key": "a", "type": "script", "label": "Feld", "required": True}],
        [
            {"key": "a", "type": "text", "label": "Feld", "required": True},
            {"key": "a", "type": "date", "label": "Duplikat", "required": False},
        ],
        [{"key": "a", "type": "text", "label": "F" * 121, "required": False}],
    ],
)
def test_invalid_form_schema_cannot_be_published(schema):
    definition = CampConsentDefinitionVersion(
        camp=CampFactory(), key="schema", version=1, kind="declaration", title="Feld", text="Text", form_schema=schema
    )

    with pytest.raises(ValidationError):
        definition.publish()
