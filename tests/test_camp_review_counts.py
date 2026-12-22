"""Consent review badges expose only actionable camp-scoped counts."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    CampFeatureOverride,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentSubmission,
    ParticipantFamilyMember,
)
from billing.templatetags.billing_format import pending_camp_review_counts
from tests.factories import CampFactory, ParticipantFactory, SuperUserFactory, UserFactory

pytestmark = pytest.mark.django_db


def make_camp():
    return CampFactory(name=f"Synthetisches Testlager {uuid4()}")


def make_definition(camp, *, key="rules", version=1):
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key=key,
        version=version,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title=f"Synthetische Regeln {version}",
        text="Nur Testinhalt.",
    )
    definition.publish()
    return definition


def make_submission(participant, definition, *, revision=1, status=ConsentSubmission.Status.SUBMITTED):
    profile, _ = ConsentProfile.objects.get_or_create(participant=participant)
    review_state = {}
    if status != ConsentSubmission.Status.SUBMITTED:
        review_state["reviewed_at"] = timezone.now()
    if status == ConsentSubmission.Status.REJECTED:
        review_state["rejection_reason"] = "Synthetischer Korrekturhinweis"
    return ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        revision=revision,
        status=status,
        **review_state,
    )


def test_admin_counts_only_latest_submitted_current_camp_revisions():
    camp = make_camp()
    other_camp = make_camp()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    current = make_definition(camp)
    older_revision_person = ParticipantFactory(camp=camp)
    make_submission(older_revision_person, current, revision=1)
    make_submission(older_revision_person, current, revision=2)

    rejected_person = ParticipantFactory(camp=camp)
    make_submission(rejected_person, current, status=ConsentSubmission.Status.REJECTED)
    approved_person = ParticipantFactory(camp=camp)
    make_submission(approved_person, current, status=ConsentSubmission.Status.APPROVED)

    stale_person = ParticipantFactory(camp=camp)
    make_submission(stale_person, current)
    admin = SuperUserFactory()
    assert pending_camp_review_counts(camp, admin) == {"submissions": 2, "contacts": 0, "total": 2}
    make_definition(camp, version=2)

    other_person = ParticipantFactory(camp=other_camp)
    other_definition = make_definition(other_camp)
    make_submission(other_person, other_definition)

    assert pending_camp_review_counts(camp, admin) == {"submissions": 0, "contacts": 0, "total": 0}

    make_submission(ParticipantFactory(camp=camp), make_definition(camp, key="second"))
    result = pending_camp_review_counts(camp, admin)
    assert result == {"submissions": 1, "contacts": 0, "total": 1}


def test_counts_pending_contacts_for_participant_and_family_profiles_only():
    camp = make_camp()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    participant = ParticipantFactory(camp=camp)
    participant_profile = ConsentProfile.objects.create(participant=participant)
    family_member = ParticipantFamilyMember.objects.create(
        guardian=participant,
        first_name="Synthetisch",
        last_name="Kind",
        role=ParticipantFamilyMember.Role.CHILD,
    )
    family_profile = ConsentProfile.objects.create(family_member=family_member)
    other_camp_participant = ParticipantFactory(camp=make_camp())
    other_profile = ConsentProfile.objects.create(participant=other_camp_participant)

    pending_contact = ConsentGuardianContact.objects.create(
        profile=participant_profile, name="Kontakt A", email="a@example.test"
    )
    ConsentGuardianContact.objects.create(profile=family_profile, name="Kontakt B", email="b@example.test")
    ConsentGuardianContact.objects.create(
        profile=participant_profile,
        name="Kontakt C",
        email="c@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetischer Testbeleg",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    ConsentGuardianContact.objects.create(
        profile=participant_profile,
        name="Kontakt D",
        email="d@example.test",
        status=ConsentGuardianContact.Status.REVOKED,
        verification_basis="Synthetischer Testbeleg",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    ConsentGuardianContact.objects.create(profile=other_profile, name="Kontakt E", email="e@example.test")

    admin = SuperUserFactory()
    result = pending_camp_review_counts(camp, admin)
    assert result == {"submissions": 0, "contacts": 2, "total": 2}

    pending_contact.status = ConsentGuardianContact.Status.VERIFIED
    pending_contact.verification_basis = "Synthetischer Testbeleg"
    pending_contact.verified_by = admin
    pending_contact.verified_at = timezone.now()
    pending_contact.save(update_fields=["status", "verification_basis", "verified_by", "verified_at"])
    assert pending_camp_review_counts(camp, admin) == {"submissions": 0, "contacts": 1, "total": 1}


@pytest.mark.parametrize("role", ["anonymous", "user", "editor"])
def test_non_admins_never_see_consent_review_counts(role):
    camp = make_camp()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    make_submission(ParticipantFactory(camp=camp), make_definition(camp))
    user = None
    if role != "anonymous":
        user = UserFactory()
        if role == "editor":
            user.groups.add(Group.objects.get_or_create(name="Bearbeiter")[0])

    assert pending_camp_review_counts(camp, user) is None


def test_disabled_consent_feature_has_no_review_badge():
    camp = make_camp()
    participant = ParticipantFactory(camp=camp)
    make_submission(participant, make_definition(camp))
    profile = ConsentProfile.objects.get(participant=participant)
    ConsentGuardianContact.objects.create(profile=profile, name="Kontakt", email="kontakt@example.test")
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=False)

    assert pending_camp_review_counts(camp, SuperUserFactory()) is None


def test_submission_status_transition_updates_count():
    camp = make_camp()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    submission = make_submission(ParticipantFactory(camp=camp), make_definition(camp))
    admin = SuperUserFactory()

    assert pending_camp_review_counts(camp, admin)["submissions"] == 1
    submission.status = ConsentSubmission.Status.APPROVED
    submission.reviewed_at = timezone.now()
    submission.reviewed_by = admin
    submission.save(update_fields=["status", "reviewed_at", "reviewed_by"])
    assert pending_camp_review_counts(camp, admin)["submissions"] == 0


def test_missing_documents_do_not_create_review_counts():
    camp = make_camp()
    CampFeatureOverride.objects.create(camp=camp, feature_id="consent", enabled=True)
    ParticipantFactory(camp=camp)
    make_definition(camp)

    assert pending_camp_review_counts(camp, SuperUserFactory()) == {"submissions": 0, "contacts": 0, "total": 0}
