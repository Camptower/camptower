"""Operator policy gates and worker refresh behavior for Web Push."""

from unittest.mock import Mock, patch

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_worker_uses_db_policy_for_single_pass():
    policy = Mock(enabled=True, interval=45)
    with (
        patch("billing.management.commands.run_push_worker.push_policy", return_value=policy),
        patch(
            "billing.management.commands.run_push_worker.generate_scheduled_notifications", return_value=2
        ) as generate,
        patch("billing.management.commands.run_push_worker.send_due_push_messages") as send,
        patch("billing.management.commands.run_push_worker.cleanup_push_messages") as cleanup,
    ):
        call_command("run_push_worker", stdout=Mock())
    generate.assert_called_once_with()
    send.assert_called_once_with()
    cleanup.assert_called_once_with()


def test_worker_disabled_db_policy_does_not_process_or_log_each_loop_pass():
    policy = Mock(enabled=False, interval=45)
    output = Mock()
    with (
        patch("billing.management.commands.run_push_worker.push_policy", return_value=policy),
        patch("billing.management.commands.run_push_worker.generate_scheduled_notifications") as generate,
        patch("billing.management.commands.run_push_worker.send_due_push_messages") as send,
        patch("billing.management.commands.run_push_worker.cleanup_push_messages") as cleanup,
    ):
        call_command("run_push_worker", stdout=output)
    generate.assert_not_called()
    send.assert_not_called()
    cleanup.assert_not_called()


def test_worker_explicit_interval_overrides_policy_interval():
    policy = Mock(enabled=True, interval=45)
    with (
        patch("billing.management.commands.run_push_worker.push_policy", return_value=policy),
        patch("billing.management.commands.run_push_worker.generate_scheduled_notifications", return_value=0),
        patch("billing.management.commands.run_push_worker.send_due_push_messages"),
        patch("billing.management.commands.run_push_worker.cleanup_push_messages"),
    ):
        call_command("run_push_worker", interval=17)


def test_worker_reloads_policy_and_sleep_interval_each_loop(monkeypatch):
    from billing.operator_policy import PushPolicy

    policies = iter(
        [
            PushPolicy(False, "mailto:test@example.test", 11, 1),
            PushPolicy(True, "mailto:test@example.test", 23, 2),
        ]
    )
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    with (
        patch("billing.management.commands.run_push_worker.push_policy", side_effect=lambda: next(policies)),
        patch(
            "billing.management.commands.run_push_worker.generate_scheduled_notifications", return_value=1
        ) as generate,
        patch("billing.management.commands.run_push_worker.send_due_push_messages"),
        patch("billing.management.commands.run_push_worker.cleanup_push_messages"),
        patch("billing.management.commands.run_push_worker.time.sleep", side_effect=sleep),
        pytest.raises(KeyboardInterrupt),
    ):
        call_command("run_push_worker", loop=True)
    assert sleeps == [11, 23]
    generate.assert_called_once_with()


def test_worker_explicit_interval_applies_to_every_sleep():
    from billing.operator_policy import PushPolicy

    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        raise KeyboardInterrupt

    with (
        patch(
            "billing.management.commands.run_push_worker.push_policy",
            return_value=PushPolicy(True, "mailto:t@example.test", 60, 1),
        ),
        patch("billing.management.commands.run_push_worker.generate_scheduled_notifications", return_value=0),
        patch("billing.management.commands.run_push_worker.send_due_push_messages"),
        patch("billing.management.commands.run_push_worker.cleanup_push_messages"),
        patch("billing.management.commands.run_push_worker.time.sleep", side_effect=sleep),
        pytest.raises(KeyboardInterrupt),
    ):
        call_command("run_push_worker", loop=True, interval=17)
    assert sleeps == [17]


def test_send_rechecks_policy_before_each_dispatch():
    from billing.notifications import send_due_push_messages

    disabled = Mock(enabled=False, interval=45, subject="mailto:example@example.test")
    with (
        patch("billing.notifications.push_policy", return_value=disabled),
        patch("billing.notifications.PushMessage.objects.filter") as query,
        patch("billing.notifications.webpush") as webpush,
    ):
        result = send_due_push_messages()
    query.assert_not_called()
    webpush.assert_not_called()
    assert result.sent == 0


def test_push_policy_db_disabled_overrides_legacy_enabled(settings):
    from billing.models import OperatorPolicy
    from billing.operator_policy import push_policy

    settings.WEB_PUSH_ENABLED = True
    OperatorPolicy.objects.create(
        section="push", actor_id=1, enabled=False, interval=45, subject="mailto:example@example.test"
    )
    assert push_policy().enabled is False


def test_push_policy_legacy_fallback_preserves_existing_behavior(settings):
    from billing.operator_policy import push_policy

    settings.WEB_PUSH_ENABLED = True
    settings.WEB_PUSH_VAPID_SUBJECT = "mailto:legacy@example.test"
    settings.WEB_PUSH_WORKER_INTERVAL_SECONDS = 63
    policy = push_policy()
    assert (policy.enabled, policy.subject, policy.interval, policy.revision) == (
        True,
        "mailto:legacy@example.test",
        63,
        0,
    )
