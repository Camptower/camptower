"""Public settings and outbox integration with a simulated Cloudflare HTTPS boundary."""

import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from billing.email_delivery import (
    is_email_configuration_usable,
    queue_information_email_batch,
    send_configuration_test_email,
    send_due_email_deliveries,
)
from billing.models import EmailConfiguration, EmailDelivery, EmailTestLog, InstanceBranding
from tests.factories import ParticipantFactory, SuperUserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def api(settings):
    settings.LOCAL_TEST_INSTANCE = False
    config = EmailConfiguration.load()
    config.provider = "cloudflare"
    config.cloudflare_account_id = "a" * 32
    config.set_cloudflare_token("synthetic-token")
    config.from_email = "sender@example.test"
    config.enabled = True
    config.save()
    with patch("billing.cloudflare_email.http.client.HTTPSConnection") as https, patch("smtplib.SMTP") as smtp:
        yield config, https.return_value
        smtp.assert_not_called()


def response(connection, status, result):
    reply = connection.getresponse.return_value
    reply.status = status
    reply.read.return_value = json.dumps(result).encode()


def test_admin_settings_switch_and_direct_test(client, api, caplog):
    config, connection = api
    config.provider = "smtp"
    config.save()
    InstanceBranding.objects.create(pk=1, display_name="Sommerfahrt")
    client.force_login(SuperUserFactory())
    url = reverse("email-settings")
    page = client.get(url)
    assert b'id="id_provider"' in page.content
    assert b"Cloudflare einrichten" in page.content
    response(
        connection,
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "queued": ["owner@example.test"],
                "delivered": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    data = {
        "action": "test",
        "provider": "cloudflare",
        "enabled": "on",
        "cloudflare_account_id": "b" * 32,
        "cloudflare_token": "new-synthetic-token",
        "from_email": "sender@example.test",
        "test_recipient": "owner@example.test",
    }
    result = client.post(url, data)
    assert result.status_code == 302
    config.refresh_from_db()
    assert config.provider == "cloudflare" and config.last_tested_at
    assert EmailTestLog.objects.get().status == "success"
    assert EmailTestLog.objects.get().recipient_email == ""
    assert connection.request.call_count == 1
    assert json.loads(connection.request.call_args.kwargs["body"])["to"] == "owner@example.test"
    assert (
        json.loads(connection.request.call_args.kwargs["body"])["subject"]
        == "Test der E-Mail-Einstellungen für Sommerfahrt"
    )
    response(connection, 403, {"success": False, "errors": [{"code": 10208, "message": "private response"}]})
    result = client.post(url, data)
    assert result.status_code == 200
    assert EmailTestLog.objects.get(status="failed").error_code == "10208"
    for secret in ["new-synthetic-token", "private response", config.cloudflare_token_encrypted]:
        assert secret not in result.content.decode() and secret not in caplog.text


@pytest.mark.parametrize("provider", ["smtp", "cloudflare"])
@pytest.mark.parametrize("allowed", [(), ("other@example.test",)])
def test_staging_blocks_outbox_and_test_even_with_injected_connection(api, settings, provider, allowed):
    config, connection = api
    config.provider = provider
    config.host = "smtp.example.test"
    config.save()
    settings.EMAIL_STAGING_ALLOWLIST = allowed
    participant = ParticipantFactory(email="synthetic@example.test")
    queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Private",
        body="Private",
        created_by=SuperUserFactory(),
    )
    with pytest.raises(OSError):
        send_configuration_test_email(config, participant.email)
    assert (
        send_due_email_deliveries(
            connection=mail.get_connection("django.core.mail.backends.locmem.EmailBackend")
        ).failed
        == 1
    )
    assert EmailDelivery.objects.get().last_error_code == "recipient_blocked"
    assert not mail.outbox
    connection.request.assert_not_called()


@pytest.mark.parametrize(
    "name,expected",
    [
        ("", "CampTower"),
        ("Fliegerlager Nord", "Fliegerlager Nord"),
        ("Test\r\nBcc: invalid", "CampTower"),
    ],
)
def test_local_instance_never_contacts_provider(api, settings, name, expected):
    InstanceBranding.objects.create(pk=1, display_name=name)
    config, connection = api
    settings.LOCAL_TEST_INSTANCE = True
    settings.EMAIL_STAGING_ALLOWLIST = ("owner@example.test",)
    send_configuration_test_email(config, "OWNER@example.test")
    assert mail.outbox[0].subject == f"Test der E-Mail-Einstellungen für {expected}"
    assert mail.outbox[0].to == ["OWNER@example.test"]
    assert config.from_email in mail.outbox[0].from_email
    assert len(mail.outbox) == 1
    connection.request.assert_not_called()


@pytest.mark.parametrize(
    "status,code,expected",
    [(403, 10208, "failed"), (409, 10206, "pending"), (429, 10004, "pending"), (0, None, "failed")],
)
def test_recovery_api_pipeline(kiosk_client, api, caplog, status, code, expected):
    config, connection = api
    assert is_email_configuration_usable(config)
    owner = ParticipantFactory(email="synthetic@example.test")
    owner.pin.set_pin("2468")
    owner.pin.save()
    assert kiosk_client.post(reverse("kiosk-pin-recovery-request"), {"email": owner.email}).status_code == 302
    call_command("run_account_recovery_worker")
    delivery = EmailDelivery.objects.get()
    if status:
        response(connection, status, {"success": False, "errors": [{"code": code, "message": "private response"}]})
    else:
        connection.getresponse.side_effect = TimeoutError("private response")
    send_due_email_deliveries()
    delivery.refresh_from_db()
    assert delivery.status == expected
    assert delivery.attempts == 1
    if expected == "pending":
        response(
            connection,
            200,
            {
                "success": True,
                "errors": [],
                "result": {
                    "queued": [],
                    "delivered": [owner.email],
                    "suppressed_recipients": [],
                    "permanent_bounces": [],
                },
            },
        )
        EmailDelivery.objects.update(next_attempt_at=timezone.now() - timedelta(seconds=1))
        assert send_due_email_deliveries().sent == 1
    else:
        assert send_due_email_deliveries().sent == 0
        assert connection.request.call_count == 1
    for secret in [owner.email, "synthetic-token", "private response", delivery.subject]:
        assert secret not in caplog.text


def test_rotate_provider_token_with_existing_smtp_command(api, settings):
    config, _ = api
    config.set_password("synthetic-password")
    config.save()
    settings.SECRET_KEY_FALLBACKS = [settings.SECRET_KEY]
    settings.SECRET_KEY = "different-primary-for-test"
    call_command("reencrypt_email_credentials")
    settings.SECRET_KEY_FALLBACKS = []
    config.refresh_from_db()
    assert config.get_password() == "synthetic-password"
    assert config.get_cloudflare_token() == "synthetic-token"


def test_ambiguous_login_change_does_not_duplicate_activation(client, api):
    from tests.factories import UserFactory

    _, connection = api
    user = UserFactory(username="local-admin", email="before@example.test", password="test-local-only-123")
    client.force_login(user)
    client.post(
        reverse("account-email-change"), {"new_email": "after@example.test", "current_password": "test-local-only-123"}
    )
    confirmation = EmailDelivery.objects.get(login_email_change__isnull=False)
    connection.getresponse.side_effect = TimeoutError()
    assert send_due_email_deliveries().failed == 1
    confirmation.refresh_from_db()
    assert confirmation.login_email_change.token_digest is not None
    assert send_due_email_deliveries().sent == 0
    assert connection.request.call_count == 1


def test_settlement_preserves_frozen_pdf_and_escaped_html(api):
    import base64

    from billing.email_delivery import queue_settlement_email_batch
    from billing.services import create_settlement_run
    from tests.factories import ChargeFactory

    _, connection = api
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="recipient@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    batch = queue_settlement_email_batch(
        run=run, settlement_ids=[run.settlements.get().pk], subject="Abrechnung", body="<Hinweis>", created_by=admin
    )
    frozen = bytes(batch.deliveries.get().attachment_content)
    response(
        connection,
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "queued": [participant.email],
                "delivered": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    assert send_due_email_deliveries().sent == 1
    body = json.loads(connection.request.call_args.kwargs["body"])
    assert "&lt;Hinweis&gt;" in body["html"]
    assert base64.b64decode(body["attachments"][0]["content"]) == frozen
    assert batch.deliveries.get().attachment_content is None


@pytest.mark.parametrize(
    "outcome", ["delivered", "queued", "permanent_bounces", "suppressed_recipients", "unknown", "timeout", "plan"]
)
def test_api_result_never_falls_back_to_smtp_after_provider_switch(api, outcome):
    config, connection = api
    participant = ParticipantFactory(email="synthetic@example.test")
    queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Private",
        body="Private",
        created_by=SuperUserFactory(),
    )
    result = {"queued": [], "delivered": [], "permanent_bounces": [], "suppressed_recipients": []}
    if outcome in result:
        result[outcome] = [participant.email]
    if outcome == "timeout":
        connection.getresponse.side_effect = TimeoutError()
    elif outcome == "plan":
        response(connection, 403, {"success": False, "errors": [{"code": 10208}]})
    else:
        response(connection, 200, {"success": True, "errors": [], "result": result})
    send_due_email_deliveries()
    delivery = EmailDelivery.objects.get()
    assert delivery.status == ("sent" if outcome in ("delivered", "queued") else "failed")
    config.provider = "smtp"
    config.host = "smtp.example.test"
    config.save()
    EmailDelivery.objects.update(next_attempt_at=timezone.now() - timedelta(days=1))
    assert send_due_email_deliveries().sent == 0
    assert connection.request.call_count == 1


def test_cloudflare_idna_settings_test_preserves_display_and_original_config(api, client, settings):
    config, connection = api
    client.force_login(SuperUserFactory())
    settings.EMAIL_STAGING_ALLOWLIST = ("parent+case@xn--mller-kva.test",)
    recipient = "Parent+Case@xn--mller-kva.test"
    response(
        connection,
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "queued": [recipient],
                "delivered": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    result = client.post(
        reverse("email-settings"),
        {
            "action": "test",
            "enabled": "on",
            "provider": "cloudflare",
            "cloudflare_account_id": config.cloudflare_account_id,
            "from_email": "Team@bücher.test",
            "from_name": "Törchen",
            "reply_to": "Antwort@bücher.test",
            "test_recipient": "Parent+Case@müller.test",
        },
    )
    assert result.status_code == 302
    assert EmailTestLog.objects.get().status == "success"
    config.refresh_from_db()
    assert config.from_email == "Team@bücher.test" and config.reply_to == "Antwort@bücher.test"
    payload = json.loads(connection.request.call_args.kwargs["body"])
    assert payload["from"] == {"address": "Team@xn--bcher-kva.test", "name": "Törchen"}
    assert payload["reply_to"] == "Antwort@xn--bcher-kva.test"
    assert payload["to"] == recipient


@pytest.mark.parametrize("allowlist", [(), ("other@müller.test",), ("parent@muller.test",), ("parent@xn--.test",)])
def test_cloudflare_idna_does_not_bypass_allowlist(api, settings, allowlist):
    config, connection = api
    settings.EMAIL_STAGING_ALLOWLIST = allowlist
    with pytest.raises(OSError, match="recipient_blocked"):
        send_configuration_test_email(config, "parent@müller.test")
    connection.request.assert_not_called()


def test_cloudflare_idna_outbox_keeps_unicode_recipient_and_matches_ascii_result(api, settings):
    config, connection = api
    config.from_email = "team@bücher.test"
    config.save()
    participant = ParticipantFactory(email="parent@müller.test")
    settings.EMAIL_STAGING_ALLOWLIST = ("parent@müller.test",)
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Info",
        body="Text",
        created_by=SuperUserFactory(),
    )
    response(
        connection,
        200,
        {
            "success": True,
            "errors": [],
            "result": {
                "delivered": ["parent@xn--mller-kva.test"],
                "queued": [],
                "permanent_bounces": [],
                "suppressed_recipients": [],
            },
        },
    )
    assert send_due_email_deliveries().sent == 1
    assert batch.deliveries.get().recipient_email == participant.email
    assert json.loads(connection.request.call_args.kwargs["body"])["to"] == "parent@xn--mller-kva.test"


def test_smtp_keeps_existing_literal_allowlist_and_recipient_normalization(api, settings):
    config, connection = api
    config.provider = "smtp"
    settings.LOCAL_TEST_INSTANCE = True
    settings.EMAIL_STAGING_ALLOWLIST = ("parent@xn--mller-kva.test",)
    with pytest.raises(OSError, match="recipient_blocked"):
        send_configuration_test_email(config, "Parent@müller.test")
    settings.EMAIL_STAGING_ALLOWLIST = ("parent@müller.test",)
    send_configuration_test_email(config, "Parent@müller.test")
    assert mail.outbox[0].to == ["parent@müller.test"]
    connection.request.assert_not_called()


@pytest.mark.parametrize("field", ["from_email", "reply_to", "test_recipient"])
def test_cloudflare_settings_refuse_invalid_idna_without_saving(api, client, field):
    config, connection = api
    client.force_login(SuperUserFactory())
    data = {
        "action": "test",
        "provider": "cloudflare",
        "enabled": "on",
        "cloudflare_account_id": config.cloudflare_account_id,
        "from_email": "updated@example.test",
        "reply_to": "reply@example.test",
        "test_recipient": "parent@example.test",
    }
    data[field] = "person@xn--a.test"
    result = client.post(reverse("email-settings"), data)
    assert field in result.context["form"].errors
    config.refresh_from_db()
    assert config.from_email == "sender@example.test"
    connection.request.assert_not_called()
