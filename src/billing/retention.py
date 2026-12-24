"""Data retention, sensitive artifact cleanup, and GDPR participant anonymization services."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.exceptions import ObjectDoesNotExist
from django.core.management import call_command
from django.db import transaction
from django.db.models import Exists, OuterRef, Q, Subquery
from django.utils import timezone

from .models import (
    AccountRecoveryDeliveryRequest,
    AccountRecoveryToken,
    AttendanceDay,
    EmailBatch,
    EmailDelivery,
    LoginEmailChangeAttempt,
    LoginEmailChangeLock,
    LoginEmailChangeRequest,
    Participant,
    ParticipantBookingLink,
    ParticipantFamilyMember,
    ParticipantFamilyMemberPin,
    ParticipantPin,
    PushMessage,
    PushSubscription,
    Settlement,
)
from .operator_policy import retention_policy
from .recovery_tokens import RECOVERY_ARTIFACT_RETENTION

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailRetentionCleanupResult:
    """Summarize email attachment clearing and expired outbox record deletions."""

    cleared_attachments: int = 0
    deleted_deliveries: int = 0
    deleted_batches: int = 0


@dataclass(frozen=True)
class SensitiveRecordsCleanupResult:
    """Summarize one complete retention cleanup run across transient sensitive records."""

    cleared_email_attachments: int = 0
    deleted_email_deliveries: int = 0
    deleted_email_batches: int = 0
    deleted_recovery_tokens: int = 0
    deleted_recovery_requests: int = 0
    deleted_email_change_requests: int = 0
    deleted_archived_push_subscriptions: int = 0
    expired_sessions_found: int = 0
    sessions_cleared: bool = False


@dataclass(frozen=True)
class ParticipantAnonymizationResult:
    """Summarize one GDPR anonymization pass over long-archived participants."""

    eligible: int = 0
    anonymized: int = 0
    already_anonymized: int = 0
    family_members_anonymized: int = 0
    push_subscriptions_deleted: int = 0
    recovery_tokens_deleted: int = 0
    booking_links_deleted: int = 0
    attendance_comments_cleared: int = 0


def cleanup_email_deliveries(
    *,
    now: datetime | None = None,
    retention_days: int | None = None,
    dry_run: bool = False,
) -> EmailRetentionCleanupResult:
    """Delete expired terminal email deliveries and clear leftover terminal attachments.

    Args:
        now: Reference timestamp for retention cutoffs; defaults to ``timezone.now()``.
        retention_days: Days to retain terminal deliveries; defaults to ``EMAIL_DELIVERY_RETENTION_DAYS``.
        dry_run: When ``True``, compute and return counts without mutating the database.

    Returns:
        Counts of cleared attachments, deleted deliveries, and deleted empty old batches.

    Raises:
        ValueError: If the effective retention period is less than 1 day.
    """
    cleanup_time = now or timezone.now()
    effective_days = retention_policy().email_days if retention_days is None else retention_days
    if effective_days < 1:
        raise ValueError("retention_days must be at least 1.")

    terminal_statuses = (EmailDelivery.Status.SENT, EmailDelivery.Status.FAILED)
    cutoff = cleanup_time - timedelta(days=effective_days)
    expired_deliveries_qs = EmailDelivery.objects.filter(status__in=terminal_statuses).filter(
        Q(sent_at__lt=cutoff) | Q(sent_at__isnull=True, updated_at__lt=cutoff)
    )
    if dry_run:
        deleted_deliveries = expired_deliveries_qs.count()
        cleared_attachments = (
            EmailDelivery.objects.filter(
                status__in=terminal_statuses,
                attachment_content__isnull=False,
            )
            .exclude(pk__in=expired_deliveries_qs.values("pk"))
            .count()
        )
        has_remaining_delivery = Exists(
            EmailDelivery.objects.filter(batch_id=OuterRef("pk")).exclude(pk__in=expired_deliveries_qs.values("pk"))
        )
        deleted_batches = (
            EmailBatch.objects.filter(created_at__lt=cutoff)
            .annotate(has_remaining_delivery=has_remaining_delivery)
            .filter(has_remaining_delivery=False)
            .count()
        )
        return EmailRetentionCleanupResult(
            cleared_attachments=cleared_attachments,
            deleted_deliveries=deleted_deliveries,
            deleted_batches=deleted_batches,
        )

    with transaction.atomic():
        # Also capture legacy SENT rows that might have been written by an older worker.
        latest_expired_send = Subquery(
            expired_deliveries_qs.filter(settlement_id=OuterRef("pk"), status=EmailDelivery.Status.SENT)
            .order_by("-pk")
            .values("pk")[:1]
        )
        Settlement.objects.annotate(latest_expired_send=latest_expired_send).filter(
            latest_expired_send__isnull=False,
        ).filter(
            Q(last_sent_email_delivery_id__isnull=True) | Q(last_sent_email_delivery_id__lt=latest_expired_send)
        ).update(last_sent_email_delivery_id=latest_expired_send)
        _, deleted_delivery_counts = expired_deliveries_qs.delete()
        deleted_deliveries = deleted_delivery_counts.get(EmailDelivery._meta.label, 0)
        cleared_attachments = EmailDelivery.objects.filter(
            status__in=terminal_statuses,
            attachment_content__isnull=False,
        ).update(attachment_content=None, updated_at=cleanup_time)
        _, deleted_batch_counts = EmailBatch.objects.filter(
            deliveries__isnull=True,
            created_at__lt=cutoff,
        ).delete()
        deleted_batches = deleted_batch_counts.get(EmailBatch._meta.label, 0)

    return EmailRetentionCleanupResult(
        cleared_attachments=cleared_attachments,
        deleted_deliveries=deleted_deliveries,
        deleted_batches=deleted_batches,
    )


def cleanup_sensitive_records(
    *,
    now: datetime | None = None,
    email_retention_days: int | None = None,
    recovery_request_ttl_hours: int | None = None,
    include_sessions: bool = True,
    dry_run: bool = False,
) -> SensitiveRecordsCleanupResult:
    """Clean up expired email artifacts, recovery records, archived push devices, and sessions.

    Args:
        now: Reference timestamp for retention cutoffs; defaults to ``timezone.now()``.
        email_retention_days: Days to retain terminal email deliveries; defaults to ``EMAIL_DELIVERY_RETENTION_DAYS``.
        recovery_request_ttl_hours: Hours to retain recovery delivery requests; defaults to
            ``ACCOUNT_RECOVERY_REQUEST_TTL_HOURS``.
        include_sessions: Whether to inspect and clear expired Django database sessions.
        dry_run: When ``True``, report counts without mutating the database.

    Returns:
        Aggregated counts of cleaned or eligible records without any PII.

    Raises:
        ValueError: If ``email_retention_days`` or ``recovery_request_ttl_hours`` is less than 1.
    """
    cleanup_time = now or timezone.now()
    if email_retention_days is None or recovery_request_ttl_hours is None:
        policy = retention_policy()
        if email_retention_days is None:
            email_retention_days = policy.email_days
        if recovery_request_ttl_hours is None:
            recovery_request_ttl_hours = policy.recovery_hours
    effective_email_days = email_retention_days
    if effective_email_days < 1:
        raise ValueError("email_retention_days must be at least 1.")

    effective_ttl_hours = recovery_request_ttl_hours
    if effective_ttl_hours < 1:
        raise ValueError("recovery_request_ttl_hours must be at least 1.")

    recovery_token_candidates = (
        AccountRecoveryToken.objects.annotate(
            has_active_email=Exists(
                EmailDelivery.objects.filter(
                    account_recovery_id=OuterRef("pk"),
                    status__in=[EmailDelivery.Status.PENDING, EmailDelivery.Status.PROCESSING],
                )
            ),
            has_active_push=Exists(
                PushMessage.objects.filter(
                    account_recovery_id=OuterRef("pk"),
                    status__in=[PushMessage.Status.PENDING, PushMessage.Status.PROCESSING],
                )
            ),
        )
        .filter(has_active_email=False, has_active_push=False)
        .filter(
            Q(used_at__isnull=False)
            | Q(expires_at__lte=cleanup_time)
            | Q(
                token_digest__isnull=True,
                expires_at__isnull=True,
                updated_at__lt=cleanup_time - RECOVERY_ARTIFACT_RETENTION,
            )
        )
    )
    email_change_candidates = (
        LoginEmailChangeRequest.objects.annotate(
            has_active_email=Exists(
                EmailDelivery.objects.filter(
                    login_email_change_id=OuterRef("pk"),
                    status__in=[EmailDelivery.Status.PENDING, EmailDelivery.Status.PROCESSING],
                )
            ),
        )
        .filter(has_active_email=False)
        .filter(
            Q(used_at__isnull=False)
            | Q(cancelled_at__isnull=False)
            | Q(expires_at__lte=cleanup_time)
            | Q(
                token_digest__isnull=True,
                expires_at__isnull=True,
                updated_at__lt=cleanup_time - RECOVERY_ARTIFACT_RETENTION,
            )
        )
    )
    attempt_window = max(
        int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_REQUEST_WINDOW_SECONDS", 900)),
        int(getattr(settings, "ACCOUNT_EMAIL_CHANGE_REAUTH_WINDOW_SECONDS", 300)),
    )
    stale_email_change_attempts_qs = LoginEmailChangeAttempt.objects.filter(
        updated_at__lt=cleanup_time - timedelta(seconds=attempt_window)
    )
    request_cutoff = cleanup_time - timedelta(hours=effective_ttl_hours)
    stale_requests_qs = AccountRecoveryDeliveryRequest.objects.filter(created_at__lte=request_cutoff)
    archived_subscriptions_qs = PushSubscription.objects.filter(
        Q(participant__archived_at__isnull=False) | Q(family_member__guardian__archived_at__isnull=False)
    )
    expired_sessions_found = Session.objects.filter(expire_date__lt=cleanup_time).count() if include_sessions else 0

    if dry_run:
        email_result = cleanup_email_deliveries(
            now=cleanup_time,
            retention_days=effective_email_days,
            dry_run=True,
        )
        result = SensitiveRecordsCleanupResult(
            cleared_email_attachments=email_result.cleared_attachments,
            deleted_email_deliveries=email_result.deleted_deliveries,
            deleted_email_batches=email_result.deleted_batches,
            deleted_recovery_tokens=recovery_token_candidates.count(),
            deleted_recovery_requests=stale_requests_qs.count(),
            deleted_email_change_requests=email_change_candidates.count(),
            deleted_archived_push_subscriptions=archived_subscriptions_qs.count(),
            expired_sessions_found=expired_sessions_found,
            sessions_cleared=False,
        )
    else:
        sessions_cleared = False
        with transaction.atomic():
            LoginEmailChangeLock.objects.get_or_create(pk=1)
            LoginEmailChangeLock.objects.select_for_update().get(pk=1)
            email_result = cleanup_email_deliveries(
                now=cleanup_time,
                retention_days=effective_email_days,
                dry_run=False,
            )
            email_change_ids = list(
                email_change_candidates.order_by("pk").select_for_update().values_list("pk", flat=True)
            )
            if email_change_ids:
                LoginEmailChangeRequest.objects.filter(pk__in=email_change_ids).delete()
            EmailBatch.objects.filter(
                kind=EmailBatch.Kind.EMAIL_CHANGE,
                deliveries__isnull=True,
            ).delete()
            stale_email_change_attempts_qs.delete()
            recovery_ids = list(
                recovery_token_candidates.order_by("pk").select_for_update().values_list("pk", flat=True)
            )
            if recovery_ids:
                AccountRecoveryToken.objects.filter(pk__in=recovery_ids).delete()
            EmailBatch.objects.filter(
                kind=EmailBatch.Kind.ACCOUNT_RECOVERY,
                deliveries__isnull=True,
            ).delete()
            stale_request_ids = list(stale_requests_qs.order_by("pk").select_for_update().values_list("pk", flat=True))
            if stale_request_ids:
                AccountRecoveryDeliveryRequest.objects.filter(pk__in=stale_request_ids).delete()
            _, deleted_sub_counts = archived_subscriptions_qs.delete()
            deleted_archived_push_subscriptions = deleted_sub_counts.get(PushSubscription._meta.label, 0)
            if include_sessions:
                call_command("clearsessions")
                sessions_cleared = True

        result = SensitiveRecordsCleanupResult(
            cleared_email_attachments=email_result.cleared_attachments,
            deleted_email_deliveries=email_result.deleted_deliveries,
            deleted_email_batches=email_result.deleted_batches,
            deleted_recovery_tokens=len(recovery_ids),
            deleted_recovery_requests=len(stale_request_ids),
            deleted_email_change_requests=len(email_change_ids),
            deleted_archived_push_subscriptions=deleted_archived_push_subscriptions,
            expired_sessions_found=expired_sessions_found,
            sessions_cleared=sessions_cleared,
        )

    logger.info(
        "sensitive_records_cleanup",
        extra={
            "dry_run": dry_run,
            "cleared_email_attachments": result.cleared_email_attachments,
            "deleted_email_deliveries": result.deleted_email_deliveries,
            "deleted_email_batches": result.deleted_email_batches,
            "deleted_recovery_tokens": result.deleted_recovery_tokens,
            "deleted_recovery_requests": result.deleted_recovery_requests,
            "deleted_email_change_requests": result.deleted_email_change_requests,
            "deleted_archived_push_subscriptions": result.deleted_archived_push_subscriptions,
            "expired_sessions_found": result.expired_sessions_found,
            "sessions_cleared": result.sessions_cleared,
        },
    )
    return result


def _participant_pin(participant: Participant) -> ParticipantPin | None:
    try:
        return participant.pin
    except ObjectDoesNotExist:
        return None


def _family_member_pin(member: ParticipantFamilyMember) -> ParticipantFamilyMemberPin | None:
    try:
        return member.pin
    except ObjectDoesNotExist:
        return None


def _pin_needs_reset(pin: ParticipantPin | ParticipantFamilyMemberPin) -> bool:
    return bool(pin.pin_hash or not pin.must_set_pin or pin.failed_attempts != 0 or pin.locked_until is not None)


def _participant_fields_dirty(participant: Participant) -> bool:
    return (
        participant.first_name != "Anonymisiert"
        or participant.last_name != f"Teilnehmer #{participant.pk}"
        or participant.email != ""
        or participant.phone != ""
        or participant.birth_date is not None
        or participant.postal_code != ""
        or participant.gender != ""
        or participant.notes != ""
    )


def _family_member_fields_dirty(member: ParticipantFamilyMember) -> bool:
    return (
        member.first_name != "Anonymisiert"
        or member.last_name != f"Familienmitglied #{member.pk}"
        or member.email != ""
        or member.phone != ""
        or member.birth_date is not None
        or member.postal_code != ""
        or member.gender != ""
    )


def anonymize_archived_participants(
    *,
    now: datetime | None = None,
    older_than_days: int = 365,
    camp_id: int | None = None,
    dry_run: bool = False,
) -> ParticipantAnonymizationResult:
    """Anonymize PII of archived participants past the retention threshold while keeping financial records.

    Args:
        now: Reference timestamp for the archive age cutoff; defaults to ``timezone.now()``.
        older_than_days: Minimum age in days since ``archived_at`` (must be >= 0).
        camp_id: Optional camp ID filter to restrict anonymization to one camp.
        dry_run: When ``True``, count eligible and already anonymized records without modifying the DB.

    Returns:
        Aggregated counts of processed records without any PII.

    Raises:
        ValueError: If ``older_than_days`` is negative.
    """
    if older_than_days < 0:
        raise ValueError("older_than_days must be at least 0.")

    cleanup_time = now or timezone.now()
    cutoff = cleanup_time - timedelta(days=older_than_days)
    participants_qs = Participant.objects.filter(
        archived_at__isnull=False,
        archived_at__lte=cutoff,
    )
    if camp_id is not None:
        participants_qs = participants_qs.filter(camp_id=camp_id)

    participants = list(
        participants_qs.select_related("pin").prefetch_related("family_members", "family_members__pin").order_by("pk")
    )
    participant_ids = [participant.pk for participant in participants]

    push_sub_participant_ids: set[int] = set()
    recovery_token_participant_ids: set[int] = set()
    booking_link_participant_ids: set[int] = set()
    attendance_comment_participant_ids: set[int] = set()
    if participant_ids:
        push_sub_participant_ids = set(
            PushSubscription.objects.filter(participant_id__in=participant_ids).values_list("participant_id", flat=True)
        ) | set(
            PushSubscription.objects.filter(family_member__guardian_id__in=participant_ids).values_list(
                "family_member__guardian_id", flat=True
            )
        )
        recovery_token_participant_ids = set(
            AccountRecoveryToken.objects.filter(participant_id__in=participant_ids).values_list(
                "participant_id", flat=True
            )
        ) | set(
            AccountRecoveryToken.objects.filter(family_member__guardian_id__in=participant_ids).values_list(
                "family_member__guardian_id", flat=True
            )
        )
        booking_link_participant_ids = set(
            ParticipantBookingLink.objects.filter(inviter_id__in=participant_ids).values_list("inviter_id", flat=True)
        ) | set(
            ParticipantBookingLink.objects.filter(invitee_id__in=participant_ids).values_list("invitee_id", flat=True)
        )
        attendance_comment_participant_ids = set(
            AttendanceDay.objects.filter(participant_id__in=participant_ids)
            .exclude(comment="")
            .values_list("participant_id", flat=True)
        ) | set(
            AttendanceDay.objects.filter(family_member__guardian_id__in=participant_ids)
            .exclude(comment="")
            .values_list("family_member__guardian_id", flat=True)
        )

    eligible = 0
    anonymized = 0
    already_anonymized = 0
    family_members_anonymized = 0
    push_subscriptions_deleted = 0
    recovery_tokens_deleted = 0
    booking_links_deleted = 0
    attendance_comments_cleared = 0

    for participant in participants:
        participant_pin = _participant_pin(participant)
        pin_dirty = participant_pin is not None and _pin_needs_reset(participant_pin)
        family_members = list(participant.family_members.all())
        family_dirty = any(
            _family_member_fields_dirty(member)
            or ((member_pin := _family_member_pin(member)) is not None and _pin_needs_reset(member_pin))
            for member in family_members
        )
        is_already_anonymized = (
            not _participant_fields_dirty(participant)
            and not pin_dirty
            and not family_dirty
            and participant.pk not in push_sub_participant_ids
            and participant.pk not in recovery_token_participant_ids
            and participant.pk not in booking_link_participant_ids
            and participant.pk not in attendance_comment_participant_ids
        )
        if is_already_anonymized:
            already_anonymized += 1
            continue

        eligible += 1
        if dry_run:
            continue

        with transaction.atomic():
            locked_participant = (
                Participant.objects.select_for_update()
                .filter(pk=participant.pk, archived_at__isnull=False, archived_at__lte=cutoff)
                .first()
            )
            if locked_participant is None:
                continue

            if _participant_fields_dirty(locked_participant):
                locked_participant.first_name = "Anonymisiert"
                locked_participant.last_name = f"Teilnehmer #{locked_participant.pk}"
                locked_participant.email = ""
                locked_participant.phone = ""
                locked_participant.birth_date = None
                locked_participant.postal_code = ""
                locked_participant.gender = ""
                locked_participant.notes = ""
                locked_participant.save(
                    update_fields=[
                        "first_name",
                        "last_name",
                        "email",
                        "phone",
                        "birth_date",
                        "postal_code",
                        "gender",
                        "notes",
                        "updated_at",
                    ]
                )

            locked_pin = ParticipantPin.objects.select_for_update().filter(participant_id=locked_participant.pk).first()
            if locked_pin is not None and _pin_needs_reset(locked_pin):
                locked_pin.reset_pin(changed_by=None)
                locked_pin.save(
                    update_fields=[
                        "pin_hash",
                        "must_set_pin",
                        "failed_attempts",
                        "locked_until",
                        "changed_by",
                        "updated_at",
                    ]
                )

            locked_members = list(
                ParticipantFamilyMember.objects.select_for_update()
                .filter(guardian_id=locked_participant.pk)
                .order_by("pk")
            )
            for member in locked_members:
                member_fields_dirty = _family_member_fields_dirty(member)
                locked_member_pin = (
                    ParticipantFamilyMemberPin.objects.select_for_update().filter(family_member_id=member.pk).first()
                )
                member_pin_dirty = locked_member_pin is not None and _pin_needs_reset(locked_member_pin)
                if member_fields_dirty:
                    # Keep ParticipantFamilyMember.is_active intact so historical family_camp_flat_lines()
                    # settlement and balance calculations stay unchanged. Login, push, and account recovery
                    # remain impossible because the guardian is archived, the member PIN is reset, PII is
                    # scrubbed, and PushSubscriptions / AccountRecoveryTokens are deleted.
                    member.first_name = "Anonymisiert"
                    member.last_name = f"Familienmitglied #{member.pk}"
                    member.email = ""
                    member.phone = ""
                    member.birth_date = None
                    member.postal_code = ""
                    member.gender = ""
                    member.save(
                        update_fields=[
                            "first_name",
                            "last_name",
                            "email",
                            "phone",
                            "birth_date",
                            "postal_code",
                            "gender",
                            "updated_at",
                        ]
                    )
                if locked_member_pin is not None and member_pin_dirty:
                    locked_member_pin.reset_pin()
                    locked_member_pin.save(
                        update_fields=[
                            "pin_hash",
                            "must_set_pin",
                            "failed_attempts",
                            "locked_until",
                            "updated_at",
                        ]
                    )
                if member_fields_dirty or member_pin_dirty:
                    family_members_anonymized += 1

            _, deleted_token_counts = AccountRecoveryToken.objects.filter(
                Q(participant_id=locked_participant.pk) | Q(family_member__guardian_id=locked_participant.pk)
            ).delete()
            tokens_deleted = deleted_token_counts.get(AccountRecoveryToken._meta.label, 0)
            recovery_tokens_deleted += tokens_deleted
            if tokens_deleted:
                EmailBatch.objects.filter(
                    kind=EmailBatch.Kind.ACCOUNT_RECOVERY,
                    deliveries__isnull=True,
                ).delete()

            _, deleted_sub_counts = PushSubscription.objects.filter(
                Q(participant_id=locked_participant.pk) | Q(family_member__guardian_id=locked_participant.pk)
            ).delete()
            push_subscriptions_deleted += deleted_sub_counts.get(PushSubscription._meta.label, 0)

            _, deleted_link_counts = ParticipantBookingLink.objects.filter(
                Q(inviter_id=locked_participant.pk) | Q(invitee_id=locked_participant.pk)
            ).delete()
            booking_links_deleted += deleted_link_counts.get(ParticipantBookingLink._meta.label, 0)

            attendance_comments_cleared += (
                AttendanceDay.objects.filter(
                    Q(participant_id=locked_participant.pk) | Q(family_member__guardian_id=locked_participant.pk)
                )
                .exclude(comment="")
                .update(comment="", updated_at=cleanup_time)
            )
            anonymized += 1

    result = ParticipantAnonymizationResult(
        eligible=eligible,
        anonymized=anonymized,
        already_anonymized=already_anonymized,
        family_members_anonymized=family_members_anonymized,
        push_subscriptions_deleted=push_subscriptions_deleted,
        recovery_tokens_deleted=recovery_tokens_deleted,
        booking_links_deleted=booking_links_deleted,
        attendance_comments_cleared=attendance_comments_cleared,
    )
    logger.info(
        "archived_participants_anonymized",
        extra={
            "dry_run": dry_run,
            "older_than_days": older_than_days,
            "camp_id": camp_id,
            "eligible": result.eligible,
            "anonymized": result.anonymized,
            "already_anonymized": result.already_anonymized,
            "family_members_anonymized": result.family_members_anonymized,
            "push_subscriptions_deleted": result.push_subscriptions_deleted,
            "recovery_tokens_deleted": result.recovery_tokens_deleted,
            "booking_links_deleted": result.booking_links_deleted,
            "attendance_comments_cleared": result.attendance_comments_cleared,
        },
    )
    return result
