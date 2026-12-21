import logging
import smtplib
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.core import mail
from django.core.mail import get_connection
from django.core.management import CommandError, call_command
from django.urls import reverse
from django.utils import timezone

from billing.email_delivery import (
    EmailDeliveryResult,
    queue_account_recovery_email,
    queue_information_email_batch,
    queue_settlement_email_batch,
    send_due_email_deliveries,
)
from billing.forms import KioskLoginForm
from billing.models import (
    AccountRecoveryDeliveryRequest,
    AccountRecoveryToken,
    AttendanceDay,
    Charge,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
    Expense,
    ParticipantBookingLink,
    ParticipantFamilyMember,
    Payment,
    PriceRule,
    PushSubscription,
    Settlement,
)
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from billing.recovery_tokens import cleanup_account_recovery_artifacts, create_account_recovery_token
from billing.retention import (
    EmailRetentionCleanupResult,
    anonymize_archived_participants,
    cleanup_email_deliveries,
)
from billing.services import calculate_participant_settlement, create_settlement_run
from tests.factories import (
    CampFactory,
    ChargeFactory,
    ExpenseFactory,
    ParticipantFactory,
    ParticipantFamilyMemberFactory,
    PaymentFactory,
    SuperUserFactory,
    UserFactory,
)


def _enable_smtp_configuration() -> EmailConfiguration:
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.port = 587
    configuration.username = "mailer"
    configuration.set_password("smtp-secret")
    configuration.from_name = "Fliegerlager"
    configuration.from_email = "lager@example.test"
    configuration.save()
    return configuration


def _queue_settlement_delivery():
    admin = SuperUserFactory()
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="ada@example.test")
    ChargeFactory(participant=participant, unit_price=Decimal("25.00"))
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    _enable_smtp_configuration()
    batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Im Anhang findest du deine Abrechnung.",
        created_by=admin,
    )
    return batch.deliveries.get()


@pytest.mark.django_db
def test_settlement_email_clears_attachment_content_after_send_while_preserving_audit_fields():
    delivery = _queue_settlement_delivery()
    frozen_attachment = bytes(delivery.attachment_content or b"")
    expected_filename = delivery.attachment_filename
    expected_sha256 = delivery.attachment_sha256
    assert frozen_attachment.startswith(b"%PDF-")

    result = send_due_email_deliveries(
        connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    delivery.refresh_from_db()
    assert result == EmailDeliveryResult(sent=1, retried=0, failed=0)
    assert len(mail.outbox) == 1
    attachment = mail.outbox[0].attachments[0]
    assert attachment.filename == expected_filename
    assert attachment.mimetype == "application/pdf"
    assert attachment.content == frozen_attachment
    assert delivery.status == EmailDelivery.Status.SENT
    assert delivery.attachment_content is None
    assert delivery.attachment_filename == expected_filename
    assert delivery.attachment_sha256 == expected_sha256


@pytest.mark.django_db
def test_transient_smtp_error_preserves_attachment_content_until_retry_succeeds():
    delivery = _queue_settlement_delivery()
    frozen_attachment = bytes(delivery.attachment_content or b"")
    expected_filename = delivery.attachment_filename
    expected_sha256 = delivery.attachment_sha256

    with patch(
        "billing.email_delivery._send_delivery",
        side_effect=smtplib.SMTPResponseException(451, b"temporary failure"),
    ):
        first_result = send_due_email_deliveries(connection=object())

    delivery.refresh_from_db()
    assert first_result == EmailDeliveryResult(sent=0, retried=1, failed=0)
    assert delivery.status == EmailDelivery.Status.PENDING
    assert bytes(delivery.attachment_content or b"") == frozen_attachment
    assert delivery.attachment_filename == expected_filename
    assert delivery.attachment_sha256 == expected_sha256

    EmailDelivery.objects.filter(pk=delivery.pk).update(next_attempt_at=timezone.now() - timedelta(seconds=1))
    retry_result = send_due_email_deliveries(
        connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    delivery.refresh_from_db()
    assert retry_result == EmailDeliveryResult(sent=1, retried=0, failed=0)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].attachments[0].content == frozen_attachment
    assert delivery.status == EmailDelivery.Status.SENT
    assert delivery.attachment_content is None
    assert delivery.attachment_filename == expected_filename
    assert delivery.attachment_sha256 == expected_sha256


@pytest.mark.django_db
def test_permanent_smtp_failure_clears_attachment_content():
    delivery = _queue_settlement_delivery()
    expected_filename = delivery.attachment_filename
    expected_sha256 = delivery.attachment_sha256

    with patch(
        "billing.email_delivery._send_delivery",
        side_effect=smtplib.SMTPResponseException(550, b"recipient rejected"),
    ):
        result = send_due_email_deliveries(connection=object())

    delivery.refresh_from_db()
    assert result == EmailDeliveryResult(sent=0, retried=0, failed=1)
    assert delivery.status == EmailDelivery.Status.FAILED
    assert delivery.last_error_code == "550"
    assert delivery.attachment_content is None
    assert delivery.attachment_filename == expected_filename
    assert delivery.attachment_sha256 == expected_sha256


@pytest.mark.django_db
def test_admin_retry_without_original_pdf_requires_new_preview(client):
    delivery = _queue_settlement_delivery()
    admin = delivery.batch.created_by
    assert admin is not None
    original_hash = delivery.attachment_sha256

    with patch(
        "billing.email_delivery._send_delivery",
        side_effect=smtplib.SMTPResponseException(550, b"recipient rejected"),
    ):
        assert send_due_email_deliveries(connection=object()).failed == 1

    delivery.refresh_from_db()
    assert delivery.attachment_content is None
    client.force_login(admin)

    with patch("billing.email_delivery.settlement_snapshot_pdf_bytes", return_value=b"%PDF-1.7 changed") as regenerate:
        response = client.post(reverse("email-delivery-retry", args=[delivery.pk]), follow=True)
    regenerate.assert_not_called()
    delivery.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.FAILED
    assert delivery.attempts == 1
    assert delivery.last_error_code == "550"
    assert delivery.attachment_content is None
    assert delivery.attachment_sha256 == original_hash
    assert "Bitte eine neue Versandvorschau" in response.content.decode()
    assert delivery.settlement is not None
    assert reverse("settlement-email-compose", args=[delivery.settlement.run_id]) in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("legacy_send", [False, True])
def test_retention_preserves_explicit_resend_confirmation(client, legacy_send):
    delivery = _queue_settlement_delivery()
    assert delivery.settlement is not None
    run = delivery.settlement.run
    assert run is not None
    admin = delivery.batch.created_by
    assert admin is not None
    assert (
        send_due_email_deliveries(connection=get_connection("django.core.mail.backends.locmem.EmailBackend")).sent == 1
    )
    delivery.settlement.refresh_from_db()
    assert delivery.settlement.last_sent_email_delivery_id == delivery.pk
    if legacy_send:
        Settlement.objects.filter(pk=delivery.settlement_id).update(last_sent_email_delivery_id=None)
    cleanup_email_deliveries(now=timezone.now() + timedelta(days=2), retention_days=1)
    delivery.settlement.refresh_from_db()
    assert delivery.settlement.last_sent_email_delivery_id == delivery.pk
    assert not EmailDelivery.objects.filter(pk=delivery.pk).exists()

    client.force_login(admin)
    url = reverse("settlement-email-compose", args=[run.pk])
    data = {"subject": "Abrechnung", "body": "Deine Abrechnung.", "settlements": [str(delivery.settlement_id)]}
    preview = client.post(url, {**data, "action": "preview"})
    assert b"Bereits versendete Rechnungen erneut senden" in preview.content
    confirmation = {**data, "action": "confirm", "preview_token": preview.context["preview_token"]}
    assert client.post(url, confirmation).status_code == 200
    assert EmailDelivery.objects.count() == 0
    assert client.post(url, {**confirmation, "confirm_resend": "yes"}).status_code == 302
    assert EmailDelivery.objects.filter(status=EmailDelivery.Status.PENDING).count() == 1


@pytest.mark.django_db
def test_worker_marks_settlement_delivery_failed_when_frozen_attachment_missing_and_continues_batch(caplog):
    admin = SuperUserFactory()
    camp = CampFactory()
    missing_pdf_participant = ParticipantFactory(
        camp=camp,
        first_name="Klara",
        last_name="Fehlend",
        email="missing-pdf@example.test",
    )
    valid_participant = ParticipantFactory(
        camp=camp,
        first_name="Otto",
        last_name="Gueltig",
        email="valid-pdf@example.test",
    )
    ChargeFactory(participant=missing_pdf_participant, unit_price=Decimal("15.00"))
    ChargeFactory(participant=valid_participant, unit_price=Decimal("20.00"))
    run = create_settlement_run(camp, admin)
    missing_snapshot = run.settlements.get(participant=missing_pdf_participant)
    valid_snapshot = run.settlements.get(participant=valid_participant)
    _enable_smtp_configuration()
    batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[missing_snapshot.pk, valid_snapshot.pk],
        subject="Abrechnung",
        body="Im Anhang findest du deine Abrechnung.",
        created_by=admin,
    )
    broken_delivery = batch.deliveries.get(settlement=missing_snapshot)
    valid_delivery = batch.deliveries.get(settlement=valid_snapshot)
    valid_attachment = bytes(valid_delivery.attachment_content or b"")
    now = timezone.now()
    EmailDelivery.objects.filter(pk=broken_delivery.pk).update(
        attachment_content=None,
        next_attempt_at=now - timedelta(minutes=2),
    )
    EmailDelivery.objects.filter(pk=valid_delivery.pk).update(
        next_attempt_at=now - timedelta(minutes=1),
    )

    with caplog.at_level(logging.WARNING):
        result = send_due_email_deliveries(
            connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
        )

    broken_delivery.refresh_from_db()
    valid_delivery.refresh_from_db()
    assert result == EmailDeliveryResult(sent=1, retried=0, failed=1)
    assert broken_delivery.status == EmailDelivery.Status.FAILED
    assert broken_delivery.attempts == 1
    assert broken_delivery.processing_started_at is None
    assert broken_delivery.last_error_code == "missing_attachment"
    assert broken_delivery.attachment_content is None
    assert valid_delivery.status == EmailDelivery.Status.SENT
    assert valid_delivery.attachment_content is None
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["valid-pdf@example.test"]
    assert mail.outbox[0].attachments[0].content == valid_attachment
    assert "missing-pdf@example.test" not in caplog.text
    assert "Klara" not in caplog.text
    assert "Fehlend" not in caplog.text


@pytest.mark.django_db
def test_account_recovery_delivery_error_marks_failed_and_clears_attachment_content():
    _enable_smtp_configuration()
    user = UserFactory(email="recovery-error@example.test")
    recovery = create_account_recovery_token(kind=AccountRecoveryToken.Kind.USER_PASSWORD, owner=user)
    delivery = queue_account_recovery_email(
        recipient_email=user.email,
        recipient_name="Test User",
        subject="Passwort zurücksetzen",
        body="Link: ACCOUNT_RECOVERY_TOKEN",
        account_recovery=recovery,
    )
    EmailDelivery.objects.filter(pk=delivery.pk).update(attachment_content=b"%PDF-unexpected")
    user.email = "changed@example.test"
    user.save(update_fields=["email"])

    result = send_due_email_deliveries(
        connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    delivery.refresh_from_db()
    assert result == EmailDeliveryResult(sent=0, retried=0, failed=1)
    assert delivery.status == EmailDelivery.Status.FAILED
    assert delivery.last_error_code == "recovery_unavailable"
    assert delivery.attachment_content is None
    assert mail.outbox == []


def test_retention_settings_have_expected_defaults(settings):
    assert settings.EMAIL_DELIVERY_RETENTION_DAYS == 90
    assert settings.ACCOUNT_RECOVERY_REQUEST_TTL_HOURS == 24


@pytest.mark.django_db
def test_cleanup_email_deliveries_dry_run_apply_and_idempotency():
    now = timezone.now()
    old_time = now - timedelta(days=91)
    recent_time = now - timedelta(days=10)
    admin = SuperUserFactory()
    camp = CampFactory()

    expired_only_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Alt ohne Rest",
        body="Text",
        created_by=admin,
    )
    expired_sent = EmailDelivery.objects.create(
        batch=expired_only_batch,
        recipient_email="expired-sent@example.test",
        recipient_names=["Eins"],
        dedupe_key="expired-sent",
        subject="Alt",
        body_text="Text",
        status=EmailDelivery.Status.SENT,
        sent_at=old_time,
        attachment_filename="old.pdf",
        attachment_content=b"%PDF-old-sent",
        attachment_sha256="1" * 64,
    )

    mixed_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Gemischt",
        body="Text",
        created_by=admin,
    )
    expired_failed = EmailDelivery.objects.create(
        batch=mixed_batch,
        recipient_email="expired-failed@example.test",
        recipient_names=["Zwei"],
        dedupe_key="expired-failed",
        subject="Alt fehlgeschlagen",
        body_text="Text",
        status=EmailDelivery.Status.FAILED,
        sent_at=None,
        attachment_filename="failed.pdf",
        attachment_content=b"%PDF-old-failed",
        attachment_sha256="2" * 64,
    )
    recent_sent = EmailDelivery.objects.create(
        batch=mixed_batch,
        recipient_email="recent-sent@example.test",
        recipient_names=["Drei"],
        dedupe_key="recent-sent",
        subject="Neu",
        body_text="Text",
        status=EmailDelivery.Status.SENT,
        sent_at=recent_time,
        attachment_filename="recent.pdf",
        attachment_content=b"%PDF-leftover",
        attachment_sha256="3" * 64,
    )

    active_old_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Aktiv alt",
        body="Text",
        created_by=admin,
    )
    old_pending = EmailDelivery.objects.create(
        batch=active_old_batch,
        recipient_email="old-pending@example.test",
        recipient_names=["Vier"],
        dedupe_key="old-pending",
        subject="Ausstehend",
        body_text="Text",
        status=EmailDelivery.Status.PENDING,
        attachment_filename="pending.pdf",
        attachment_content=b"%PDF-pending",
        attachment_sha256="4" * 64,
    )
    old_processing = EmailDelivery.objects.create(
        batch=active_old_batch,
        recipient_email="old-processing@example.test",
        recipient_names=["Fuenf"],
        dedupe_key="old-processing",
        subject="In Arbeit",
        body_text="Text",
        status=EmailDelivery.Status.PROCESSING,
        attachment_filename="processing.pdf",
        attachment_content=b"%PDF-processing",
        attachment_sha256="5" * 64,
    )

    empty_old_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Leer alt",
        body="Text",
        created_by=admin,
    )
    empty_recent_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Leer neu",
        body="Text",
        created_by=admin,
    )

    EmailBatch.objects.filter(
        pk__in=[expired_only_batch.pk, mixed_batch.pk, active_old_batch.pk, empty_old_batch.pk]
    ).update(
        created_at=old_time,
        updated_at=old_time,
    )
    EmailBatch.objects.filter(pk=empty_recent_batch.pk).update(created_at=recent_time, updated_at=recent_time)
    EmailDelivery.objects.filter(pk__in=[expired_sent.pk, expired_failed.pk, old_pending.pk, old_processing.pk]).update(
        created_at=old_time,
        updated_at=old_time,
    )
    EmailDelivery.objects.filter(pk=recent_sent.pk).update(created_at=recent_time, updated_at=recent_time)

    dry_result = cleanup_email_deliveries(now=now, dry_run=True)

    assert dry_result == EmailRetentionCleanupResult(
        cleared_attachments=1,
        deleted_deliveries=2,
        deleted_batches=2,
    )
    assert EmailDelivery.objects.count() == 5
    assert EmailBatch.objects.count() == 5
    recent_sent.refresh_from_db()
    assert bytes(recent_sent.attachment_content or b"") == b"%PDF-leftover"

    apply_result = cleanup_email_deliveries(now=now, dry_run=False)

    assert apply_result == EmailRetentionCleanupResult(
        cleared_attachments=1,
        deleted_deliveries=2,
        deleted_batches=2,
    )
    assert not EmailDelivery.objects.filter(pk__in=[expired_sent.pk, expired_failed.pk]).exists()
    assert not EmailBatch.objects.filter(pk__in=[expired_only_batch.pk, empty_old_batch.pk]).exists()
    assert EmailBatch.objects.filter(pk__in=[mixed_batch.pk, active_old_batch.pk, empty_recent_batch.pk]).count() == 3

    recent_sent.refresh_from_db()
    assert recent_sent.attachment_content is None
    assert recent_sent.attachment_filename == "recent.pdf"
    assert recent_sent.attachment_sha256 == "3" * 64

    old_pending.refresh_from_db()
    old_processing.refresh_from_db()
    assert bytes(old_pending.attachment_content or b"") == b"%PDF-pending"
    assert bytes(old_processing.attachment_content or b"") == b"%PDF-processing"

    second_result = cleanup_email_deliveries(now=now, dry_run=False)
    assert second_result == EmailRetentionCleanupResult(
        cleared_attachments=0,
        deleted_deliveries=0,
        deleted_batches=0,
    )


@pytest.mark.django_db
def test_cleanup_email_deliveries_uses_custom_retention_and_rejects_invalid_days(settings):
    now = timezone.now()
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="custom-retention@example.test")
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Test",
        body="Nachricht",
        created_by=admin,
    )
    delivery = batch.deliveries.get()
    delivery.status = EmailDelivery.Status.SENT
    delivery.sent_at = now - timedelta(days=8)
    delivery.save(update_fields=["status", "sent_at", "updated_at"])

    settings.EMAIL_DELIVERY_RETENTION_DAYS = 14
    assert cleanup_email_deliveries(now=now, dry_run=False) == EmailRetentionCleanupResult()
    assert EmailDelivery.objects.filter(pk=delivery.pk).exists()

    result = cleanup_email_deliveries(now=now, retention_days=7, dry_run=False)
    assert result == EmailRetentionCleanupResult(cleared_attachments=0, deleted_deliveries=1, deleted_batches=0)
    assert not EmailDelivery.objects.filter(pk=delivery.pk).exists()

    with pytest.raises(ValueError, match="retention_days"):
        cleanup_email_deliveries(retention_days=0)
    with pytest.raises(ValueError, match="retention_days"):
        cleanup_email_deliveries(retention_days=-3)


@pytest.mark.django_db
def test_cleanup_account_recovery_artifacts_deletes_requests_past_24h_ttl_and_keeps_fresh(settings):
    now = timezone.now()
    stale_over_ttl = AccountRecoveryDeliveryRequest.objects.create(identifier="stale-over@example.test")
    stale_boundary = AccountRecoveryDeliveryRequest.objects.create(identifier="stale-boundary@example.test")
    fresh = AccountRecoveryDeliveryRequest.objects.create(identifier="fresh@example.test")

    AccountRecoveryDeliveryRequest.objects.filter(pk=stale_over_ttl.pk).update(
        created_at=now - timedelta(hours=24, seconds=1)
    )
    AccountRecoveryDeliveryRequest.objects.filter(pk=stale_boundary.pk).update(created_at=now - timedelta(hours=24))
    AccountRecoveryDeliveryRequest.objects.filter(pk=fresh.pk).update(created_at=now - timedelta(hours=23, minutes=59))

    deleted_count = cleanup_account_recovery_artifacts(now=now)

    assert deleted_count == 2
    assert not AccountRecoveryDeliveryRequest.objects.filter(pk__in=[stale_over_ttl.pk, stale_boundary.pk]).exists()
    assert AccountRecoveryDeliveryRequest.objects.filter(pk=fresh.pk).exists()

    settings.ACCOUNT_RECOVERY_REQUEST_TTL_HOURS = 12
    AccountRecoveryDeliveryRequest.objects.filter(pk=fresh.pk).update(created_at=now - timedelta(hours=12, seconds=1))
    assert cleanup_account_recovery_artifacts(now=now) == 1
    assert not AccountRecoveryDeliveryRequest.objects.filter(pk=fresh.pk).exists()


@pytest.mark.django_db
def test_run_account_recovery_worker_clears_expired_sessions_and_preserves_unexpired():
    now = timezone.now()
    Session.objects.create(
        session_key="expired-session-key",
        session_data="e30:",
        expire_date=now - timedelta(hours=1),
    )
    Session.objects.create(
        session_key="active-session-key",
        session_data="e30:",
        expire_date=now + timedelta(hours=1),
    )
    output = StringIO()

    call_command("run_account_recovery_worker", stdout=output)

    assert output.getvalue() == (
        "Recovery-Durchlauf abgeschlossen: 0 Anfragen eingeplant, 0 abgelaufene Artefakte entfernt.\n"
    )
    assert not Session.objects.filter(session_key="expired-session-key").exists()
    assert Session.objects.filter(session_key="active-session-key").exists()


@pytest.mark.django_db
@patch(
    "billing.management.commands.run_email_worker.send_due_email_deliveries",
    return_value=EmailDeliveryResult(sent=1, retried=0, failed=0),
)
def test_run_email_worker_runs_retention_cleanup_while_preserving_exact_stdout(send_due):
    old_time = timezone.now() - timedelta(days=91)
    admin = SuperUserFactory()
    camp = CampFactory()
    old_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Alte Info",
        body="Text",
        created_by=admin,
    )
    old_delivery = EmailDelivery.objects.create(
        batch=old_batch,
        recipient_email="old-worker@example.test",
        recipient_names=["Pilot"],
        dedupe_key="old-worker",
        subject="Alte Info",
        body_text="Text",
        status=EmailDelivery.Status.SENT,
        sent_at=old_time,
    )
    EmailBatch.objects.filter(pk=old_batch.pk).update(created_at=old_time, updated_at=old_time)
    EmailDelivery.objects.filter(pk=old_delivery.pk).update(created_at=old_time, updated_at=old_time)
    output = StringIO()

    call_command("run_email_worker", stdout=output)

    send_due.assert_called_once_with()
    assert output.getvalue() == "E-Mail-Durchlauf abgeschlossen: 1 gesendet, 0 erneut eingeplant, 0 fehlgeschlagen.\n"
    assert not EmailDelivery.objects.filter(pk=old_delivery.pk).exists()
    assert not EmailBatch.objects.filter(pk=old_batch.pk).exists()


@pytest.mark.django_db
def test_participant_archive_deletes_participant_and_companion_push_subscriptions_only(client):
    admin = UserFactory()
    admin.groups.add(Group.objects.create(name=ADMIN_GROUP))
    editor = UserFactory()
    editor.groups.add(Group.objects.create(name=EDITOR_GROUP))

    participant = ParticipantFactory(email="archived-target@example.test")
    companion = ParticipantFamilyMemberFactory(
        guardian=participant,
        email="companion-target@example.test",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    other_participant = ParticipantFactory(camp=participant.camp, email="other-active@example.test")
    other_companion = ParticipantFamilyMemberFactory(
        guardian=other_participant,
        email="other-companion@example.test",
        role=ParticipantFamilyMember.Role.COMPANION,
    )

    participant_sub = PushSubscription.objects.create(
        participant=participant,
        endpoint="https://push.example.test/archived-participant",
        p256dh="key",
        auth="auth",
    )
    companion_sub = PushSubscription.objects.create(
        family_member=companion,
        endpoint="https://push.example.test/archived-companion",
        p256dh="key",
        auth="auth",
    )
    other_participant_sub = PushSubscription.objects.create(
        participant=other_participant,
        endpoint="https://push.example.test/other-participant",
        p256dh="key",
        auth="auth",
    )
    other_companion_sub = PushSubscription.objects.create(
        family_member=other_companion,
        endpoint="https://push.example.test/other-companion",
        p256dh="key",
        auth="auth",
    )
    admin_sub = PushSubscription.objects.create(
        user=admin,
        endpoint="https://push.example.test/admin-device",
        p256dh="key",
        auth="auth",
    )

    client.force_login(editor)
    denied = client.post(reverse("participant-archive", args=[participant.pk]))
    assert denied.status_code == 302
    assert PushSubscription.objects.filter(pk__in=[participant_sub.pk, companion_sub.pk]).count() == 2

    client.force_login(admin)
    response = client.post(reverse("participant-archive", args=[participant.pk]))

    participant.refresh_from_db()
    assert response.status_code == 302
    assert participant.archived_at is not None
    assert not PushSubscription.objects.filter(pk__in=[participant_sub.pk, companion_sub.pk]).exists()
    assert (
        PushSubscription.objects.filter(pk__in=[other_participant_sub.pk, other_companion_sub.pk, admin_sub.pk]).count()
        == 3
    )


@pytest.mark.django_db
def test_cleanup_sensitive_records_cli_dry_run_apply_idempotent_and_zero_pii(caplog):
    now = timezone.now()
    old_email_time = now - timedelta(days=95)
    recent_email_time = now - timedelta(days=5)

    admin = SuperUserFactory(email="admin.secret@example.test")
    camp = CampFactory()
    archived_participant = ParticipantFactory(
        camp=camp,
        first_name="Clara",
        last_name="Testpilot",
        email="clara.pilot@example.test",
        phone="+49 151 99988877",
        archived_at=now - timedelta(days=10),
    )
    archived_companion = ParticipantFamilyMemberFactory(
        guardian=archived_participant,
        first_name="Dieter",
        last_name="Begleitpilot",
        email="dieter.begleit@example.test",
        role=ParticipantFamilyMember.Role.COMPANION,
    )
    active_participant = ParticipantFactory(
        camp=camp,
        first_name="Helga",
        last_name="Aktiv",
        email="helga.aktiv@example.test",
    )

    old_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Abgelaufen",
        body="Text",
        created_by=admin,
    )
    expired_delivery = EmailDelivery.objects.create(
        batch=old_batch,
        recipient_email=archived_participant.email,
        recipient_names=[archived_participant.full_name],
        dedupe_key="cli-expired",
        subject="Abgelaufen",
        body_text="Text",
        status=EmailDelivery.Status.SENT,
        sent_at=old_email_time,
    )
    recent_batch = EmailBatch.objects.create(
        camp=camp,
        kind=EmailBatch.Kind.INFORMATION,
        subject="Aktuell",
        body="Text",
        created_by=admin,
    )
    recent_delivery = EmailDelivery.objects.create(
        batch=recent_batch,
        recipient_email=active_participant.email,
        recipient_names=[active_participant.full_name],
        dedupe_key="cli-recent",
        subject="Aktuell",
        body_text="Text",
        status=EmailDelivery.Status.SENT,
        sent_at=recent_email_time,
        attachment_filename="invoice.pdf",
        attachment_content=b"%PDF-leftover",
        attachment_sha256="6" * 64,
    )
    EmailBatch.objects.filter(pk=old_batch.pk).update(created_at=old_email_time, updated_at=old_email_time)
    EmailDelivery.objects.filter(pk=expired_delivery.pk).update(created_at=old_email_time, updated_at=old_email_time)
    EmailBatch.objects.filter(pk=recent_batch.pk).update(created_at=recent_email_time, updated_at=recent_email_time)
    EmailDelivery.objects.filter(pk=recent_delivery.pk).update(
        created_at=recent_email_time, updated_at=recent_email_time
    )

    expired_token = create_account_recovery_token(kind=AccountRecoveryToken.Kind.USER_PASSWORD, owner=admin)
    expired_token.expires_at = now - timedelta(hours=1)
    expired_token.save(update_fields=["expires_at", "updated_at"])

    active_token = create_account_recovery_token(kind=AccountRecoveryToken.Kind.USER_PASSWORD, owner=admin)
    active_token.expires_at = now + timedelta(hours=1)
    active_token.save(update_fields=["expires_at", "updated_at"])

    stale_request = AccountRecoveryDeliveryRequest.objects.create(identifier=archived_participant.email)
    fresh_request = AccountRecoveryDeliveryRequest.objects.create(identifier=active_participant.email)
    AccountRecoveryDeliveryRequest.objects.filter(pk=stale_request.pk).update(created_at=now - timedelta(hours=25))
    AccountRecoveryDeliveryRequest.objects.filter(pk=fresh_request.pk).update(created_at=now - timedelta(hours=1))

    archived_p_sub = PushSubscription.objects.create(
        participant=archived_participant,
        endpoint="https://push.example.test/cli-archived-participant",
        p256dh="key",
        auth="auth",
    )
    archived_c_sub = PushSubscription.objects.create(
        family_member=archived_companion,
        endpoint="https://push.example.test/cli-archived-companion",
        p256dh="key",
        auth="auth",
    )
    active_sub = PushSubscription.objects.create(
        participant=active_participant,
        endpoint="https://push.example.test/cli-active-participant",
        p256dh="key",
        auth="auth",
    )

    Session.objects.create(
        session_key="cli-expired-session",
        session_data="e30:",
        expire_date=now - timedelta(minutes=30),
    )
    Session.objects.create(
        session_key="cli-active-session",
        session_data="e30:",
        expire_date=now + timedelta(minutes=30),
    )

    pii_markers = [
        "Clara",
        "Testpilot",
        "clara.pilot@example.test",
        "+49 151 99988877",
        "Dieter",
        "Begleitpilot",
        "dieter.begleit@example.test",
        "admin.secret@example.test",
        "Helga",
        "helga.aktiv@example.test",
        "https://push.example.test",
    ]

    dry_stdout = StringIO()
    call_command("cleanup_sensitive_records", stdout=dry_stdout)
    dry_text = dry_stdout.getvalue()

    assert "Dry-Run" in dry_text
    assert "1 E-Mail-Anhänge geleert" in dry_text
    assert "1 E-Mail-Zustellungen gelöscht" in dry_text
    assert "1 E-Mail-Batches gelöscht" in dry_text
    assert "1 Recovery-Tokens gelöscht" in dry_text
    assert "1 Recovery-Anfragen gelöscht" in dry_text
    assert "2 Push-Abos archivierter Teilnehmer gelöscht" in dry_text
    assert "1 abgelaufene Sitzungen gefunden (Sitzungen bereinigt: nein)" in dry_text
    for marker in pii_markers:
        assert marker not in dry_text

    assert EmailDelivery.objects.filter(pk=expired_delivery.pk).exists()
    recent_delivery.refresh_from_db()
    assert recent_delivery.attachment_content is not None
    assert AccountRecoveryToken.objects.filter(pk=expired_token.pk).exists()
    assert AccountRecoveryDeliveryRequest.objects.filter(pk=stale_request.pk).exists()
    assert PushSubscription.objects.filter(pk__in=[archived_p_sub.pk, archived_c_sub.pk]).count() == 2
    assert Session.objects.filter(session_key="cli-expired-session").exists()

    apply_stdout = StringIO()
    with caplog.at_level(logging.INFO):
        call_command("cleanup_sensitive_records", "--apply", stdout=apply_stdout)
    apply_text = apply_stdout.getvalue()

    assert "Angewandt" in apply_text
    assert "1 E-Mail-Anhänge geleert" in apply_text
    assert "1 E-Mail-Zustellungen gelöscht" in apply_text
    assert "1 E-Mail-Batches gelöscht" in apply_text
    assert "1 Recovery-Tokens gelöscht" in apply_text
    assert "1 Recovery-Anfragen gelöscht" in apply_text
    assert "2 Push-Abos archivierter Teilnehmer gelöscht" in apply_text
    assert "1 abgelaufene Sitzungen gefunden (Sitzungen bereinigt: ja)" in apply_text
    for marker in pii_markers:
        assert marker not in apply_text
        assert marker not in caplog.text

    assert not EmailDelivery.objects.filter(pk=expired_delivery.pk).exists()
    assert not EmailBatch.objects.filter(pk=old_batch.pk).exists()
    recent_delivery.refresh_from_db()
    assert recent_delivery.attachment_content is None
    assert EmailBatch.objects.filter(pk=recent_batch.pk).exists()
    assert not AccountRecoveryToken.objects.filter(pk=expired_token.pk).exists()
    assert AccountRecoveryToken.objects.filter(pk=active_token.pk).exists()
    assert not AccountRecoveryDeliveryRequest.objects.filter(pk=stale_request.pk).exists()
    assert AccountRecoveryDeliveryRequest.objects.filter(pk=fresh_request.pk).exists()
    assert not PushSubscription.objects.filter(pk__in=[archived_p_sub.pk, archived_c_sub.pk]).exists()
    assert PushSubscription.objects.filter(pk=active_sub.pk).exists()
    assert not Session.objects.filter(session_key="cli-expired-session").exists()
    assert Session.objects.filter(session_key="cli-active-session").exists()

    second_stdout = StringIO()
    call_command("cleanup_sensitive_records", "--apply", stdout=second_stdout)
    assert second_stdout.getvalue() == (
        "Bereinigung sensibler Daten (Angewandt): "
        "0 E-Mail-Anhänge geleert, "
        "0 E-Mail-Zustellungen gelöscht, "
        "0 E-Mail-Batches gelöscht, "
        "0 Recovery-Tokens gelöscht, "
        "0 Recovery-Anfragen gelöscht, "
        "0 Push-Abos archivierter Teilnehmer gelöscht, "
        "0 abgelaufene Sitzungen gefunden (Sitzungen bereinigt: ja).\n"
    )


@pytest.mark.django_db
def test_cleanup_sensitive_records_cli_validation_and_skip_sessions():
    Session.objects.create(
        session_key="skip-session-expired",
        session_data="e30:",
        expire_date=timezone.now() - timedelta(minutes=10),
    )

    with pytest.raises(CommandError, match="--email-retention-days"):
        call_command("cleanup_sensitive_records", "--email-retention-days", "0")
    with pytest.raises(CommandError, match="--recovery-request-ttl-hours"):
        call_command("cleanup_sensitive_records", "--recovery-request-ttl-hours", "0")

    output = StringIO()
    call_command("cleanup_sensitive_records", "--apply", "--skip-sessions", stdout=output)

    assert "0 abgelaufene Sitzungen gefunden (Sitzungen bereinigt: nein)" in output.getvalue()
    assert Session.objects.filter(session_key="skip-session-expired").exists()


@pytest.mark.django_db
def test_anonymize_archived_participants_cli_dry_run_apply_camp_filter_and_idempotency(caplog):
    now = timezone.now()
    admin = SuperUserFactory()
    camp_a = CampFactory(
        name="Lager A",
        year=2025,
        starts_on=date(2025, 7, 1),
        ends_on=date(2025, 7, 10),
    )
    camp_b = CampFactory(name="Lager B", year=2026)

    old_1 = ParticipantFactory(
        camp=camp_a,
        first_name="Erika",
        last_name="Musterfrau",
        email="erika.musterfrau@example.test",
        phone="+49 170 1112233",
        birth_date=date(1995, 5, 20),
        postal_code="12345",
        gender="w",
        notes="Allergie-Hinweis",
        arrival_date=date(2025, 7, 1),
        departure_date=date(2025, 7, 6),
        actual_nights=5,
    )
    old_1.pin.set_pin("2468", changed_by=admin)
    old_1.pin.failed_attempts = 2
    old_1.pin.locked_until = now + timedelta(minutes=5)
    old_1.pin.save()

    companion_1 = ParticipantFamilyMemberFactory(
        guardian=old_1,
        first_name="Bernd",
        last_name="Begleiter",
        email="bernd.begleiter@example.test",
        phone="+49 170 4445566",
        birth_date=date(1992, 3, 15),
        postal_code="23456",
        gender="m",
        role=ParticipantFamilyMember.Role.COMPANION,
        is_active=True,
    )
    companion_1.pin.set_pin("1357")
    companion_1.pin.save()

    child_1 = ParticipantFamilyMemberFactory(
        guardian=old_1,
        first_name="Lina",
        last_name="Kind",
        email="lina.kind@example.test",
        phone="+49 170 7778899",
        birth_date=date(2016, 4, 10),
        postal_code="34567",
        gender="d",
        role=ParticipantFamilyMember.Role.CHILD,
        is_active=True,
    )

    charge = ChargeFactory(
        participant=old_1,
        description="Fluggebühr",
        quantity=Decimal("2.00"),
        unit_price=Decimal("25.00"),
    )
    payment = PaymentFactory(participant=old_1, amount=Decimal("20.00"), paid_on=date(2025, 7, 2))
    expense = ExpenseFactory(
        participant=old_1,
        category="Einkauf",
        description="Brötchen",
        amount=Decimal("10.00"),
        reimbursable=True,
        status=Expense.Status.APPROVED,
    )
    run = create_settlement_run(camp_a, admin)
    settlement = run.settlements.get(participant=old_1)
    expected_snapshot_balance = settlement.balance
    expected_live_balance = calculate_participant_settlement(old_1).balance

    old_1.archived_at = now - timedelta(days=45)
    old_1.archived_by = admin
    old_1.save(update_fields=["archived_at", "archived_by", "updated_at"])

    old_2 = ParticipantFactory(
        camp=camp_a,
        first_name="Max",
        last_name="Mustermann",
        email="max.mustermann@example.test",
        phone="+49 171 2223344",
        birth_date=date(1991, 8, 12),
        notes="Notiz Max",
        archived_at=now - timedelta(days=60),
        archived_by=admin,
    )
    recent_archived = ParticipantFactory(
        camp=camp_a,
        first_name="Rainer",
        last_name="Rezent",
        email="rainer.rezent@example.test",
        phone="+49 172 3334455",
        archived_at=now - timedelta(days=10),
        archived_by=admin,
    )
    active_participant = ParticipantFactory(
        camp=camp_a,
        first_name="Anna",
        last_name="Aktiv",
        email="anna.aktiv@example.test",
        phone="+49 173 4445566",
        postal_code="45678",
        gender="w",
    )
    other_camp_old = ParticipantFactory(
        camp=camp_b,
        first_name="Franziska",
        last_name="Fremdcamp",
        email="franziska.fremd@example.test",
        phone="+49 174 5556677",
        archived_at=now - timedelta(days=90),
        archived_by=admin,
    )

    PushSubscription.objects.create(
        participant=old_1,
        endpoint="https://push.example.test/old-1",
        p256dh="key",
        auth="auth",
    )
    PushSubscription.objects.create(
        family_member=companion_1,
        endpoint="https://push.example.test/companion-1",
        p256dh="key",
        auth="auth",
    )
    active_sub = PushSubscription.objects.create(
        participant=active_participant,
        endpoint="https://push.example.test/active-participant",
        p256dh="key",
        auth="auth",
    )

    create_account_recovery_token(kind=AccountRecoveryToken.Kind.PARTICIPANT_PIN, owner=old_1)
    create_account_recovery_token(kind=AccountRecoveryToken.Kind.FAMILY_MEMBER_PIN, owner=companion_1)
    active_token = create_account_recovery_token(
        kind=AccountRecoveryToken.Kind.PARTICIPANT_PIN,
        owner=active_participant,
    )

    ParticipantBookingLink.objects.create(
        inviter=old_1,
        invitee=active_participant,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    ParticipantBookingLink.objects.create(
        inviter=active_participant,
        invitee=old_1,
        status=ParticipantBookingLink.Status.PENDING,
    )
    unrelated_link = ParticipantBookingLink.objects.create(
        inviter=active_participant,
        invitee=recent_archived,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )

    participant_attendance = AttendanceDay.objects.create(
        participant=old_1,
        date=date(2025, 7, 2),
        is_present=True,
        comment="Späte Anreise Erika",
    )
    companion_attendance = AttendanceDay.objects.create(
        participant=old_1,
        family_member=companion_1,
        date=date(2025, 7, 3),
        is_present=True,
        comment="Kommentar Bernd",
    )

    pii_markers = [
        "Erika",
        "Musterfrau",
        "erika.musterfrau@example.test",
        "+49 170 1112233",
        "Allergie-Hinweis",
        "Bernd",
        "Begleiter",
        "bernd.begleiter@example.test",
        "+49 170 4445566",
        "Lina",
        "Kind",
        "lina.kind@example.test",
        "+49 170 7778899",
        "Max",
        "Mustermann",
        "max.mustermann@example.test",
        "+49 171 2223344",
        "Notiz Max",
        "Rainer",
        "Rezent",
        "rainer.rezent@example.test",
        "Anna",
        "Aktiv",
        "anna.aktiv@example.test",
        "Franziska",
        "Fremdcamp",
        "franziska.fremd@example.test",
        "Späte Anreise Erika",
        "Kommentar Bernd",
    ]

    dry_stdout = StringIO()
    call_command(
        "anonymize_archived_participants",
        "--older-than-days",
        "30",
        "--camp-id",
        str(camp_a.pk),
        stdout=dry_stdout,
    )
    dry_text = dry_stdout.getvalue()

    assert "Dry-Run" in dry_text
    assert "2 berechtigt, 0 anonymisiert, 0 bereits anonymisiert" in dry_text
    for marker in pii_markers:
        assert marker not in dry_text

    old_1.refresh_from_db()
    companion_1.refresh_from_db()
    assert old_1.first_name == "Erika"
    assert companion_1.first_name == "Bernd"
    assert PushSubscription.objects.filter(participant=old_1).exists()
    assert AccountRecoveryToken.objects.filter(participant=old_1).exists()
    assert ParticipantBookingLink.objects.filter(inviter=old_1).exists()
    participant_attendance.refresh_from_db()
    assert participant_attendance.comment == "Späte Anreise Erika"

    apply_stdout = StringIO()
    with caplog.at_level(logging.INFO):
        call_command(
            "anonymize_archived_participants",
            "--apply",
            "--older-than-days",
            "30",
            "--camp-id",
            str(camp_a.pk),
            stdout=apply_stdout,
        )
    apply_text = apply_stdout.getvalue()

    assert apply_text == (
        "Anonymisierung archivierter Teilnehmer (Angewandt): "
        "2 berechtigt, "
        "2 anonymisiert, "
        "0 bereits anonymisiert, "
        "2 Familienmitglieder anonymisiert, "
        "2 Push-Abos gelöscht, "
        "2 Recovery-Tokens gelöscht, "
        "2 Partner-Links gelöscht, "
        "2 Anwesenheitskommentare geleert.\n"
    )
    for marker in pii_markers:
        assert marker not in apply_text
        assert marker not in caplog.text

    old_1.refresh_from_db()
    old_1.pin.refresh_from_db()
    old_2.refresh_from_db()
    companion_1.refresh_from_db()
    companion_1.pin.refresh_from_db()
    child_1.refresh_from_db()

    for anonymized_participant in (old_1, old_2):
        assert anonymized_participant.first_name == "Anonymisiert"
        assert anonymized_participant.last_name == f"Teilnehmer #{anonymized_participant.pk}"
        assert anonymized_participant.email == ""
        assert anonymized_participant.phone == ""
        assert anonymized_participant.birth_date is None
        assert anonymized_participant.postal_code == ""
        assert anonymized_participant.gender == ""
        assert anonymized_participant.notes == ""

    assert old_1.pin.pin_hash == ""
    assert old_1.pin.must_set_pin is True
    assert old_1.pin.failed_attempts == 0
    assert old_1.pin.locked_until is None
    assert old_1.pin.changed_by is None
    assert old_1.pin.check_pin("2468") is False

    for member in (companion_1, child_1):
        assert member.first_name == "Anonymisiert"
        assert member.last_name == f"Familienmitglied #{member.pk}"
        assert member.email == ""
        assert member.phone == ""
        assert member.birth_date is None
        assert member.postal_code == ""
        assert member.gender == ""
        assert member.is_active is True

    assert companion_1.pin.pin_hash == ""
    assert companion_1.pin.must_set_pin is True
    assert companion_1.pin.failed_attempts == 0
    assert companion_1.pin.locked_until is None
    assert companion_1.pin.check_pin("1357") is False

    assert not PushSubscription.objects.filter(participant=old_1).exists()
    assert not PushSubscription.objects.filter(family_member=companion_1).exists()
    assert not AccountRecoveryToken.objects.filter(participant=old_1).exists()
    assert not AccountRecoveryToken.objects.filter(family_member=companion_1).exists()
    assert not ParticipantBookingLink.objects.filter(inviter=old_1).exists()
    assert not ParticipantBookingLink.objects.filter(invitee=old_1).exists()

    participant_attendance.refresh_from_db()
    companion_attendance.refresh_from_db()
    assert participant_attendance.is_present is True
    assert participant_attendance.comment == ""
    assert companion_attendance.is_present is True
    assert companion_attendance.comment == ""

    assert Charge.objects.filter(pk=charge.pk, participant=old_1).exists()
    assert Payment.objects.filter(pk=payment.pk, participant=old_1).exists()
    assert Expense.objects.filter(pk=expense.pk, participant=old_1).exists()
    settlement.refresh_from_db()
    assert Settlement.objects.filter(pk=settlement.pk, participant=old_1).exists()
    assert settlement.balance == expected_snapshot_balance
    assert calculate_participant_settlement(old_1).balance == expected_live_balance

    recent_archived.refresh_from_db()
    active_participant.refresh_from_db()
    other_camp_old.refresh_from_db()
    assert recent_archived.first_name == "Rainer"
    assert recent_archived.email == "rainer.rezent@example.test"
    assert active_participant.first_name == "Anna"
    assert active_participant.email == "anna.aktiv@example.test"
    assert active_participant.postal_code == "45678"
    assert active_participant.gender == "w"
    assert other_camp_old.first_name == "Franziska"
    assert other_camp_old.email == "franziska.fremd@example.test"
    assert PushSubscription.objects.filter(pk=active_sub.pk).exists()
    assert AccountRecoveryToken.objects.filter(pk=active_token.pk).exists()
    assert ParticipantBookingLink.objects.filter(pk=unrelated_link.pk).exists()

    rerun_stdout = StringIO()
    call_command(
        "anonymize_archived_participants",
        "--apply",
        "--older-than-days",
        "30",
        "--camp-id",
        str(camp_a.pk),
        stdout=rerun_stdout,
    )
    assert rerun_stdout.getvalue() == (
        "Anonymisierung archivierter Teilnehmer (Angewandt): "
        "0 berechtigt, "
        "0 anonymisiert, "
        "2 bereits anonymisiert, "
        "0 Familienmitglieder anonymisiert, "
        "0 Push-Abos gelöscht, "
        "0 Recovery-Tokens gelöscht, "
        "0 Partner-Links gelöscht, "
        "0 Anwesenheitskommentare geleert.\n"
    )

    all_camps_stdout = StringIO()
    call_command("anonymize_archived_participants", "--apply", "--older-than-days", "30", stdout=all_camps_stdout)
    assert "1 berechtigt, 1 anonymisiert, 2 bereits anonymisiert" in all_camps_stdout.getvalue()
    other_camp_old.refresh_from_db()
    assert other_camp_old.first_name == "Anonymisiert"
    assert other_camp_old.last_name == f"Teilnehmer #{other_camp_old.pk}"


@pytest.mark.django_db
def test_anonymize_archived_participants_repairs_residual_postal_code_and_gender():
    now = timezone.now()
    participant = ParticipantFactory(
        archived_at=now - timedelta(days=366),
        postal_code="56789",
        gender="d",
    )
    participant.first_name = "Anonymisiert"
    participant.last_name = f"Teilnehmer #{participant.pk}"
    participant.email = ""
    participant.phone = ""
    participant.birth_date = None
    participant.notes = ""
    participant.save(update_fields=["first_name", "last_name", "email", "phone", "birth_date", "notes", "updated_at"])
    member = ParticipantFamilyMemberFactory(
        guardian=participant,
        postal_code="67890",
        gender="m",
    )
    member.first_name = "Anonymisiert"
    member.last_name = f"Familienmitglied #{member.pk}"
    member.email = ""
    member.phone = ""
    member.birth_date = None
    member.save(update_fields=["first_name", "last_name", "email", "phone", "birth_date", "updated_at"])

    result = anonymize_archived_participants(now=now, dry_run=False)

    assert result.eligible == 1
    assert result.anonymized == 1
    assert result.family_members_anonymized == 1
    participant.refresh_from_db()
    member.refresh_from_db()
    assert participant.postal_code == ""
    assert participant.gender == ""
    assert member.postal_code == ""
    assert member.gender == ""

    rerun_result = anonymize_archived_participants(now=now, dry_run=False)

    assert rerun_result.eligible == 0
    assert rerun_result.already_anonymized == 1


@pytest.mark.django_db
def test_anonymize_archived_participants_rejects_negative_older_than_days():
    with pytest.raises(CommandError, match="--older-than-days"):
        call_command("anonymize_archived_participants", "--older-than-days", "-1")

    with pytest.raises(ValueError, match="older_than_days"):
        anonymize_archived_participants(older_than_days=-1)


@pytest.mark.django_db
def test_anonymize_archived_participants_preserves_family_camp_flat_balance_and_blocks_kiosk_login():
    now = timezone.now()
    admin = SuperUserFactory()
    camp = CampFactory(
        name="Pauschalen-Lager",
        year=2025,
        starts_on=date(2025, 7, 1),
        ends_on=date(2025, 7, 10),
        is_active=True,
    )
    camp_flat_rule = PriceRule.objects.create(
        camp=camp,
        kind=PriceRule.Kind.CAMP_FLAT,
        name="Lagerpauschale",
        unit_price=Decimal("40.00"),
        is_default=True,
        applies_to_companions=True,
    )
    archived_participant = ParticipantFactory(
        camp=camp,
        first_name="Helene",
        last_name="Altmitglied",
        email="helene.alt@example.test",
        arrival_date=date(2025, 7, 1),
        departure_date=date(2025, 7, 6),
        actual_nights=5,
        archived_at=now - timedelta(days=366),
        archived_by=admin,
    )
    companion = ParticipantFamilyMemberFactory(
        guardian=archived_participant,
        first_name="Klara",
        last_name="Begleitung",
        email="klara.begleitung@example.test",
        role=ParticipantFamilyMember.Role.COMPANION,
        is_active=True,
    )
    companion.pin.set_pin("1357")
    companion.pin.save()

    settlement_before = calculate_participant_settlement(archived_participant)
    expected_balance = settlement_before.balance
    assert expected_balance == Decimal("80.00")
    assert any(
        line.source == f"price_rule:family:{camp_flat_rule.pk}:{companion.pk}" for line in settlement_before.lines
    )

    result = anonymize_archived_participants(now=now, dry_run=False)

    assert result.anonymized == 1
    assert result.family_members_anonymized == 1

    archived_participant.refresh_from_db()
    companion.refresh_from_db()
    companion.pin.refresh_from_db()
    assert companion.first_name == "Anonymisiert"
    assert companion.last_name == f"Familienmitglied #{companion.pk}"
    assert companion.email == ""
    assert companion.is_active is True
    assert companion.pin.must_set_pin is True
    assert companion.pin.check_pin("1357") is False

    settlement_after = calculate_participant_settlement(archived_participant)
    assert settlement_after.balance == expected_balance
    assert any(
        line.source == f"price_rule:family:{camp_flat_rule.pk}:{companion.pk}" for line in settlement_after.lines
    )

    login_form = KioskLoginForm(data={"participant": f"family-{companion.pk}", "pin": "1357"})
    assert f"family-{companion.pk}" not in dict(login_form.fields["participant"].choices)
    assert not login_form.is_valid()
