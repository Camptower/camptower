"""Explicit, camp-scoped deletion of participant-linked consent records."""

from django.db import transaction

from .models import (
    Camp,
    ConsentGuardianContact,
    ConsentProfile,
    ConsentPublicationNoticeRecipient,
    ConsentReminderDelivery,
    ConsentSubmission,
    Participant,
    ParticipantFamilyMember,
)
from .services import locked_pending_participant_registration


def delete_participant_consent_evidence(
    participant: Participant, *, camp_id: int, include_dependents: bool = False
) -> dict[str, int]:
    """Remove one participant's submissions, attachments, guardian contacts and notice links.

    Published definitions and reminder deduplication ledgers are retained. The
    caller must be an explicit, authorized operator and provide the participant's
    camp ID; no scheduled or automatic cleanup calls this service.
    """
    if participant.camp_id != camp_id:
        raise ValueError("Participant does not belong to the requested camp.")

    if participant.camp_id != camp_id:
        raise ValueError("Participant does not belong to the requested camp.")

    with transaction.atomic():
        Camp.objects.select_for_update().get(pk=camp_id)
        locked = Participant.objects.select_for_update().get(pk=participant.pk, camp_id=camp_id)
        family_ids = (
            ParticipantFamilyMember.objects.filter(guardian_id=locked.pk).values_list("pk", flat=True)
            if include_dependents
            else ()
        )
        profile_scope = ConsentProfile.objects.filter(participant_id=locked.pk)
        if include_dependents:
            profile_scope = profile_scope | ConsentProfile.objects.filter(family_member_id__in=family_ids)
        profile_ids = list(profile_scope.values_list("pk", flat=True))
        if not profile_ids:
            return {
                "submissions": 0,
                "attachments_bytes": 0,
                "contacts": 0,
                "notice_recipients": 0,
                "reminder_ledgers": 0,
            }
        submissions = ConsentSubmission.objects.filter(profile_id__in=profile_ids)
        submission_ids = list(submissions.values_list("pk", flat=True))
        contact_ids = list(
            ConsentGuardianContact.objects.filter(profile_id__in=profile_ids).values_list("pk", flat=True)
        )
        reminder_count = ConsentReminderDelivery.objects.filter(profile_id__in=profile_ids).count()
        recipient_scope = ConsentPublicationNoticeRecipient.objects.filter(submission_id__in=submission_ids) | (
            ConsentPublicationNoticeRecipient.objects.filter(contact_id__in=contact_ids)
        )
        deleted_counts = {
            "submissions": len(submission_ids),
            "attachments_bytes": sum(submissions.values_list("attachment_size", flat=True)),
            "contacts": len(contact_ids),
            "notice_recipients": recipient_scope.count(),
            "reminder_ledgers": reminder_count,
        }
        recipient_scope.delete()
        submissions.delete()
        ConsentGuardianContact.objects.filter(pk__in=contact_ids).delete()
        ConsentReminderDelivery.objects.filter(profile_id__in=profile_ids).delete()
        return deleted_counts


def _delete_locked_participant_with_consent_data(participant: Participant, *, camp_id: int) -> dict[str, int]:
    deleted_counts = delete_participant_consent_evidence(participant, camp_id=camp_id, include_dependents=True)
    participant.delete()
    return deleted_counts


def delete_participant_with_consent_data(
    participant: Participant,
    *,
    camp_id: int,
    require_pending_registration: bool = False,
) -> dict[str, int]:
    """Delete one participant and their consent payloads after an explicit authorized action.

    Published camp definitions remain immutable. Participant submissions (including
    signatures and attachment bytes), contacts, profile preferences, and notice
    recipient references are removed with the participant. Notice jobs and other
    camp participants remain. Registration rejection can require the current locked
    row to remain pending and unarchived. This is never called by an automatic
    retention task.
    """
    if require_pending_registration:
        with locked_pending_participant_registration(camp_id=camp_id, participant_id=participant.pk) as locked:
            return _delete_locked_participant_with_consent_data(locked, camp_id=camp_id)

    with transaction.atomic():
        Camp.objects.select_for_update().get(pk=camp_id)
        # Ensure the subject still belongs to the requested camp inside the write.
        locked = Participant.objects.select_for_update().get(pk=participant.pk, camp_id=camp_id)
        return _delete_locked_participant_with_consent_data(locked, camp_id=camp_id)
