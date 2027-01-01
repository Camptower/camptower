import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import DateTimeField
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from billing.models import BookingAuditLog, Charge, ParticipantBookingLink
from tests.factories import ChargeFactory, ParticipantFactory, UserFactory

migration = importlib.import_module("billing.migrations.0013_remove_legacy_charge_cancellation_columns")
partner_authorization_migration = importlib.import_module("billing.migrations.0046_kiosk_action_audit_log")
booking_link_permissions_migration = importlib.import_module(
    "billing.migrations.0051_remove_booking_link_mutation_permissions"
)

CREDIT_PAYOUT_OLD_TARGET = [("billing", "0066_credit_payout")]
CREDIT_PAYOUT_NEW_TARGET = [("billing", "0067_positive_credit_payout_amount")]
POSITION_REPORT_OLD_TARGET = CREDIT_PAYOUT_NEW_TARGET
POSITION_REPORT_NEW_TARGET = [("billing", "0068_charge_position_report_description")]
SHIFT_STAFFING_OLD_TARGET = [("billing", "0070_alter_camp_options_alter_dailyshifttemplate_options_and_more")]
SHIFT_STAFFING_NEW_TARGET = [("billing", "0072_shift_staffing_audit")]
ACCOUNT_RECOVERY_BASE_TARGET = [("billing", "0073_camp_meal_notification_settings")]
ACCOUNT_RECOVERY_OLD_TARGET = [("billing", "0074_account_recovery")]
ACCOUNT_RECOVERY_NEW_TARGET = [("billing", "0075_remove_pushsubscription_push_subscription_exactly_one_owner_and_more")]
ACCOUNT_RECOVERY_ROLLBACK_TARGET = [("billing", "0074_account_recovery")]
RECOVERY_BINDING_OLD_TARGET = ACCOUNT_RECOVERY_NEW_TARGET
RECOVERY_BINDING_NEW_TARGET = [("billing", "0076_account_recovery_delivery_binding")]
PUSH_DELIVERY_BINDING_OLD_TARGET = [("billing", "0077_accountrecoveryidentifierattempt")]
PUSH_DELIVERY_BINDING_NEW_TARGET = [("billing", "0078_recovery_push_delivery_subscription")]
PUSH_DELIVERY_BOUND_TARGET = [("billing", "0079_recovery_push_delivery_bound")]
RECOVERY_BINDING_ROLLBACK_TARGET = ACCOUNT_RECOVERY_NEW_TARGET
KIOSK_MODE_OLD_TARGET = [("billing", "0080_accountrecoverydeliveryrequest")]
KIOSK_MODE_NEW_TARGET = [("billing", "0081_accountrecoverytoken_kiosk_mode")]
FINANCE_OLD_TARGET = [("billing", "0087_settlement_last_sent_email_delivery_id")]
FINANCE_NEW_TARGET = [("billing", "0088_finance_check_constraints")]


@contextmanager
def _rehearse_immediate_fk_checks() -> Iterator[None]:
    """Check foreign keys before the schema change in the documented recovery drills.

    PostgreSQL cannot alter a table with pending trigger events. These historical
    steps update or delete rows before altering that same table in one transaction.
    """
    if connection.vendor != "postgresql":
        yield
        return

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        yield


@pytest.mark.django_db(transaction=True)
def test_account_recovery_owner_migration_verifies_legacy_user_devices_only() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(ACCOUNT_RECOVERY_OLD_TARGET)
        old_apps = executor.loader.project_state(ACCOUNT_RECOVERY_OLD_TARGET).apps
        User = old_apps.get_model("auth", "User")
        Camp = old_apps.get_model("billing", "Camp")
        Participant = old_apps.get_model("billing", "Participant")
        PushSubscription = old_apps.get_model("billing", "PushSubscription")
        user = User.objects.create(username="legacy-admin-device", password="legacy-hash")
        camp = Camp.objects.create(name="Legacy subscription migration", year=2048)
        participant = Participant.objects.create(camp=camp, first_name="Legacy", last_name="Participant")
        user_subscription = PushSubscription.objects.create(
            user=user,
            endpoint="https://push.example.test/legacy-admin-device",
            p256dh="key",
            auth="auth",
        )
        participant_subscription = PushSubscription.objects.create(
            participant=participant,
            endpoint="https://push.example.test/legacy-participant-device",
            p256dh="key",
            auth="auth",
        )

        executor = MigrationExecutor(connection)
        executor.migrate(ACCOUNT_RECOVERY_NEW_TARGET)
        new_apps = executor.loader.project_state(ACCOUNT_RECOVERY_NEW_TARGET).apps
        NewPushSubscription = new_apps.get_model("billing", "PushSubscription")

        assert NewPushSubscription.objects.get(pk=user_subscription.pk).identity_verified is True
        assert NewPushSubscription.objects.get(pk=participant_subscription.pk).identity_verified is False
    finally:
        _restore_current_migration_state()


def _create_historical_credit_payouts(historical_apps, amounts: list[Decimal]):
    User = historical_apps.get_model("auth", "User")
    Camp = historical_apps.get_model("billing", "Camp")
    Participant = historical_apps.get_model("billing", "Participant")
    CreditPayout = historical_apps.get_model("billing", "CreditPayout")
    user = User.objects.create(username="private-migration-operator")
    camp = Camp.objects.create(name="Private Migration Camp", year=2040)
    participant = Participant.objects.create(camp=camp, first_name="Private", last_name="Participant")
    return [
        CreditPayout.objects.create(
            participant=participant,
            amount=amount,
            method="cash",
            created_by=user,
            idempotency_key=uuid4(),
        )
        for amount in amounts
    ]


def _restore_current_migration_state() -> None:
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.fixture
def restore_current_schema(transactional_db: None) -> Iterator[None]:
    """Restore the current schema before pytest-django flushes the historical data."""
    yield
    _restore_current_migration_state()
    executor = MigrationExecutor(connection)
    assert not executor.migration_plan(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db(transaction=True)
def test_finance_constraints_preflight_preserves_invalid_rows_and_allows_corrected_boundaries() -> None:
    charge_pk = payment_pk = None
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(FINANCE_OLD_TARGET)
        old_apps = executor.loader.project_state(FINANCE_OLD_TARGET).apps
        OldCharge = old_apps.get_model("billing", "Charge")
        OldPayment = old_apps.get_model("billing", "Payment")
        camp = old_apps.get_model("billing", "Camp").objects.create(name="Legacy Finance", year=2050)
        participant = old_apps.get_model("billing", "Participant").objects.create(camp=camp)
        charge = OldCharge.objects.create(
            participant=participant,
            kind="other",
            quantity=Decimal("0"),
            unit_price=Decimal("-1"),
            foerdersatz=Decimal("1.01"),
            deleted_at=timezone.now(),
        )
        charge_pk = charge.pk
        payment = OldPayment.objects.create(
            participant=participant,
            amount=Decimal("-1"),
            paid_on=timezone.localdate(),
        )
        payment_pk = payment.pk

        with pytest.raises(RuntimeError, match="Finance migration 0088 preflight failed") as exc_info:
            MigrationExecutor(connection).migrate(FINANCE_NEW_TARGET)

        assert str(exc_info.value) == (
            "Finance migration 0088 preflight failed: billing_charge.quantity must be > 0 (1 invalid); "
            "billing_charge.unit_price must be >= 0 (1 invalid); "
            "billing_charge.foerdersatz must be between 0 and 1 (1 invalid); "
            "billing_payment.amount must be >= 0 (1 invalid). "
            "Review and correct the affected rows, including soft-deleted records, before retrying migrate. "
            "No rows were changed."
        )
        charge.refresh_from_db()
        payment.refresh_from_db()
        assert (charge.quantity, charge.unit_price, charge.foerdersatz) == (
            Decimal("0"),
            Decimal("-1"),
            Decimal("1.01"),
        )
        assert payment.amount == Decimal("-1")
        assert charge.deleted_at is not None
    finally:
        # Correct test data before restoring to the latest schema, even on an assertion failure.
        if charge_pk is not None:
            OldCharge.objects.filter(pk=charge_pk).update(quantity=Decimal("0.01"), unit_price=0, foerdersatz=1)
        if payment_pk is not None:
            OldPayment.objects.filter(pk=payment_pk).update(amount=0)
        _restore_current_migration_state()

    with connection.cursor() as cursor:
        charge_constraints = connection.introspection.get_constraints(cursor, "billing_charge")
        payment_constraints = connection.introspection.get_constraints(cursor, "billing_payment")
    assert {
        "charge_quantity_positive",
        "charge_unit_price_non_negative",
        "charge_foerdersatz_bounds",
    } <= charge_constraints.keys()
    assert "payment_amount_non_negative" in payment_constraints


@pytest.mark.django_db(transaction=True)
def test_push_delivery_binding_reverse_invalidates_bound_token_after_subscription_deletion() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(PUSH_DELIVERY_BOUND_TARGET)
        bound_apps = executor.loader.project_state(PUSH_DELIVERY_BOUND_TARGET).apps
        Camp = bound_apps.get_model("billing", "Camp")
        Participant = bound_apps.get_model("billing", "Participant")
        PushSubscription = bound_apps.get_model("billing", "PushSubscription")
        AccountRecoveryToken = bound_apps.get_model("billing", "AccountRecoveryToken")
        camp = Camp.objects.create(name="Push rollback", year=2049)
        participant = Participant.objects.create(camp=camp, first_name="Rollback", last_name="Token")
        subscription = PushSubscription.objects.create(
            participant=participant,
            endpoint="https://push.example.test/revoked-before-rollback",
            p256dh="key",
            auth="auth",
            identity_verified=True,
        )
        recovery = AccountRecoveryToken.objects.create(
            kind="participant_pin",
            token_digest="a" * 64,
            credential_fingerprint="b" * 64,
            delivery_channel="push",
            delivery_subscription=subscription,
            push_delivery_bound=True,
            participant=participant,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        email_recovery = AccountRecoveryToken.objects.create(
            kind="participant_pin",
            token_digest="c" * 64,
            credential_fingerprint="d" * 64,
            delivery_channel="email",
            recipient_email_digest="e" * 64,
            participant=participant,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        subscription.delete()
        assert AccountRecoveryToken.objects.get(pk=recovery.pk).delivery_subscription_id is None

        executor = MigrationExecutor(connection)
        executor.migrate(PUSH_DELIVERY_BINDING_OLD_TARGET)
        old_apps = executor.loader.project_state(PUSH_DELIVERY_BINDING_OLD_TARGET).apps
        OldRecovery = old_apps.get_model("billing", "AccountRecoveryToken")
        rolled_back = OldRecovery.objects.get(pk=recovery.pk)
        rolled_back_email = OldRecovery.objects.get(pk=email_recovery.pk)

        assert rolled_back.token_digest is None
        assert rolled_back.expires_at is None
        assert rolled_back.used_at is not None
        assert rolled_back_email.token_digest == "c" * 64
        assert rolled_back_email.expires_at is not None
        assert rolled_back_email.used_at is None
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_account_recovery_migration_keeps_legacy_devices_active_but_unverified() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(ACCOUNT_RECOVERY_OLD_TARGET)
        old_apps = executor.loader.project_state(ACCOUNT_RECOVERY_OLD_TARGET).apps
        User = old_apps.get_model("auth", "User")
        Camp = old_apps.get_model("billing", "Camp")
        Participant = old_apps.get_model("billing", "Participant")
        PushSubscription = old_apps.get_model("billing", "PushSubscription")
        user = User.objects.create(username="migration-user")
        camp = Camp.objects.create(name="Recovery migration", year=2045)
        participant = Participant.objects.create(camp=camp, first_name="Legacy", last_name="Device")
        participant_subscription = PushSubscription.objects.create(
            participant=participant,
            endpoint="https://push.example.test/migration-participant",
            p256dh="key",
            auth="auth",
            categories=["shifts"],
        )
        user_subscription = PushSubscription.objects.create(
            user=user,
            endpoint="https://push.example.test/migration-user",
            p256dh="key",
            auth="auth",
            categories=["expenses_admin"],
        )

        executor = MigrationExecutor(connection)
        executor.migrate(ACCOUNT_RECOVERY_NEW_TARGET)
        new_apps = executor.loader.project_state(ACCOUNT_RECOVERY_NEW_TARGET).apps
        NewPushSubscription = new_apps.get_model("billing", "PushSubscription")

        legacy = NewPushSubscription.objects.get(pk=participant_subscription.pk)
        assert legacy.is_active
        assert not legacy.identity_verified
        assert NewPushSubscription.objects.get(pk=user_subscription.pk).is_active
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_account_recovery_migration_reverse_removes_companion_devices_before_constraint() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(ACCOUNT_RECOVERY_NEW_TARGET)
        apps_0075 = executor.loader.project_state(ACCOUNT_RECOVERY_NEW_TARGET).apps
        User = apps_0075.get_model("auth", "User")
        Camp = apps_0075.get_model("billing", "Camp")
        Participant = apps_0075.get_model("billing", "Participant")
        FamilyMember = apps_0075.get_model("billing", "ParticipantFamilyMember")
        PushSubscription = apps_0075.get_model("billing", "PushSubscription")
        user = User.objects.create(username="rollback-user")
        camp = Camp.objects.create(name="Reverse migration", year=2046)
        participant = Participant.objects.create(camp=camp, first_name="Rollback", last_name="Participant")
        companion = FamilyMember.objects.create(
            guardian=participant,
            first_name="Rollback",
            last_name="Companion",
            role="companion",
        )
        PushSubscription.objects.create(
            family_member=companion,
            endpoint="https://push.example.test/migration-companion",
            p256dh="key",
            auth="auth",
        )
        participant_subscription = PushSubscription.objects.create(
            participant=participant,
            endpoint="https://push.example.test/migration-participant-rollback",
            p256dh="key",
            auth="auth",
        )
        user_subscription = PushSubscription.objects.create(
            user=user,
            endpoint="https://push.example.test/migration-user-rollback",
            p256dh="key",
            auth="auth",
        )

        executor = MigrationExecutor(connection)
        with _rehearse_immediate_fk_checks():
            executor.migrate(ACCOUNT_RECOVERY_ROLLBACK_TARGET)
        rolled_back_apps = executor.loader.project_state(ACCOUNT_RECOVERY_ROLLBACK_TARGET).apps
        LegacyPushSubscription = rolled_back_apps.get_model("billing", "PushSubscription")

        assert LegacyPushSubscription.objects.filter(pk=participant_subscription.pk).exists()
        assert LegacyPushSubscription.objects.filter(pk=user_subscription.pk).exists()
        assert not LegacyPushSubscription.objects.filter(
            endpoint="https://push.example.test/migration-companion"
        ).exists()
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_account_recovery_migration_reverse_removes_recovery_batches_before_legacy_constraint() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(ACCOUNT_RECOVERY_OLD_TARGET)
        old_apps = executor.loader.project_state(ACCOUNT_RECOVERY_OLD_TARGET).apps
        User = old_apps.get_model("auth", "User")
        Camp = old_apps.get_model("billing", "Camp")
        Participant = old_apps.get_model("billing", "Participant")
        EmailBatch = old_apps.get_model("billing", "EmailBatch")
        EmailDelivery = old_apps.get_model("billing", "EmailDelivery")
        AccountRecoveryToken = old_apps.get_model("billing", "AccountRecoveryToken")
        user = User.objects.create(username="rollback-batch-user", password="legacy-hash")
        camp = Camp.objects.create(name="Recovery batch rollback", year=2047)
        participant = Participant.objects.create(camp=camp, first_name="Recovery", last_name="Recipient")
        recovery = AccountRecoveryToken.objects.create(
            kind="participant_pin",
            token_digest="c" * 64,
            credential_fingerprint="d" * 64,
            participant=participant,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        normal_batch = EmailBatch.objects.create(
            kind="information",
            camp=camp,
            subject="Information",
            body="Body",
            created_by=user,
        )
        recovery_batch = EmailBatch.objects.create(
            kind="account_recovery",
            subject="Recovery",
            body="Body",
            created_by=user,
        )
        normal_delivery = EmailDelivery.objects.create(
            batch=normal_batch,
            recipient_email="normal@example.test",
            recipient_names=["Normal"],
            dedupe_key="normal",
            subject="Information",
            body_text="Body",
        )
        recovery_delivery = EmailDelivery.objects.create(
            batch=recovery_batch,
            account_recovery=recovery,
            recipient_email="recovery@example.test",
            recipient_names=["Recovery"],
            dedupe_key="recovery",
            subject="Recovery",
            body_text="Body",
        )

        executor = MigrationExecutor(connection)
        with _rehearse_immediate_fk_checks():
            executor.migrate(ACCOUNT_RECOVERY_BASE_TARGET)
        rolled_back_apps = executor.loader.project_state(ACCOUNT_RECOVERY_BASE_TARGET).apps
        LegacyEmailBatch = rolled_back_apps.get_model("billing", "EmailBatch")
        LegacyEmailDelivery = rolled_back_apps.get_model("billing", "EmailDelivery")

        assert LegacyEmailBatch.objects.filter(pk=normal_batch.pk).exists()
        assert LegacyEmailDelivery.objects.filter(pk=normal_delivery.pk).exists()
        assert not LegacyEmailBatch.objects.filter(pk=recovery_batch.pk).exists()
        assert not LegacyEmailDelivery.objects.filter(pk=recovery_delivery.pk).exists()
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_recovery_binding_migration_preserves_email_tokens_with_recipient_binding() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(RECOVERY_BINDING_OLD_TARGET)
        old_apps = executor.loader.project_state(RECOVERY_BINDING_OLD_TARGET).apps
        User = old_apps.get_model("auth", "User")
        AccountRecoveryToken = old_apps.get_model("billing", "AccountRecoveryToken")
        EmailBatch = old_apps.get_model("billing", "EmailBatch")
        EmailDelivery = old_apps.get_model("billing", "EmailDelivery")
        user = User.objects.create(username="legacy-recovery", password="legacy-hash")
        recovery = AccountRecoveryToken.objects.create(
            kind="user_password",
            token_digest="a" * 64,
            credential_fingerprint="b" * 64,
            user=user,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        batch = EmailBatch.objects.create(kind="account_recovery", subject="Recovery", body="Body")
        EmailDelivery.objects.create(
            batch=batch,
            account_recovery=recovery,
            recipient_email=" Legacy@Example.test ",
            recipient_names=["Legacy"],
            dedupe_key="legacy-recovery",
            subject="Recovery",
            body_text="Body",
        )

        executor = MigrationExecutor(connection)
        executor.migrate(RECOVERY_BINDING_NEW_TARGET)
        new_apps = executor.loader.project_state(RECOVERY_BINDING_NEW_TARGET).apps
        migrated = new_apps.get_model("billing", "AccountRecoveryToken").objects.get(pk=recovery.pk)

        assert migrated.delivery_channel == "email"
        assert len(migrated.recipient_email_digest) == 64
        assert migrated.used_at is None
        assert migrated.token_digest == "a" * 64
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_recovery_binding_reverse_invalidates_active_email_tokens_before_unbinding() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(RECOVERY_BINDING_NEW_TARGET)
        apps_at_binding = executor.loader.project_state(RECOVERY_BINDING_NEW_TARGET).apps
        User = apps_at_binding.get_model("auth", "User")
        AccountRecoveryToken = apps_at_binding.get_model("billing", "AccountRecoveryToken")
        user = User.objects.create(username="email-rollback")
        email_recovery = AccountRecoveryToken.objects.create(
            kind="user_password",
            token_digest="e" * 64,
            credential_fingerprint="f" * 64,
            delivery_channel="email",
            recipient_email_digest="a" * 64,
            user=user,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        push_recovery = AccountRecoveryToken.objects.create(
            kind="user_password",
            token_digest="p" * 64,
            credential_fingerprint="q" * 64,
            delivery_channel="push",
            user=user,
            expires_at=timezone.now() + timedelta(hours=1),
        )

        executor = MigrationExecutor(connection)
        executor.migrate(RECOVERY_BINDING_ROLLBACK_TARGET)
        old_apps = executor.loader.project_state(RECOVERY_BINDING_ROLLBACK_TARGET).apps
        OldRecovery = old_apps.get_model("billing", "AccountRecoveryToken")
        rolled_back_email = OldRecovery.objects.get(pk=email_recovery.pk)
        rolled_back_push = OldRecovery.objects.get(pk=push_recovery.pk)

        assert rolled_back_email.token_digest is None
        assert rolled_back_email.expires_at is None
        assert rolled_back_email.used_at is not None
        assert rolled_back_push.token_digest == "p" * 64
        assert rolled_back_push.expires_at is not None
        assert rolled_back_push.used_at is None
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_kiosk_mode_reverse_invalidates_active_kiosk_tokens() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(KIOSK_MODE_NEW_TARGET)
        apps_at_kiosk_mode = executor.loader.project_state(KIOSK_MODE_NEW_TARGET).apps
        User = apps_at_kiosk_mode.get_model("auth", "User")
        Camp = apps_at_kiosk_mode.get_model("billing", "Camp")
        Participant = apps_at_kiosk_mode.get_model("billing", "Participant")
        AccountRecoveryToken = apps_at_kiosk_mode.get_model("billing", "AccountRecoveryToken")
        user = User.objects.create(username="kiosk-rollback")
        camp = Camp.objects.create(name="Kiosk rollback", year=2050)
        participant = Participant.objects.create(camp=camp, first_name="Kiosk", last_name="Rollback")
        central_kiosk = AccountRecoveryToken.objects.create(
            kind="participant_pin",
            token_digest="c" * 64,
            credential_fingerprint="d" * 64,
            participant=participant,
            kiosk_mode="central",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        private_kiosk = AccountRecoveryToken.objects.create(
            kind="participant_pin",
            token_digest="k" * 64,
            credential_fingerprint="l" * 64,
            participant=participant,
            kiosk_mode="private",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        user_password = AccountRecoveryToken.objects.create(
            kind="user_password",
            token_digest="u" * 64,
            credential_fingerprint="v" * 64,
            user=user,
            kiosk_mode="central",
            expires_at=timezone.now() + timedelta(hours=1),
        )

        # Refresh applied migrations after moving back from the current leaf.
        executor = MigrationExecutor(connection)
        executor.migrate(KIOSK_MODE_OLD_TARGET)
        old_apps = executor.loader.project_state(KIOSK_MODE_OLD_TARGET).apps
        OldRecovery = old_apps.get_model("billing", "AccountRecoveryToken")
        rolled_back_central = OldRecovery.objects.get(pk=central_kiosk.pk)
        rolled_back_private = OldRecovery.objects.get(pk=private_kiosk.pk)
        rolled_back_user_password = OldRecovery.objects.get(pk=user_password.pk)

        assert rolled_back_central.token_digest is None
        assert rolled_back_central.expires_at is None
        assert rolled_back_central.used_at is not None
        assert rolled_back_private.token_digest is None
        assert rolled_back_private.expires_at is None
        assert rolled_back_private.used_at is not None
        assert rolled_back_user_password.token_digest == "u" * 64
        assert rolled_back_user_password.used_at is None
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_push_delivery_binding_migration_invalidates_only_legacy_delivered_push_tokens() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(PUSH_DELIVERY_BINDING_OLD_TARGET)
        old_apps = executor.loader.project_state(PUSH_DELIVERY_BINDING_OLD_TARGET).apps
        User = old_apps.get_model("auth", "User")
        AccountRecoveryToken = old_apps.get_model("billing", "AccountRecoveryToken")
        user = User.objects.create(username="legacy-push-recovery", password="legacy-hash")
        push_recovery = AccountRecoveryToken.objects.create(
            kind="user_password",
            delivery_channel="push",
            token_digest="a" * 64,
            credential_fingerprint="b" * 64,
            user=user,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        email_recovery = AccountRecoveryToken.objects.create(
            kind="user_password",
            delivery_channel="email",
            recipient_email_digest="c" * 64,
            token_digest="d" * 64,
            credential_fingerprint="e" * 64,
            user=user,
            expires_at=timezone.now() + timedelta(hours=1),
        )

        executor = MigrationExecutor(connection)
        executor.migrate(PUSH_DELIVERY_BINDING_NEW_TARGET)
        new_apps = executor.loader.project_state(PUSH_DELIVERY_BINDING_NEW_TARGET).apps
        NewRecovery = new_apps.get_model("billing", "AccountRecoveryToken")
        migrated_push = NewRecovery.objects.get(pk=push_recovery.pk)
        migrated_email = NewRecovery.objects.get(pk=email_recovery.pk)

        assert migrated_push.used_at is not None
        assert migrated_push.token_digest is None
        assert migrated_push.expires_at is None
        assert migrated_email.used_at is None
        assert migrated_email.token_digest == "d" * 64
        assert migrated_email.expires_at is not None
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_shift_staffing_migration_preserves_assignments_and_initializes_revision() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(SHIFT_STAFFING_OLD_TARGET)
        old_apps = executor.loader.project_state(SHIFT_STAFFING_OLD_TARGET).apps
        Camp = old_apps.get_model("billing", "Camp")
        Participant = old_apps.get_model("billing", "Participant")
        Shift = old_apps.get_model("billing", "Shift")
        ShiftAssignment = old_apps.get_model("billing", "ShiftAssignment")
        camp = Camp.objects.create(name="Dienstmigration", year=2042)
        participant = Participant.objects.create(camp=camp, first_name="Ada", last_name="Alt")
        shift = Shift.objects.create(camp=camp, name="Bestand", date="2042-07-01")
        assignment = ShiftAssignment.objects.create(shift=shift, participant=participant)

        executor = MigrationExecutor(connection)
        executor.migrate(SHIFT_STAFFING_NEW_TARGET)
        new_apps = executor.loader.project_state(SHIFT_STAFFING_NEW_TARGET).apps
        NewShift = new_apps.get_model("billing", "Shift")
        NewAssignment = new_apps.get_model("billing", "ShiftAssignment")
        NewAuditLog = new_apps.get_model("billing", "ShiftAuditLog")

        assert NewShift.objects.get(pk=shift.pk).assignment_revision == 0
        assert NewAssignment.objects.filter(pk=assignment.pk, shift_id=shift.pk).exists()
        assert {
            "shift_id_snapshot",
            "shift_name_snapshot",
            "shift_date_snapshot",
        } <= {field.name for field in NewAuditLog._meta.fields}
        assert NewAuditLog.objects.count() == 0
    finally:
        _restore_current_migration_state()


def charge_columns() -> set[str]:
    with connection.cursor() as cursor:
        description = connection.introspection.get_table_description(cursor, Charge._meta.db_table)
    return {column.name for column in description}


@pytest.mark.django_db(transaction=True)
def test_legacy_charge_cancellation_columns_are_migrated_and_removed() -> None:
    charge = ChargeFactory(unit_price=Decimal("12.50"))
    user = UserFactory()
    audit_log = BookingAuditLog.objects.create(
        participant=charge.participant,
        charge=charge,
        changed_by=user,
        action="cancelled",
        before={},
        after={},
    )
    table = connection.ops.quote_name(Charge._meta.db_table)
    cancelled_at = datetime(2026, 6, 3, 15, 0, tzinfo=UTC)

    with connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN cancellation_note TEXT NOT NULL DEFAULT ''")
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN cancelled_at {DateTimeField().db_type(connection)} NULL")
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN cancelled_by_id INTEGER NULL")
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN is_cancelled bool NOT NULL DEFAULT FALSE")
        cursor.execute(
            f"UPDATE {table} SET cancellation_note = %s, cancelled_at = %s, cancelled_by_id = %s, "
            "is_cancelled = %s WHERE id = %s",
            ["Legacy-Storno", cancelled_at, user.pk, True, charge.pk],
        )

    with _rehearse_immediate_fk_checks(), connection.schema_editor() as schema_editor:
        migration.remove_legacy_charge_cancellation_columns(apps, schema_editor)

    charge.refresh_from_db()
    audit_log.refresh_from_db()
    assert charge.deleted_at == cancelled_at
    assert charge.deleted_by == user
    assert charge.unit_price == Decimal("12.50")
    assert audit_log.action == BookingAuditLog.Action.DELETED
    assert not set(migration.LEGACY_CHARGE_COLUMNS) & charge_columns()

    Charge.objects.create(
        participant=charge.participant,
        kind=Charge.Kind.DRINK,
        description="Getränk",
        quantity=1,
        unit_price=Decimal("2.50"),
    )


@pytest.mark.django_db(transaction=True)
def test_legacy_charge_cleanup_is_a_noop_for_current_schema() -> None:
    executor = MigrationExecutor(connection)
    assert not executor.migration_plan(executor.loader.graph.leaf_nodes())
    before = charge_columns()

    with connection.schema_editor() as schema_editor:
        migration.remove_legacy_charge_cancellation_columns(apps, schema_editor)

    assert charge_columns() == before


@pytest.mark.django_db(transaction=True)
def test_legacy_charge_cleanup_removes_a_partial_legacy_schema() -> None:
    table = connection.ops.quote_name(Charge._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN cancellation_note TEXT NULL")

    with connection.schema_editor() as schema_editor:
        migration.remove_legacy_charge_cancellation_columns(apps, schema_editor)

    assert "cancellation_note" not in charge_columns()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_price_element_subsidy_migration_preserves_existing_camp_rate() -> None:
    executor = MigrationExecutor(connection)
    old_target = [("billing", "0013_remove_legacy_charge_cancellation_columns")]
    executor.migrate(old_target)
    old_apps = executor.loader.project_state(old_target).apps

    Camp = old_apps.get_model("billing", "Camp")
    Participant = old_apps.get_model("billing", "Participant")
    PriceRule = old_apps.get_model("billing", "PriceRule")
    OldCharge = old_apps.get_model("billing", "Charge")
    camp = Camp.objects.create(name="Migration", year=2030, foerdersatz=Decimal("0.4000"))
    participant = Participant.objects.create(camp=camp, first_name="Mia", last_name="Migration")
    eligible_rule = PriceRule.objects.create(
        camp=camp,
        kind="drink",
        name="Getränk",
        unit_price=Decimal("2.50"),
        foerderfaehig=True,
    )
    ineligible_charge = OldCharge.objects.create(
        participant=participant,
        kind="other",
        description="Ohne Förderung",
        unit_price=Decimal("5.00"),
        foerderfaehig=False,
    )

    new_target = [("billing", "0014_subsidy_rate_per_price_element")]
    executor = MigrationExecutor(connection)
    executor.migrate(new_target)
    new_apps = executor.loader.project_state(new_target).apps

    NewPriceRule = new_apps.get_model("billing", "PriceRule")
    NewCharge = new_apps.get_model("billing", "Charge")
    assert NewPriceRule.objects.get(pk=eligible_rule.pk).foerdersatz == Decimal("0.4000")
    assert NewCharge.objects.get(pk=ineligible_charge.pk).foerdersatz == Decimal("0")


@pytest.mark.django_db
def test_partner_authorization_migration_requires_fresh_invitation_and_acceptance() -> None:
    inviter = ParticipantFactory()
    invitee = ParticipantFactory(camp=inviter.camp)
    legacy_accepted = ParticipantBookingLink.objects.create(
        inviter=inviter,
        invitee=invitee,
        status=ParticipantBookingLink.Status.ACCEPTED,
    )
    pending = ParticipantBookingLink.objects.create(
        inviter=invitee,
        invitee=inviter,
        status=ParticipantBookingLink.Status.PENDING,
    )
    revoked = ParticipantBookingLink.objects.create(
        inviter=inviter,
        invitee=ParticipantFactory(camp=inviter.camp),
        status=ParticipantBookingLink.Status.REVOKED,
    )

    partner_authorization_migration.require_fresh_partner_authorization(apps, None)

    legacy_accepted.refresh_from_db()
    pending.refresh_from_db()
    revoked.refresh_from_db()
    assert legacy_accepted.status == ParticipantBookingLink.Status.REVOKED
    assert pending.status == ParticipantBookingLink.Status.REVOKED
    assert revoked.status == ParticipantBookingLink.Status.REVOKED


@pytest.mark.django_db
def test_booking_link_permissions_migration_removes_existing_role_mutation_rights() -> None:
    group_model = apps.get_model("auth", "Group")
    permission_model = apps.get_model("auth", "Permission")
    booking_link_permissions = permission_model.objects.filter(
        content_type__app_label="billing",
        content_type__model="participantbookinglink",
    )
    groups = [group_model.objects.create(name=name) for name in ("Admin", "Bearbeiter")]
    for group in groups:
        group.permissions.set(booking_link_permissions)

    booking_link_permissions_migration.remove_booking_link_mutation_permissions(apps, None)
    booking_link_permissions_migration.remove_booking_link_mutation_permissions(apps, None)

    for group in groups:
        assert set(
            group.permissions.filter(
                content_type__app_label="billing",
                content_type__model="participantbookinglink",
            ).values_list("codename", flat=True)
        ) == {"view_participantbookinglink"}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_kiosk_audit_migration_snapshots_existing_family_member_names() -> None:
    executor = MigrationExecutor(connection)
    old_target = [("billing", "0049_protect_kiosk_audit_family_members")]
    executor.migrate(old_target)
    old_apps = executor.loader.project_state(old_target).apps

    Camp = old_apps.get_model("billing", "Camp")
    Participant = old_apps.get_model("billing", "Participant")
    FamilyMember = old_apps.get_model("billing", "ParticipantFamilyMember")
    AuditLog = old_apps.get_model("billing", "KioskActionAuditLog")
    camp = Camp.objects.create(name="Migration", year=2030, is_active=True)
    participant = Participant.objects.create(camp=camp, first_name="Haupt", last_name="Konto")
    actor = FamilyMember.objects.create(
        guardian=participant,
        first_name="Akteur",
        last_name="Alt",
        role="companion",
    )
    target = FamilyMember.objects.create(
        guardian=participant,
        first_name="Ziel",
        last_name="Alt",
        role="child",
    )
    audit_log = AuditLog.objects.create(
        camp=camp,
        actor_participant=participant,
        actor_family_member=actor,
        target_participant=participant,
        target_family_member=target,
        action="quick_booked",
        description="Schnellbuchung erstellt.",
    )

    new_target = [("billing", "0050_kiosk_audit_display_name_snapshots")]
    executor = MigrationExecutor(connection)
    executor.migrate(new_target)
    new_apps = executor.loader.project_state(new_target).apps

    migrated_audit_log = new_apps.get_model("billing", "KioskActionAuditLog").objects.get(pk=audit_log.pk)
    assert migrated_audit_log.actor_display_name_snapshot == "Akteur Alt"
    assert migrated_audit_log.target_display_name_snapshot == "Ziel Alt"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_family_member_youth_group_migration_defaults_false_and_rolls_back() -> None:
    executor = MigrationExecutor(connection)
    old_target = [("billing", "0058_charge_family_member_attribution")]
    executor.migrate(old_target)
    old_apps = executor.loader.project_state(old_target).apps
    Camp = old_apps.get_model("billing", "Camp")
    Participant = old_apps.get_model("billing", "Participant")
    FamilyMember = old_apps.get_model("billing", "ParticipantFamilyMember")
    camp = Camp.objects.create(name="Migration", year=2030)
    participant = Participant.objects.create(camp=camp, first_name="Haupt", last_name="Konto")
    member = FamilyMember.objects.create(
        guardian=participant,
        first_name="Alt",
        last_name="Kind",
        role="child",
    )

    new_target = [("billing", "0059_participantfamilymember_is_youth_group")]
    executor = MigrationExecutor(connection)
    executor.migrate(new_target)
    new_member = (
        executor.loader.project_state(new_target)
        .apps.get_model("billing", "ParticipantFamilyMember")
        .objects.get(pk=member.pk)
    )
    assert new_member.is_youth_group is False

    executor = MigrationExecutor(connection)
    executor.migrate(old_target)
    with connection.cursor() as cursor:
        columns = {
            column.name
            for column in connection.introspection.get_table_description(cursor, "billing_participantfamilymember")
        }
    assert "is_youth_group" not in columns


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_shift_assignment_migration_preserves_legacy_null_identity() -> None:
    executor = MigrationExecutor(connection)
    old_target = [("billing", "0059_participantfamilymember_is_youth_group")]
    executor.migrate(old_target)
    old_apps = executor.loader.project_state(old_target).apps
    Camp = old_apps.get_model("billing", "Camp")
    Participant = old_apps.get_model("billing", "Participant")
    Shift = old_apps.get_model("billing", "Shift")
    ShiftAssignment = old_apps.get_model("billing", "ShiftAssignment")
    camp = Camp.objects.create(name="Shift Migration", year=2030)
    participant = Participant.objects.create(camp=camp, first_name="Legacy", last_name="Participant")
    shift = Shift.objects.create(camp=camp, name="Legacy Duty", date="2030-07-20")
    assignment = ShiftAssignment.objects.create(shift=shift, participant=participant)

    new_target = [("billing", "0060_shiftassignment_family_member")]
    executor = MigrationExecutor(connection)
    executor.migrate(new_target)
    new_assignment = (
        executor.loader.project_state(new_target)
        .apps.get_model("billing", "ShiftAssignment")
        .objects.get(pk=assignment.pk)
    )

    assert new_assignment.family_member_id is None


@pytest.mark.django_db(transaction=True)
def test_credit_payout_amount_migration_accepts_valid_historical_boundaries() -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(CREDIT_PAYOUT_OLD_TARGET)
        old_apps = executor.loader.project_state(CREDIT_PAYOUT_OLD_TARGET).apps
        payouts = _create_historical_credit_payouts(old_apps, [Decimal("0.01"), Decimal("99999999.99")])

        executor = MigrationExecutor(connection)
        executor.migrate(CREDIT_PAYOUT_NEW_TARGET)
        new_apps = executor.loader.project_state(CREDIT_PAYOUT_NEW_TARGET).apps
        migrated_amounts = list(
            new_apps.get_model("billing", "CreditPayout")
            .objects.filter(pk__in=[payout.pk for payout in payouts])
            .order_by("amount")
            .values_list("amount", flat=True)
        )

        assert migrated_amounts == [Decimal("0.01"), Decimal("99999999.99")]
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_credit_payout_amount_migration_preflight_rejects_invalid_historical_rows_without_mutation() -> None:
    old_credit_payout = None
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(CREDIT_PAYOUT_OLD_TARGET)
        old_apps = executor.loader.project_state(CREDIT_PAYOUT_OLD_TARGET).apps
        payouts = _create_historical_credit_payouts(old_apps, [Decimal("0.00"), Decimal("-0.01")])
        old_credit_payout = old_apps.get_model("billing", "CreditPayout")

        executor = MigrationExecutor(connection)
        with pytest.raises(RuntimeError) as exc_info:
            executor.migrate(CREDIT_PAYOUT_NEW_TARGET)

        assert str(exc_info.value) == (
            "CreditPayout migration preflight failed: 2 rows violate the amount contract "
            "(0.01 to 99999999.99 with at most 2 decimal places). Clean billing_creditpayout.amount "
            "manually before retrying; no rows were changed."
        )
        assert old_credit_payout.objects.filter(pk__in=[payout.pk for payout in payouts]).count() == 2
        assert set(
            old_credit_payout.objects.filter(pk__in=[payout.pk for payout in payouts]).values_list("amount", flat=True)
        ) == {Decimal("-0.01"), Decimal("0.00")}
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(cursor, "billing_creditpayout")
        assert "credit_payout_amount_valid" not in constraints
        assert "Private" not in str(exc_info.value)
    finally:
        if old_credit_payout is not None:
            old_credit_payout.objects.all().delete()
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_credit_payout_amount_migration_preflight_counts_sqlite_subcent_and_oversize_without_mutation() -> None:
    if connection.vendor != "sqlite":
        pytest.skip("SQLite stores subcent values despite DecimalField scale metadata")
    old_credit_payout = None
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(CREDIT_PAYOUT_OLD_TARGET)
        old_apps = executor.loader.project_state(CREDIT_PAYOUT_OLD_TARGET).apps
        payouts = _create_historical_credit_payouts(old_apps, [Decimal("0.011"), Decimal("100000000.00")])
        old_credit_payout = old_apps.get_model("billing", "CreditPayout")

        executor = MigrationExecutor(connection)
        with pytest.raises(RuntimeError, match="preflight failed: 2 rows"):
            executor.migrate(CREDIT_PAYOUT_NEW_TARGET)

        assert old_credit_payout.objects.filter(pk__in=[payout.pk for payout in payouts]).count() == 2
    finally:
        if old_credit_payout is not None:
            old_credit_payout.objects.all().delete()
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
def test_position_report_description_migration_backfills_only_proven_kiosk_descriptions(monkeypatch) -> None:
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(POSITION_REPORT_OLD_TARGET)
        old_apps = executor.loader.project_state(POSITION_REPORT_OLD_TARGET).apps
        Camp = old_apps.get_model("billing", "Camp")
        Participant = old_apps.get_model("billing", "Participant")
        FamilyMember = old_apps.get_model("billing", "ParticipantFamilyMember")
        OldCharge = old_apps.get_model("billing", "Charge")
        MealSignup = old_apps.get_model("billing", "MealSignup")
        AuditLog = old_apps.get_model("billing", "KioskActionAuditLog")
        db_alias = connection.alias

        camp = Camp.objects.using(db_alias).create(name="Positionsbericht Migration", year=2041)
        actor = Participant.objects.using(db_alias).create(camp=camp, first_name="Ada", last_name="Actor")
        partner = Participant.objects.using(db_alias).create(
            camp=camp,
            first_name="Peter",
            last_name="Partner",
        )
        family_member = FamilyMember.objects.using(db_alias).create(
            guardian=actor,
            first_name="Fiona",
            last_name="Familie",
            role="child",
        )
        renamed_family_member = FamilyMember.objects.using(db_alias).create(
            guardian=actor,
            first_name="Neu",
            last_name="Name",
            role="child",
        )
        conflicting_family_member = FamilyMember.objects.using(db_alias).create(
            guardian=actor,
            first_name="Konflikt",
            last_name="Familie",
            role="child",
        )
        separator_name_member = FamilyMember.objects.using(db_alias).create(
            guardian=actor,
            first_name="Anna",
            last_name="Müller",
            role="child",
        )

        family_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=family_member,
            kiosk_booked_by=actor,
            kind="food",
            description="Abendessen für Fiona Familie",
            unit_price=Decimal("8.00"),
        )
        MealSignup.objects.using(db_alias).create(
            participant=actor,
            family_member=family_member,
            meal_date="2041-07-01",
            meal="dinner",
            variant="normal_child",
            charge=family_charge,
        )
        assert AuditLog.objects.using(db_alias).filter(charge=family_charge).exists() is False
        missing_signup_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=family_member,
            kiosk_booked_by=actor,
            kind="food",
            description="Frühstück für Fiona Familie",
            unit_price=Decimal("6.00"),
        )
        renamed_target_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=renamed_family_member,
            kiosk_booked_by=actor,
            kind="food",
            description="Abendessen für Alt Name",
            unit_price=Decimal("8.00"),
        )
        MealSignup.objects.using(db_alias).create(
            participant=actor,
            family_member=renamed_family_member,
            meal_date="2041-07-02",
            meal="dinner",
            variant="normal_child",
            charge=renamed_target_charge,
        )
        conflicting_signup_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=family_member,
            kiosk_booked_by=actor,
            kind="food",
            description="Abendessen für Fiona Familie",
            unit_price=Decimal("8.00"),
        )
        MealSignup.objects.using(db_alias).create(
            participant=actor,
            family_member=conflicting_family_member,
            meal_date="2041-07-03",
            meal="dinner",
            variant="normal_child",
            charge=conflicting_signup_charge,
        )
        ambiguous_signup_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=family_member,
            kiosk_booked_by=actor,
            kind="food",
            description="Abendessen für Fiona Familie",
            unit_price=Decimal("8.00"),
        )
        for meal_date in ("2041-07-04", "2041-07-05"):
            MealSignup.objects.using(db_alias).create(
                participant=actor,
                family_member=family_member,
                meal_date=meal_date,
                meal="dinner",
                variant="normal_child",
                charge=ambiguous_signup_charge,
            )
        separator_name_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=separator_name_member,
            kiosk_booked_by=actor,
            kind="drink",
            description="Wasser (Kiosk) für Hans für Anna Müller",
            unit_price=Decimal("2.50"),
        )
        AuditLog.objects.using(db_alias).create(
            camp=camp,
            actor_participant=actor,
            target_participant=actor,
            target_family_member=separator_name_member,
            target_display_name_snapshot="Hans für Anna Müller",
            charge=separator_name_charge,
            action="quick_booked",
            description="Schnellbuchung erstellt.",
        )
        partner_quick_charge = OldCharge.objects.using(db_alias).create(
            participant=partner,
            kiosk_booked_by=actor,
            kind="drink",
            description="Wasser (Kiosk) für Peter Partner",
            unit_price=Decimal("2.50"),
        )
        AuditLog.objects.using(db_alias).create(
            camp=camp,
            actor_participant=actor,
            target_participant=partner,
            target_display_name_snapshot="Peter Partner",
            charge=partner_quick_charge,
            action="quick_booked",
            description="Schnellbuchung erstellt.",
        )
        partner_meal_charge = OldCharge.objects.using(db_alias).create(
            participant=partner,
            kiosk_booked_by=actor,
            kind="food",
            description="Menü für Helfer Abendessen",
            unit_price=Decimal("8.00"),
        )
        AuditLog.objects.using(db_alias).create(
            camp=camp,
            actor_participant=actor,
            target_participant=partner,
            target_display_name_snapshot="Peter Partner",
            charge=partner_meal_charge,
            action="meal_booked",
            description="Essensanmeldung gespeichert.",
        )
        manual_charge = OldCharge.objects.using(db_alias).create(
            participant=actor,
            family_member=family_member,
            kind="donation",
            description="Spende für Neu Familie",
            unit_price=Decimal("25.00"),
        )
        unproven_kiosk_charge = OldCharge.objects.using(db_alias).create(
            participant=partner,
            kiosk_booked_by=actor,
            kind="drink",
            description="Unbelegt für Peter Partner",
            unit_price=Decimal("2.50"),
        )
        ambiguous_charge = OldCharge.objects.using(db_alias).create(
            participant=partner,
            kiosk_booked_by=actor,
            kind="drink",
            description="Artikel für Alt für Name",
            unit_price=Decimal("2.50"),
        )
        for snapshot in ("Alt für Name", "Name"):
            AuditLog.objects.using(db_alias).create(
                camp=camp,
                actor_participant=actor,
                target_participant=partner,
                target_display_name_snapshot=snapshot,
                charge=ambiguous_charge,
                action="quick_booked",
                description="Schnellbuchung erstellt.",
            )

        position_report_migration = importlib.import_module(
            "billing.migrations.0068_charge_position_report_description"
        )
        monkeypatch.setattr(position_report_migration, "BATCH_SIZE", 3, raising=False)
        executor = MigrationExecutor(connection)
        with CaptureQueriesContext(connection) as migration_queries:
            executor.migrate(POSITION_REPORT_NEW_TARGET)
        new_apps = executor.loader.project_state(POSITION_REPORT_NEW_TARGET).apps
        NewCharge = new_apps.get_model("billing", "Charge")
        expected = {
            family_charge.pk: "Abendessen",
            missing_signup_charge.pk: None,
            renamed_target_charge.pk: None,
            conflicting_signup_charge.pk: None,
            ambiguous_signup_charge.pk: None,
            separator_name_charge.pk: "Wasser (Kiosk)",
            partner_quick_charge.pk: "Wasser (Kiosk)",
            partner_meal_charge.pk: "Menü für Helfer Abendessen",
            manual_charge.pk: None,
            unproven_kiosk_charge.pk: None,
            ambiguous_charge.pk: None,
        }
        assert (
            dict(
                NewCharge.objects.using(db_alias)
                .filter(pk__in=expected)
                .values_list("pk", "position_report_description")
            )
            == expected
        )
        audit_table = AuditLog._meta.db_table
        meal_signup_table = MealSignup._meta.db_table
        audit_queries = [
            query["sql"] for query in migration_queries.captured_queries if f'FROM "{audit_table}"' in query["sql"]
        ]
        meal_signup_queries = [
            query["sql"]
            for query in migration_queries.captured_queries
            if f'FROM "{meal_signup_table}"' in query["sql"]
        ]
        assert len(audit_queries) == 4
        assert len(meal_signup_queries) == 4
        assert all(" IN (" in query for query in audit_queries)
        assert all(" IN (" in query for query in meal_signup_queries)

        with connection.schema_editor() as schema_editor:
            position_report_migration.backfill_position_report_descriptions(new_apps, schema_editor)
        assert (
            dict(
                NewCharge.objects.using(db_alias)
                .filter(pk__in=expected)
                .values_list("pk", "position_report_description")
            )
            == expected
        )
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first", ["0107_customcostcenter", "0108_operator_policy"])
def test_billing_merge_preserves_existing_cost_centers_and_settings(first):
    base = [("billing", "0106_passkeyauthenticationattempt")]
    branch = [("billing", first)]
    merged = [("billing", "0109_merge_cost_centers_settings")]
    try:
        MigrationExecutor(connection).migrate(base)
        executor = MigrationExecutor(connection)
        executor.migrate(branch)
        previous = executor.loader.project_state(branch).apps
        if first == "0107_customcostcenter":
            camp = previous.get_model("billing", "Camp").objects.create(name="Musterlager", year=2026)
            center = previous.get_model("billing", "CustomCostCenter").objects.create(
                camp=camp, code="custom_31", name="Zeltmaterial", name_key="zeltmaterial"
            )
        else:
            policy = previous.get_model("billing", "OperatorPolicy").objects.create(
                section="backup", actor_id=7, interval=390
            )
            limits = previous.get_model("billing", "RuntimeLimits").objects.create(
                source="admin",
                actor_id=7,
                consent_bytes=1024,
                camp_bytes=123456789,
                person_bytes=1024,
                receipt_count=100,
                pending_count=25,
            )

        executor = MigrationExecutor(connection)
        executor.migrate(merged)
        current = executor.loader.project_state(merged).apps
        centers = current.get_model("billing", "CustomCostCenter").objects
        policies = current.get_model("billing", "OperatorPolicy").objects
        revisions = current.get_model("billing", "RuntimeLimits").objects
        if first == "0107_customcostcenter":
            assert centers.get(pk=center.pk, camp_id=camp.pk).name == "Zeltmaterial"
            assert not policies.exists()
            assert not revisions.exists()
        else:
            assert not centers.exists()
            assert policies.get(pk=policy.pk).interval == 390
            assert revisions.get(pk=limits.pk).camp_bytes == 123456789
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first_branch", ["0107_customcostcenter", "0107_login_email_change"])
def test_cost_centers_and_login_email_upgrade_from_either_branch(first_branch: str) -> None:
    """Join either 0107 history without replaying its schema changes or losing existing data."""
    base = [("billing", "0106_passkeyauthenticationattempt")]
    branch = [("billing", first_branch)]
    merged = [("billing", "0108_merge_cost_centers_and_login_email")]
    try:
        MigrationExecutor(connection).migrate(base)
        old = MigrationExecutor(connection).migrate(branch).apps
        user = old.get_model("auth", "User").objects.create(username="migration-user", email="old@example.test")
        profile = old.get_model("billing", "UserProfile").objects.create(user=user, phone="0106")
        if first_branch == "0107_customcostcenter":
            camp = old.get_model("billing", "Camp").objects.create(name="Migration", year=2049)
            old.get_model("billing", "CustomCostCenter").objects.create(
                camp=camp, code="custom-784", name="Material", name_key="material", created_by=user
            )
        else:
            old.get_model("billing", "LoginEmailChangeRequest").objects.create(
                user=user, previous_email=user.email, new_email="new@example.test", account_state_fingerprint="a" * 64
            )

        joined = MigrationExecutor(connection).migrate(merged).apps
        assert joined.get_model("billing", "UserProfile").objects.get(pk=profile.pk).external_identity_managed is False
        centers = joined.get_model("billing", "CustomCostCenter").objects
        changes = joined.get_model("billing", "LoginEmailChangeRequest").objects
        if first_branch == "0107_customcostcenter":
            assert centers.get(created_by_id=user.pk).name == "Material"
            assert not changes.exists()
        else:
            assert changes.get(user_id=user.pk).new_email == "new@example.test"
            assert not centers.exists()

        restored = MigrationExecutor(connection).migrate(base).apps
        assert restored.get_model("auth", "User").objects.get(pk=user.pk).email == "old@example.test"
        assert restored.get_model("billing", "UserProfile").objects.get(pk=profile.pk).phone == "0106"
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first", ["0108_merge_cost_centers_and_login_email", "0110_restrict_push_provider"])
def test_login_email_settings_merge_preserves_both_upgrade_paths(first):
    """Upgrade released login-email and draft settings histories without replaying either."""
    graph = MigrationExecutor(connection).loader.graph
    target = ("billing", "0111_merge_login_email_and_settings")
    leaves = graph.leaf_nodes("billing")
    assert len(leaves) == 1 and target in graph.forwards_plan(leaves[0])
    try:
        MigrationExecutor(connection).migrate([("billing", "0106_passkeyauthenticationattempt")])
        old = MigrationExecutor(connection).migrate([("billing", first)]).apps
        user = old.get_model("auth", "User").objects.create(username="merge-user", email="existing@example.test")
        camp = old.get_model("billing", "Camp").objects.create(name="Musterlager", year=2026)
        center = old.get_model("billing", "CustomCostCenter").objects.create(
            camp=camp, code="custom_31", name="Material", name_key="material", created_by=user
        )
        old.get_model("billing", "DailySettlementBackupSettings").objects.create(pk=1, enabled=True)
        if first == "0108_merge_cost_centers_and_login_email":
            old.get_model("billing", "UserProfile").objects.create(user=user, external_identity_managed=True)
            old.get_model("billing", "LoginEmailChangeRequest").objects.create(
                user=user, previous_email=user.email, new_email="new@example.test", account_state_fingerprint="a" * 64
            )
        else:
            old.get_model("billing", "OperatorPolicy").objects.create(
                section="push", actor_id=user.pk, provider="https://push.example.test"
            )
        current = MigrationExecutor(connection).migrate([target]).apps
        assert current.get_model("auth", "User").objects.get(pk=user.pk).email == user.email
        assert (
            current.get_model("billing", "CustomCostCenter")
            .objects.get(pk=center.pk, camp_id=camp.pk, created_by_id=user.pk)
            .name_key
            == "material"
        )
        assert current.get_model("billing", "DailySettlementBackupSettings").objects.get(pk=1).enabled
        changes = current.get_model("billing", "LoginEmailChangeRequest").objects
        policies = current.get_model("billing", "OperatorPolicy").objects
        if first == "0108_merge_cost_centers_and_login_email":
            assert current.get_model("billing", "UserProfile").objects.get(user_id=user.pk).external_identity_managed
            assert changes.get(user_id=user.pk, previous_email=user.email).new_email == "new@example.test"
            assert not policies.exists()
        else:
            assert policies.get(section="push", actor_id=user.pk).provider == "https://push.example.test"
            assert not changes.exists()
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first", ["0110_camp_tariff_mode", "0111_merge_login_email_and_settings"])
def test_tariff_settings_merge_preserves_existing_data(first):
    """Upgrade either deployed branch while retaining the shared cost center and login history."""
    target = ("billing", "0112_merge_tariffs_and_settings")
    graph = MigrationExecutor(connection).loader.graph
    leaves = graph.leaf_nodes("billing")
    assert len(leaves) == 1 and target in graph.forwards_plan(leaves[0])
    assert {parent.key for parent in graph.node_map[target].parents} == {
        ("billing", "0110_camp_tariff_mode"),
        ("billing", "0111_merge_login_email_and_settings"),
    }
    try:
        MigrationExecutor(connection).migrate([("billing", "0106_passkeyauthenticationattempt")])
        old = MigrationExecutor(connection).migrate([("billing", first)]).apps
        user = old.get_model("auth", "User").objects.create(username="tariff-admin", email="old@example.test")
        camp = old.get_model("billing", "Camp").objects.create(name="Sommerlager", year=2026)
        old.get_model("billing", "CustomCostCenter").objects.create(
            camp=camp, code="custom_31", name="Material", name_key="material", created_by=user
        )
        old.get_model("billing", "LoginEmailChangeRequest").objects.create(
            user=user, previous_email=user.email, new_email="new@example.test", account_state_fingerprint="a" * 64
        )
        person = old.get_model("billing", "Participant").objects.create(
            camp=camp, first_name="Mika", last_name="Muster"
        )
        if first == "0110_camp_tariff_mode":
            camp.tariff_mode = "group"
            camp.save(update_fields=["tariff_mode"])
            group = old.get_model("billing", "CustomTariffGroup").objects.create(
                camp=camp,
                name="Gruppe",
                name_key="gruppe",
                subsidy_rate=Decimal("0.3750"),
                created_by=user,
                changed_by=user,
                is_active=False,
            )
            person.tariff_group = group
            person.tariff_group_changed_by = user
            person.tariff_group_changed_at = timezone.now()
            person.save()
        else:
            old.get_model("billing", "OperatorPolicy").objects.create(section="backup", actor_id=user.pk, interval=390)
            old.get_model("billing", "RuntimeLimits").objects.create(
                source="admin",
                actor_id=user.pk,
                consent_bytes=1024,
                camp_bytes=123456789,
                person_bytes=1024,
                receipt_count=100,
                pending_count=25,
            )
        current = MigrationExecutor(connection).migrate([target]).apps
        assert (
            current.get_model("billing", "CustomCostCenter").objects.get(camp_id=camp.pk, created_by_id=user.pk).code
            == "custom_31"
        )
        change = current.get_model("billing", "LoginEmailChangeRequest").objects.get(user_id=user.pk)
        assert change.user.email == change.previous_email == "old@example.test"
        assert change.new_email == "new@example.test"
        member = current.get_model("billing", "Participant").objects.get(pk=person.pk)
        policies = current.get_model("billing", "OperatorPolicy").objects
        limits = current.get_model("billing", "RuntimeLimits").objects
        if first == "0110_camp_tariff_mode":
            assert member.camp.tariff_mode == "group"
            assert member.tariff_group_id == group.pk
            assert member.tariff_group.subsidy_rate == Decimal("0.3750")
            assert not member.tariff_group.is_active
            assert member.tariff_group_changed_by_id == user.pk
            assert member.tariff_group_changed_at == person.tariff_group_changed_at
            assert not policies.exists() and not limits.exists()
        else:
            assert member.camp.tariff_mode == "personal"
            assert member.tariff_group_id is None
            assert policies.get(section="backup", actor_id=user.pk).interval == 390
            assert limits.get(actor_id=user.pk).camp_bytes == 123456789
    finally:
        _restore_current_migration_state()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_participant_entry_nonce_preserves_historical_entries_and_the_kiosk_key():
    previous = [("billing", "0114_payment_audit_updated")]
    target = [("billing", "0115_participant_entry_nonce")]
    old = MigrationExecutor(connection).migrate(previous).apps
    camp = old.get_model("billing", "Camp").objects.create(name="Sommerlager", year=2026)
    person = old.get_model("billing", "Participant").objects.create(camp=camp, first_name="Alex", last_name="Beispiel")
    kiosk_key = uuid4()
    for key in (kiosk_key, None):
        old.get_model("billing", "Charge").objects.create(
            participant_id=person.pk,
            kind="other",
            description="Material",
            unit_price=5,
            kiosk_confirmation_nonce=key,
        )
        old.get_model("billing", "Payment").objects.create(
            participant_id=person.pk, paid_on=timezone.localdate(), amount=5
        )

    current = MigrationExecutor(connection).migrate(target).apps
    for model in ("Charge", "Payment"):
        entries = current.get_model("billing", model).objects.filter(participant_id=person.pk)
        first, second = entries.filter(entry_nonce__isnull=True)
        nonce = uuid4()
        entries.filter(pk=first.pk).update(entry_nonce=nonce, deleted_at=timezone.now())
        with pytest.raises(IntegrityError), transaction.atomic():
            entries.filter(pk=second.pk).update(entry_nonce=nonce)
    assert current.get_model("billing", "Charge").objects.filter(kiosk_confirmation_nonce=kiosk_key).exists()

    rolled_back = MigrationExecutor(connection).migrate(previous).apps
    assert rolled_back.get_model("billing", "Charge").objects.get(kiosk_confirmation_nonce=kiosk_key).unit_price == 5
    assert rolled_back.get_model("billing", "Payment").objects.filter(participant_id=person.pk, amount=5).count() == 2


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_private_catalog_upgrade_preserves_shift_journal_and_blocks_destructive_rollback():
    from django.db.migrations.exceptions import IrreversibleError

    previous = [("billing", "0117_offline_shift_operation")]
    target = [("billing", "0118_private_offline_catalog")]
    moment = timezone.now()
    old = MigrationExecutor(connection).migrate(previous).apps
    receipt = old.get_model("billing", "OfflineShiftOperation").objects.create(
        owner="a" * 64,
        authorization="b" * 64,
        state="committed",
        choice="c" * 32,
        assignment_id=17,
        resolved_at=moment,
        expires_at=moment + timedelta(minutes=10),
    )
    current = MigrationExecutor(connection).migrate(target).apps
    journal = current.get_model("billing", "OfflineShiftOperation")
    upgraded = journal.objects.get(pk=receipt.pk)
    assert upgraded.kind == "shift" and upgraded.assignment_id == 17
    assert upgraded.choice == receipt.choice and upgraded.resolved_at == moment
    assert upgraded.charge_id is None and upgraded.catalog_id is None

    # Empty catalog permits reversing just 0118 without losing a historical shift.
    restored = MigrationExecutor(connection).migrate(previous).apps
    assert restored.get_model("billing", "OfflineShiftOperation").objects.get(pk=receipt.pk).assignment_id == 17
    current = MigrationExecutor(connection).migrate(target).apps
    catalog = current.get_model("billing", "OfflineCatalog").objects.create(
        camp_id=1,
        issued_at=moment,
        expires_at=moment + timedelta(hours=1),
        logout_tag="d" * 64,
    )
    journal = current.get_model("billing", "OfflineShiftOperation")
    paid = journal.objects.create(
        catalog=catalog,
        owner="a" * 64,
        authorization="b" * 64,
        state="committed",
        kind="drink",
        choice="e" * 32,
        charge_id=23,
        resolved_at=moment,
        expires_at=catalog.expires_at,
    )
    with pytest.raises(IrreversibleError, match="Buchungsbelege"):
        MigrationExecutor(connection).migrate(previous)
    assert journal.objects.get(pk=paid.pk).charge_id == 23
    assert journal.objects.get(pk=receipt.pk).assignment_id == 17
    assert not MigrationExecutor(connection).migration_plan(target)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_branding_upgrade_keeps_offline_catalog_and_protects_existing_branding():
    from django.db.migrations.exceptions import IrreversibleError

    previous = [("billing", "0118_private_offline_catalog")]
    target = [("billing", "0119_instance_branding")]
    old = MigrationExecutor(connection).migrate(previous).apps
    moment = timezone.now()
    catalog = old.get_model("billing", "OfflineCatalog").objects.create(
        camp_id=1,
        issued_at=moment,
        expires_at=moment + timedelta(hours=1),
        logout_tag="a" * 64,
    )
    current = MigrationExecutor(connection).migrate(target).apps
    assert not current.get_model("billing", "InstanceBranding").objects.exists()
    restored = MigrationExecutor(connection).migrate(previous).apps
    assert restored.get_model("billing", "OfflineCatalog").objects.get(pk=catalog.pk).logout_tag == catalog.logout_tag
    current = MigrationExecutor(connection).migrate(target).apps
    branding = current.get_model("billing", "InstanceBranding")
    branding.objects.create(pk=1, display_name="Bungalowfahrt")
    with pytest.raises(IrreversibleError, match="Erscheinungsbild"):
        MigrationExecutor(connection).migrate(previous)
    assert branding.objects.get(pk=1).display_name == "Bungalowfahrt"
    assert current.get_model("billing", "OfflineCatalog").objects.filter(pk=catalog.pk).exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("restore_current_schema")
def test_datev_profile_upgrade_preserves_settlement_and_protects_revision_history(settings):
    import json

    from django.db.migrations.exceptions import IrreversibleError

    previous = [("billing", "0119_instance_branding")]
    target = [("billing", "0120_datev_profile_revision")]
    old = MigrationExecutor(connection).migrate(previous).apps
    camp = old.get_model("billing", "Camp").objects.create(name="Testlager", year=2026)
    snapshot = {"demo": {"amount": "17.25"}}
    run = old.get_model("billing", "SettlementRun").objects.create(
        camp=camp, version=1, total_paid=Decimal("17.25"), cost_center_data=snapshot
    )
    profile = {
        "header": {
            "consultant_number": "12345",
            "client_number": "67890",
            "fiscal_year_start": "2026-01-01",
            "account_length": 4,
            "chart_of_accounts": "03",
            "batch_name": "Testlager",
            "currency": "EUR",
        },
        "rules": [{"kind": "payment", "category": "Bar", "account": "1234", "counter_account": "5678", "side": "S"}],
    }
    settings.DATEV_EXPORT_CONFIG = json.dumps({str(camp.pk): profile})

    def check_legacy_data(state):
        saved = state.get_model("billing", "SettlementRun").objects.get(pk=run.pk, camp_id=camp.pk, version=1)
        assert saved.total_paid == Decimal("17.25")
        assert saved.cost_center_data == snapshot

    current = MigrationExecutor(connection).migrate(target).apps
    check_legacy_data(current)
    assert not current.get_model("billing", "DatevProfileRevision").objects.exists()

    restored = MigrationExecutor(connection).migrate(previous).apps
    check_legacy_data(restored)
    assert "billing_datevprofilerevision" not in connection.introspection.table_names()

    current = MigrationExecutor(connection).migrate(target).apps
    journal = current.get_model("billing", "DatevProfileRevision")
    assert not journal.objects.exists()
    journal.objects.create(camp_id=camp.pk, actor_id=1, revision=1, action="import", profile=profile)
    journal.objects.create(camp_id=camp.pk, actor_id=1, revision=2, action="fallback", profile={})
    with pytest.raises(IrreversibleError, match="DATEV-Profilhistorie"):
        MigrationExecutor(connection).migrate(previous)
    assert list(journal.objects.filter(camp_id=camp.pk).values_list("profile", flat=True)) == [{}, profile]
    assert not MigrationExecutor(connection).migration_plan(target)
    check_legacy_data(current)
