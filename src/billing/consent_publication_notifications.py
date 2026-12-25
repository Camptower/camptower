"""Bounded worker for metadata-only guardian publication notices."""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import F, OuterRef, Q, Subquery
from django.utils import timezone
from django.utils.html import escape

from .consent_email_binding import consent_recipient_matches
from .consent_requirements import get_consent_requirements_for_subjects
from .email_delivery import _check_recipient, _smtp_connection, is_email_configuration_usable, normalize_recipient_email
from .models import (
    CampConsentDefinitionVersion,
    ConsentGuardianContact,
    ConsentPublicationNoticeJob,
    ConsentPublicationNoticeRecipient,
    ConsentSubmission,
    EmailConfiguration,
)

logger = logging.getLogger(__name__)
NOTICE_SUBJECT = "Aktualisierung zu einer Erklärung"
NOTICE_BODY = (
    "Für eine von dir eingereichte Erklärung liegt eine neue Fassung vor. "
    "Bitte wende dich an die Lagerleitung, um die nächsten Schritte zu erfahren."
)
JOB_LEASE = timedelta(minutes=5)
COLLECTION_PAGE_SIZE = 200
DEFAULT_JOB_BATCH_SIZE = 5
DEFAULT_RECIPIENT_BATCH_SIZE = 25


@dataclass(frozen=True)
class PublicationNoticeResult:
    """Count one bounded worker pass without exposing recipients."""

    jobs_claimed: int = 0
    recipients_sent: int = 0
    recipients_failed: int = 0
    recipients_skipped: int = 0


def _latest_previous_submission_query(previous_id: int):
    return (
        ConsentSubmission.objects.filter(profile_id=OuterRef("profile_id"), definition_id=previous_id)
        .order_by("-revision", "-pk")
        .values("revision")[:1]
    )


def _base_candidates(job: ConsentPublicationNoticeJob):
    return (
        ConsentSubmission.objects.filter(
            definition_id=job.previous_definition_id,
            pk__gt=job.last_submission_id,
            revision=Subquery(_latest_previous_submission_query(job.previous_definition_id)),
            guardian_contact__isnull=False,
            guardian_recipient_digest__isnull=False,
            guardian_contact__status=ConsentGuardianContact.Status.VERIFIED,
            guardian_contact__verified_at__isnull=False,
            guardian_contact__verified_by__isnull=False,
            guardian_contact__verification_basis__gt="",
        )
        .filter(
            Q(profile__participant__camp_id=job.camp_id, profile__participant__archived_at__isnull=True)
            | Q(
                profile__family_member__guardian__camp_id=job.camp_id,
                profile__family_member__is_active=True,
            )
        )
        .exclude(profile__consentsubmission__definition_id=job.current_definition_id)
        .select_related("guardian_contact", "profile__participant", "profile__family_member__guardian")
        .only(
            "pk",
            "profile_id",
            "guardian_recipient_digest",
            "guardian_contact_id",
            "guardian_contact__email",
            "guardian_contact__profile_id",
            "guardian_contact__status",
            "guardian_contact__verified_at",
            "guardian_contact__verified_by_id",
            "guardian_contact__verification_basis",
            "profile__participant_id",
            "profile__participant__archived_at",
            "profile__participant__birth_date",
            "profile__family_member_id",
            "profile__family_member__is_active",
            "profile__family_member__birth_date",
            "profile__family_member__guardian_id",
            "profile__family_member__guardian__camp_id",
        )
        .order_by("pk")
    )


def _is_latest_current(job: ConsentPublicationNoticeJob) -> bool:
    current = CampConsentDefinitionVersion.objects.only("pk", "camp_id", "key", "version").get(
        pk=job.current_definition_id
    )
    return not CampConsentDefinitionVersion.objects.filter(
        camp_id=job.camp_id,
        key=current.key,
        status=CampConsentDefinitionVersion.Status.PUBLISHED,
        version__gt=current.version,
    ).exists()


def _job_definitions_are_eligible(job: ConsentPublicationNoticeJob) -> bool:
    fields = ["pk", "camp_id", "key", "version", "status", "kind", "declarant_role", "required"]
    current = CampConsentDefinitionVersion.objects.only(*fields).get(pk=job.current_definition_id)
    previous = CampConsentDefinitionVersion.objects.only(*fields).get(pk=job.previous_definition_id)
    return bool(
        current.camp_id == job.camp_id
        and previous.camp_id == job.camp_id
        and current.key == previous.key
        and current.status == CampConsentDefinitionVersion.Status.PUBLISHED
        and previous.status == CampConsentDefinitionVersion.Status.PUBLISHED
        and current.kind == CampConsentDefinitionVersion.Kind.DECLARATION
        and current.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        and current.required
        and previous.declarant_role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
        and current.version > previous.version
        and _is_latest_current(job)
    )


def _eligible_requirements(submissions: list[ConsentSubmission], current_id: int) -> set[int]:
    pairs = []
    for item in submissions:
        subject = item.profile.participant or item.profile.family_member
        if subject is not None:
            pairs.append((item, subject))
    requirements = get_consent_requirements_for_subjects([subject for _item, subject in pairs])
    eligible = set()
    for (submission, _subject), subject_requirements in zip(pairs, requirements, strict=True):
        if any(
            requirement.definition.pk == current_id
            and requirement.role == CampConsentDefinitionVersion.DeclarantRole.GUARDIAN
            and requirement.status == "pending"
            for requirement in subject_requirements
        ):
            eligible.add(submission.pk)
    return eligible


def _current_eligible_address(
    recipient: ConsentPublicationNoticeRecipient, job: ConsentPublicationNoticeJob
) -> str | None:
    """Recheck one queued recipient against current identity, contact and requirements."""
    if not _job_definitions_are_eligible(job):
        return None
    previous_id = job.previous_definition_id
    submission = (
        ConsentSubmission.objects.filter(
            pk=recipient.submission_id,
            definition_id=previous_id,
            revision=Subquery(_latest_previous_submission_query(previous_id)),
            guardian_contact_id=recipient.contact_id,
            guardian_contact__profile_id=F("profile_id"),
        )
        .filter(
            Q(profile__participant__camp_id=job.camp_id, profile__participant__archived_at__isnull=True)
            | Q(
                profile__family_member__guardian__camp_id=job.camp_id,
                profile__family_member__is_active=True,
            )
        )
        .select_related("guardian_contact", "profile__participant", "profile__family_member__guardian")
        .defer("attachment_data")
        .first()
    )
    if submission is None:
        return None
    contact = submission.guardian_contact
    if (
        contact is None
        or contact.profile_id != submission.profile_id
        or contact.status != ConsentGuardianContact.Status.VERIFIED
        or contact.verified_at is None
        or contact.verified_by_id is None
        or not contact.verification_basis.strip()
        or submission.guardian_recipient_digest != recipient.recipient_digest
    ):
        return None
    try:
        email = normalize_recipient_email(contact.email)
    except ValueError:
        return None
    if not consent_recipient_matches(email, recipient.recipient_digest):
        return None
    return email if submission.pk in _eligible_requirements([submission], job.current_definition_id) else None


def _collect_recipient_page(job: ConsentPublicationNoticeJob) -> None:
    """Stage one bounded page of HMAC/contact/submission metadata, never addresses."""
    if not _job_definitions_are_eligible(job):
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(
            status=ConsentPublicationNoticeJob.Status.COMPLETED,
            claimed_at=None,
        )
        return
    page = list(_base_candidates(job)[:COLLECTION_PAGE_SIZE])
    if not page:
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(
            status=ConsentPublicationNoticeJob.Status.SENDING,
            claimed_at=None,
        )
        return
    eligible_ids = _eligible_requirements(page, job.current_definition_id)
    recipient_rows = []
    for submission in page:
        contact = submission.guardian_contact
        digest = submission.guardian_recipient_digest
        if (
            submission.pk in eligible_ids
            and contact is not None
            and contact.profile_id == submission.profile_id
            and contact.verification_basis.strip()
            and digest
            and consent_recipient_matches(contact.email, digest)
        ):
            recipient_rows.append(
                ConsentPublicationNoticeRecipient(
                    job_id=job.pk,
                    submission_id=submission.pk,
                    contact_id=contact.pk,
                    recipient_digest=digest,
                )
            )
    if recipient_rows:
        ConsentPublicationNoticeRecipient.objects.bulk_create(recipient_rows, ignore_conflicts=True)
    ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(last_submission_id=page[-1].pk)


def _send_pending_recipients(
    job: ConsentPublicationNoticeJob, batch_size: int, claim_token: datetime
) -> tuple[int, int, int, datetime]:
    if not _job_definitions_are_eligible(job):
        ConsentPublicationNoticeRecipient.objects.filter(job=job, status="pending").update(status="skipped")
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(
            status=ConsentPublicationNoticeJob.Status.COMPLETED,
            claimed_at=None,
        )
        return 0, 0, 0, claim_token
    recipients = list(
        ConsentPublicationNoticeRecipient.objects.filter(job=job, status="pending")
        .select_related(
            "contact",
            "submission__profile__participant",
            "submission__profile__family_member__guardian",
        )
        .only(
            "pk",
            "recipient_digest",
            "contact_id",
            "contact__profile_id",
            "contact__email",
            "contact__status",
            "contact__verified_at",
            "contact__verified_by_id",
            "contact__verification_basis",
            "submission_id",
            "submission__profile_id",
            "submission__guardian_recipient_digest",
            "submission__guardian_contact_id",
            "submission__profile__participant_id",
            "submission__profile__participant__birth_date",
            "submission__profile__family_member_id",
            "submission__profile__family_member__birth_date",
            "submission__profile__family_member__guardian_id",
            "submission__profile__family_member__guardian__camp_id",
        )
        .order_by("pk")[:batch_size]
    )
    if not recipients:
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(
            status=ConsentPublicationNoticeJob.Status.COMPLETED,
            claimed_at=None,
        )
        return 0, 0, 0, claim_token

    submissions = [item.submission for item in recipients]
    eligible_submission_ids = _eligible_requirements(submissions, job.current_definition_id)
    deliverable = []
    skipped_ids = []
    for item in recipients:
        contact = item.contact
        submission = item.submission
        try:
            email = normalize_recipient_email(contact.email)
        except ValueError:
            skipped_ids.append(item.pk)
            continue
        if (
            submission.pk not in eligible_submission_ids
            or contact.status != ConsentGuardianContact.Status.VERIFIED
            or contact.verified_at is None
            or contact.verified_by_id is None
            or not contact.verification_basis.strip()
            or contact.profile_id != submission.profile_id
            or submission.guardian_contact_id != contact.pk
            or item.recipient_digest != submission.guardian_recipient_digest
            or not consent_recipient_matches(email, item.recipient_digest)
        ):
            skipped_ids.append(item.pk)
            continue
        deliverable.append((item, email))

    configuration = EmailConfiguration.load()
    connection = (
        _smtp_connection(configuration) if deliverable and is_email_configuration_usable(configuration) else None
    )
    failed_ids = []
    sent_ids = []
    lost_claim = False
    if connection is not None:
        try:
            for item, _email in deliverable:
                next_claim = timezone.now()
                with transaction.atomic():
                    claimed_job = ConsentPublicationNoticeJob.objects.filter(
                        pk=job.pk,
                        claimed_at=claim_token,
                        claimed_at__gte=next_claim - JOB_LEASE,
                    ).update(claimed_at=next_claim)
                    if not claimed_job:
                        lost_claim = True
                        break
                    claimed_recipient = ConsentPublicationNoticeRecipient.objects.filter(
                        pk=item.pk, job_id=job.pk, status=ConsentPublicationNoticeRecipient.Status.PENDING
                    ).update(status=ConsentPublicationNoticeRecipient.Status.SENDING, updated_at=next_claim)
                    if not claimed_recipient:
                        claim_token = next_claim
                        continue
                claim_token = next_claim
                current_email = _current_eligible_address(item, job)
                if current_email is None:
                    ConsentPublicationNoticeRecipient.objects.filter(pk=item.pk).update(status="skipped")
                    skipped_ids.append(item.pk)
                    continue
                message = EmailMultiAlternatives(
                    subject=NOTICE_SUBJECT,
                    body=NOTICE_BODY,
                    from_email=configuration.from_email,
                    to=[current_email],
                    reply_to=[configuration.reply_to] if configuration.reply_to else None,
                    connection=connection,
                )
                message.attach_alternative(f"<p>{escape(NOTICE_BODY)}</p>", "text/html")
                try:
                    _check_recipient(current_email, configuration)
                    if message.send(fail_silently=False) == 1:
                        ConsentPublicationNoticeRecipient.objects.filter(pk=item.pk).update(status="sent")
                        sent_ids.append(item.pk)
                    else:
                        ConsentPublicationNoticeRecipient.objects.filter(pk=item.pk).update(status="failed")
                        failed_ids.append(item.pk)
                except (smtplib.SMTPException, OSError):
                    ConsentPublicationNoticeRecipient.objects.filter(pk=item.pk).update(status="failed")
                    failed_ids.append(item.pk)
        finally:
            close = getattr(connection, "close", None)
            if close is not None:
                close()
    else:
        for item, _email in deliverable:
            next_claim = timezone.now()
            with transaction.atomic():
                claimed_job = ConsentPublicationNoticeJob.objects.filter(
                    pk=job.pk,
                    claimed_at=claim_token,
                    claimed_at__gte=next_claim - JOB_LEASE,
                ).update(claimed_at=next_claim)
                if not claimed_job:
                    lost_claim = True
                    break
                claimed_recipient = ConsentPublicationNoticeRecipient.objects.filter(
                    pk=item.pk, job_id=job.pk, status=ConsentPublicationNoticeRecipient.Status.PENDING
                ).update(status=ConsentPublicationNoticeRecipient.Status.SENDING, updated_at=next_claim)
                if claimed_recipient:
                    current_email = _current_eligible_address(item, job)
                    if current_email is None:
                        ConsentPublicationNoticeRecipient.objects.filter(pk=item.pk).update(status="skipped")
                        skipped_ids.append(item.pk)
                    else:
                        ConsentPublicationNoticeRecipient.objects.filter(pk=item.pk).update(status="failed")
                        failed_ids.append(item.pk)
            claim_token = next_claim

    if failed_ids:
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(
            failed_deliveries=F("failed_deliveries") + len(failed_ids)
        )
        logger.warning("Consent publication notice delivery failed for %d recipient(s).", len(failed_ids))
    if skipped_ids and not lost_claim:
        ConsentPublicationNoticeRecipient.objects.filter(pk__in=skipped_ids).update(status="skipped")
    if not lost_claim and not ConsentPublicationNoticeRecipient.objects.filter(job=job, status="pending").exists():
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk).update(
            status=ConsentPublicationNoticeJob.Status.COMPLETED,
            claimed_at=None,
        )
    return len(sent_ids), len(failed_ids), len(skipped_ids), claim_token


def process_consent_publication_notices(
    *, job_batch_size: int = DEFAULT_JOB_BATCH_SIZE, recipient_batch_size: int = DEFAULT_RECIPIENT_BATCH_SIZE
) -> PublicationNoticeResult:
    """Advance a bounded number of jobs/pages, with expiring claims across workers."""
    if not 1 <= job_batch_size <= 100 or not 1 <= recipient_batch_size <= 100:
        raise ValueError("Publication notice worker batch sizes must be between 1 and 100.")
    now = timezone.now()
    available = Q(claimed_at__isnull=True) | Q(claimed_at__lt=now - JOB_LEASE)
    job_ids = list(
        ConsentPublicationNoticeJob.objects.filter(
            status__in=[ConsentPublicationNoticeJob.Status.COLLECTING, ConsentPublicationNoticeJob.Status.SENDING]
        )
        .filter(available)
        .order_by("updated_at", "pk")
        .values_list("pk", flat=True)[:job_batch_size]
    )
    sent = failed = skipped = claimed = 0
    for job_id in job_ids:
        claim_time = timezone.now()
        with transaction.atomic():
            job = ConsentPublicationNoticeJob.objects.select_for_update().filter(pk=job_id).first()
            if job is None or (job.claimed_at and job.claimed_at >= claim_time - JOB_LEASE):
                continue
            job.claimed_at = claim_time
            job.save(update_fields=["claimed_at", "updated_at"])
            stale_sending = ConsentPublicationNoticeRecipient.objects.filter(
                job=job,
                status=ConsentPublicationNoticeRecipient.Status.SENDING,
                updated_at__lt=claim_time - JOB_LEASE,
            ).update(status=ConsentPublicationNoticeRecipient.Status.FAILED)
            if stale_sending:
                job.failed_deliveries += stale_sending
                job.save(update_fields=["failed_deliveries", "updated_at"])
        claimed += 1
        job.refresh_from_db()
        assert job.claimed_at is not None
        claim_token = job.claimed_at
        if job.status == ConsentPublicationNoticeJob.Status.COLLECTING:
            _collect_recipient_page(job)
        elif job.status == ConsentPublicationNoticeJob.Status.SENDING:
            batch_sent, batch_failed, batch_skipped, claim_token = _send_pending_recipients(
                job, recipient_batch_size, claim_token
            )
            sent += batch_sent
            failed += batch_failed
            skipped += batch_skipped
        ConsentPublicationNoticeJob.objects.filter(pk=job.pk, claimed_at=claim_token).update(claimed_at=None)
    return PublicationNoticeResult(claimed, sent, failed, skipped)
