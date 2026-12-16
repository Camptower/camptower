"""Explicit, camp-scoped retention operations for consent evidence."""

import pytest
from django.core.management import call_command
from django.utils import timezone

from billing.models import (
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentPublicationNoticeJob,
    ConsentPublicationNoticeRecipient,
    ConsentReminderDelivery,
    ConsentSubmission,
)
from tests.factories import CampFactory, ParticipantFactory, ParticipantFamilyMemberFactory, SuperUserFactory


@pytest.mark.django_db
def test_participant_deletion_removes_linked_evidence_but_keeps_published_definition():
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile = ConsentProfile.objects.create(participant=participant)
    contact = ConsentGuardianContact.objects.create(
        profile=profile,
        name="Synthetic Guardian",
        email="guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic review",
        verified_by=SuperUserFactory(),
        verified_at=timezone.now(),
    )
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="travel",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.DECLARATION,
        title="Synthetic declaration",
        text="Synthetic content",
        declarant_role=CampConsentDefinitionVersion.DeclarantRole.GUARDIAN,
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        guardian_contact=contact,
        attachment_data=b"synthetic-private-proof",
        attachment_size=23,
        attachment_content_type="application/pdf",
    )
    job = ConsentPublicationNoticeJob.objects.create(
        camp=camp, previous_definition=definition, current_definition=definition
    )
    recipient = ConsentPublicationNoticeRecipient.objects.create(
        job=job,
        submission=submission,
        contact=contact,
        recipient_digest="a" * 64,
    )
    reminder = ConsentReminderDelivery.objects.create(
        camp=camp,
        definition=definition,
        profile=profile,
        recipient_digest="b" * 64,
        status="sent",
    )
    family_member = ParticipantFamilyMemberFactory(guardian=participant, birth_date=participant.birth_date)
    family_profile = ConsentProfile.objects.create(family_member=family_member)
    family_contact = ConsentGuardianContact.objects.create(
        profile=family_profile,
        name="Synthetic Family Guardian",
        email="family-guardian@example.test",
        status=ConsentGuardianContact.Status.VERIFIED,
        verification_basis="Synthetic review",
        verified_by=contact.verified_by,
        verified_at=timezone.now(),
    )
    family_submission = ConsentSubmission.objects.create(
        profile=family_profile,
        definition=definition,
        guardian_contact=family_contact,
        attachment_data=b"synthetic-family-proof",
        attachment_size=22,
        attachment_content_type="application/pdf",
    )

    from billing.consent_retention import delete_participant_with_consent_data

    counts = delete_participant_with_consent_data(participant, camp_id=camp.pk)

    assert counts == {
        "submissions": 2,
        "attachments_bytes": 45,
        "contacts": 2,
        "notice_recipients": 1,
        "reminder_ledgers": 1,
    }
    assert not ConsentProfile.objects.filter(pk=profile.pk).exists()
    assert not ConsentProfile.objects.filter(pk=family_profile.pk).exists()
    assert not ConsentSubmission.objects.filter(pk=submission.pk).exists()
    assert not ConsentSubmission.objects.filter(pk=family_submission.pk).exists()
    assert not ConsentGuardianContact.objects.filter(pk=contact.pk).exists()
    assert not ConsentGuardianContact.objects.filter(pk=family_contact.pk).exists()
    assert not ConsentPublicationNoticeRecipient.objects.filter(pk=recipient.pk).exists()
    assert not ConsentReminderDelivery.objects.filter(pk=reminder.pk).exists()
    definition.refresh_from_db()
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED


@pytest.mark.django_db
def test_explicit_delete_command_previews_by_default_and_applies_only_matching_camp(capsys):
    camp = CampFactory()
    participant = ParticipantFactory(camp=camp)
    profile = ConsentProfile.objects.create(participant=participant)
    family_member = ParticipantFamilyMemberFactory(guardian=participant)
    family_profile = ConsentProfile.objects.create(family_member=family_member)
    definition = CampConsentDefinitionVersion.objects.create(
        camp=camp,
        key="rules",
        version=1,
        kind=CampConsentDefinitionVersion.Kind.RULE,
        title="Synthetic rules",
        text="Synthetic content",
    )
    definition.publish()
    submission = ConsentSubmission.objects.create(
        profile=profile,
        definition=definition,
        attachment_data=b"synthetic-data",
        attachment_size=14,
        attachment_content_type="application/pdf",
    )

    call_command("delete_consent_evidence", camp_id=camp.pk, participant_id=participant.pk)
    assert "Preview (no data changed)" in capsys.readouterr().out
    assert ConsentSubmission.objects.filter(pk=submission.pk).exists()

    call_command("delete_consent_evidence", camp_id=camp.pk, participant_id=participant.pk, apply=True)
    assert "Deleted:" in capsys.readouterr().out
    assert not ConsentSubmission.objects.filter(pk=submission.pk).exists()
    assert ConsentProfile.objects.filter(pk=profile.pk).exists()
    assert ConsentProfile.objects.filter(pk=family_profile.pk).exists()
    definition.refresh_from_db()
    assert definition.status == CampConsentDefinitionVersion.Status.PUBLISHED
