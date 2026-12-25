"""Append-only runtime limit settings and one-time environment import."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.core.management import call_command
from django.db import close_old_connections, connection, connections, transaction
from django.test import override_settings

from billing import runtime_limits as api
from billing.models import RuntimeLimits
from tests.factories import SuperUserFactory

pytestmark = pytest.mark.django_db


SETTINGS = {
    "CONSENT_CAMP_ATTACHMENT_QUOTA_BYTES": 512 * 1024 * 1024,
    "EXPENSE_RECEIPT_CAMP_QUOTA_BYTES": 512 * 1024 * 1024,
    "EXPENSE_RECEIPT_PARTICIPANT_QUOTA_BYTES": 64 * 1024 * 1024,
    "EXPENSE_RECEIPT_PARTICIPANT_MAX_COUNT": 100,
    "KIOSK_EXPENSE_PENDING_REQUEST_LIMIT": 25,
}
LIMIT_FIELDS = ("consent_bytes", "camp_bytes", "person_bytes", "receipt_count", "pending_count")
VALUES = dict(zip(LIMIT_FIELDS, SETTINGS.values(), strict=True))


def test_current_limits_falls_back_to_env_settings_without_database_write():
    with override_settings(**SETTINGS):
        limits = api.current_limits()
    assert limits.pk is None
    assert {field: getattr(limits, field) for field in LIMIT_FIELDS} == VALUES
    assert RuntimeLimits.objects.count() == 0


def test_saved_revision_overrides_settings_and_preserves_previous_revision():
    actor = SuperUserFactory()
    first = api.save_limits(values=VALUES, actor_id=actor.pk, source="setup", expected_revision=0)
    updated = {**VALUES, "consent_bytes": VALUES["consent_bytes"] + 100}
    second = api.save_limits(values=updated, actor_id=actor.pk, source="admin", expected_revision=first.pk)

    assert api.current_limits().pk == second.pk
    assert api.current_limits().consent_bytes == updated["consent_bytes"]
    assert RuntimeLimits.objects.count() == 2
    assert RuntimeLimits.objects.get(pk=first.pk).consent_bytes == VALUES["consent_bytes"]


@pytest.mark.parametrize("value", [0, -1, True, 2**63])
def test_save_limits_rejects_invalid_byte_value(value):
    actor = SuperUserFactory()
    invalid = {**VALUES, "consent_bytes": value}
    with pytest.raises((ValueError, TypeError)):
        api.save_limits(values=invalid, actor_id=actor.pk, source="admin", expected_revision=0)


def test_save_limits_rejects_unknown_fields_and_stale_revision():
    actor = SuperUserFactory()
    with pytest.raises((ValueError, TypeError)):
        api.save_limits(
            values={**VALUES, "file_path": "/tmp/x"}, actor_id=actor.pk, source="admin", expected_revision=0
        )
    api.save_limits(values=VALUES, actor_id=actor.pk, source="admin", expected_revision=0)
    with pytest.raises(api.StaleLimits):
        api.save_limits(values=VALUES, actor_id=actor.pk, source="admin", expected_revision=0)


def test_runtime_limits_have_no_auto_granted_model_permissions():
    assert RuntimeLimits._meta.default_permissions == ()


def test_consent_upload_consumer_uses_saved_database_limit():
    from billing.consent_uploads import ConsentCampAttachmentQuotaExceeded, enforce_camp_attachment_quota
    from tests.factories import CampFactory

    actor = SuperUserFactory()
    limits = {**VALUES, "consent_bytes": 1}
    api.save_limits(values=limits, actor_id=actor.pk, source="admin", expected_revision=0)
    camp = CampFactory()
    with transaction.atomic(), pytest.raises(ConsentCampAttachmentQuotaExceeded):
        enforce_camp_attachment_quota(camp.pk, 2)


def test_kiosk_pending_consumer_uses_saved_database_limit():
    from billing.services import ExpensePendingRequestLimitExceeded, _enforce_kiosk_expense_limits
    from tests.factories import ExpenseFactory

    actor = SuperUserFactory()
    limits = {**VALUES, "pending_count": 1}
    api.save_limits(values=limits, actor_id=actor.pk, source="admin", expected_revision=0)
    existing = ExpenseFactory()
    candidate = ExpenseFactory.build(participant=existing.participant, camp=existing.camp)
    with transaction.atomic(), pytest.raises(ExpensePendingRequestLimitExceeded):
        _enforce_kiosk_expense_limits(candidate, 0)


def test_environment_import_is_explicit_idempotent_and_does_not_overwrite():
    SuperUserFactory()
    with override_settings(**SETTINGS):
        call_command("import_runtime_limits")
        first = api.current_limits()
        call_command("import_runtime_limits")
    assert first.source == "import"
    assert api.current_limits().pk == first.pk
    assert RuntimeLimits.objects.count() == 1


def test_environment_import_does_not_create_settings_without_user():
    with override_settings(**SETTINGS):
        call_command("import_runtime_limits")
    assert RuntimeLimits.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_updates_from_same_revision_only_append_one_row():
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL row locks required")
    actor = SuperUserFactory()
    start = Barrier(2, timeout=10)

    def update(value):
        close_old_connections()
        try:
            start.wait()
            changed = {**VALUES, "consent_bytes": value}
            try:
                result = api.save_limits(values=changed, actor_id=actor.pk, source="admin", expected_revision=0)
                return ("saved", result.pk)
            except api.StaleLimits:
                return ("stale", None)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(update, [VALUES["consent_bytes"] + 1, VALUES["consent_bytes"] + 2]))
    assert sorted(result[0] for result in results) == ["saved", "stale"]
    assert RuntimeLimits.objects.count() == 1


def test_environment_import_rejects_unrepresentable_values_without_partial_revision():
    from django.core.management.base import CommandError

    SuperUserFactory()
    with override_settings(KIOSK_EXPENSE_PENDING_REQUEST_LIMIT=2**31), pytest.raises(CommandError):
        call_command("import_runtime_limits")
    assert not RuntimeLimits.objects.exists()
