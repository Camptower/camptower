import hashlib
import logging
import smtplib
import time
from datetime import timedelta
from io import StringIO
from unittest.mock import Mock, patch

import pytest
from django.contrib.messages import get_messages
from django.core import mail
from django.core.mail import get_connection
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from billing.email_credentials import EmailCredentialError
from billing.email_delivery import (
    EMAIL_RETRY_DELAYS,
    EmailDeliveryResult,
    information_recipient_mapping,
    queue_information_email_batch,
    queue_settlement_email_batch,
    resolve_information_recipients,
    resolve_settlement_recipients,
    send_due_email_deliveries,
    settlement_recipient_mapping,
)
from billing.email_forms import InformationEmailForm
from billing.models import (
    AccountRecoveryToken,
    CampAnnouncement,
    EmailBatch,
    EmailConfiguration,
    EmailDelivery,
    EmailTestLog,
    ManualDispatchPreview,
    PushMessage,
)
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP, HUEBERS_GROUP
from billing.services import create_settlement_run
from tests.factories import (
    CampFactory,
    ChargeFactory,
    GroupFactory,
    ParticipantFactory,
    SuperUserActorFactory,
    SuperUserFactory,
    UserFactory,
)


@pytest.mark.django_db
def test_deleting_recovery_token_cascades_queued_email_delivery():
    user = UserFactory()
    token = AccountRecoveryToken.objects.create(
        kind=AccountRecoveryToken.Kind.USER_PASSWORD,
        user=user,
        credential_fingerprint="f" * 64,
    )
    batch = EmailBatch.objects.create(
        kind=EmailBatch.Kind.ACCOUNT_RECOVERY,
        subject="Passwort zurücksetzen",
        body="Link",
    )
    delivery = EmailDelivery.objects.create(
        batch=batch,
        account_recovery=token,
        recipient_email="user@example.test",
        recipient_names=[],
        dedupe_key="account-recovery:1",
        subject=batch.subject,
        body_text=batch.body,
    )

    token.delete()

    assert not EmailDelivery.objects.filter(pk=delivery.pk).exists()


@pytest.mark.django_db
def test_email_configuration_encrypts_smtp_password(settings):
    settings.SECRET_KEY = "test-only-secret-key-with-more-than-fifty-characters-123456"
    admin = SuperUserFactory()
    configuration = EmailConfiguration.load()

    configuration.set_password("smtp-secret")
    configuration.updated_by = admin
    configuration.save()

    configuration.refresh_from_db()
    assert configuration.password_encrypted
    assert "smtp-secret" not in configuration.password_encrypted
    assert configuration.get_password() == "smtp-secret"
    assert configuration.updated_by == admin


@pytest.mark.django_db
def test_information_batch_groups_selected_participants_by_normalized_address():
    admin = SuperUserFactory()
    first = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="Family@example.test")
    second = ParticipantFactory(
        camp=first.camp,
        first_name="Grace",
        last_name="Hopper",
        email="family@example.test",
    )

    batch = queue_information_email_batch(
        camp=first.camp,
        participant_ids=[first.pk, second.pk],
        subject="Treffpunkt",
        body="Wir treffen uns um 18 Uhr.",
        created_by=admin,
    )

    assert batch.kind == EmailBatch.Kind.INFORMATION
    assert batch.subject == "Treffpunkt"
    assert batch.body == "Wir treffen uns um 18 Uhr."
    assert batch.created_by == admin
    delivery = batch.deliveries.get()
    assert delivery.recipient_email == "family@example.test"
    assert delivery.recipient_names == ["Ada Lovelace", "Grace Hopper"]
    expected_digest = hashlib.sha256(b"family@example.test").hexdigest()
    assert delivery.dedupe_key == f"information:{expected_digest}"
    assert delivery.recipient_email not in str(delivery)
    assert str(delivery) == f"E-Mail-Zustellung {delivery.pk} (Ausstehend)"


@pytest.mark.django_db
def test_information_email_includes_sender_footer_at_end_of_delivery_body():
    admin = SuperUserFactory(first_name="Ada", last_name="Admin")
    participant = ParticipantFactory(email="participant@example.test")

    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Treffpunkt",
        body="Wir treffen uns um 18 Uhr.",
        created_by=admin,
    )

    delivery = batch.deliveries.get()
    assert delivery.body_text == ("Wir treffen uns um 18 Uhr.\n\n---\nGesendet von: Ada Admin")


@pytest.mark.django_db
def test_information_batch_hashes_a_maximum_length_valid_recipient_address():
    admin = SuperUserFactory()
    long_email = f"{'a' * 64}@{'b' * 63}.{'c' * 63}.{'d' * 56}.test"
    participant = ParticipantFactory(email=long_email)

    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Treffpunkt",
        body="Wir treffen uns um 18 Uhr.",
        created_by=admin,
    )

    delivery = batch.deliveries.get()
    field_limit = EmailDelivery._meta.get_field("dedupe_key").max_length
    assert delivery.recipient_email == long_email
    assert delivery.dedupe_key == f"information:{hashlib.sha256(long_email.encode()).hexdigest()}"
    assert len(delivery.dedupe_key) <= field_limit


@pytest.mark.django_db
def test_settlement_batch_maps_each_selected_snapshot_to_its_current_recipient():
    admin = SuperUserFactory()
    first = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="ada@example.test")
    second = ParticipantFactory(camp=first.camp, first_name="Grace", last_name="Hopper", email="grace@example.test")
    ChargeFactory(participant=first)
    ChargeFactory(participant=second)
    run = create_settlement_run(first.camp, admin)
    first_snapshot = run.settlements.get(participant=first)
    second_snapshot = run.settlements.get(participant=second)

    batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[second_snapshot.pk],
        subject="Abrechnung",
        body="Im Anhang findest du deine Abrechnung.",
        created_by=admin,
    )

    assert batch.kind == EmailBatch.Kind.SETTLEMENT
    assert batch.settlement_run == run
    delivery = batch.deliveries.get()
    assert delivery.settlement == second_snapshot
    assert delivery.recipient_email == "grace@example.test"
    assert delivery.recipient_names == ["Grace Hopper"]
    assert delivery.dedupe_key == f"settlement:{second_snapshot.pk}"
    assert not batch.deliveries.filter(settlement=first_snapshot).exists()


@pytest.mark.django_db
def test_worker_sends_one_private_information_message_from_web_configuration():
    admin = SuperUserFactory()
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="ADA@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.port = 587
    configuration.username = "mailer"
    configuration.set_password("smtp-secret")
    configuration.security = EmailConfiguration.Security.STARTTLS
    configuration.from_name = "Fliegerlager"
    configuration.from_email = "lager@example.test"
    configuration.reply_to = "antwort@example.test"
    configuration.save()
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Treffpunkt",
        body="<Bitte> morgen um 8 Uhr.",
        created_by=admin,
    )

    result = send_due_email_deliveries(
        connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    assert result.sent == 1
    assert result.retried == 0
    assert result.failed == 0
    delivery = batch.deliveries.get()
    assert delivery.status == EmailDelivery.Status.SENT
    assert delivery.attempts == 1
    assert delivery.sent_at is not None
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["ada@example.test"]
    assert message.cc == []
    assert message.bcc == []
    assert message.from_email == "Fliegerlager <lager@example.test>"
    assert message.reply_to == ["antwort@example.test"]
    assert message.body == delivery.body_text
    assert message.body.endswith(f"Gesendet von: {admin.get_username()}")
    assert message.alternatives[0].mimetype == "text/html"
    assert "&lt;Bitte&gt; morgen um 8 Uhr." in message.alternatives[0].content


@pytest.mark.django_db
def test_meal_information_mime_preserves_confirmed_text_and_escapes_html(client):
    sender = UserFactory(first_name="Team", last_name="A & B")
    sender.groups.add(GroupFactory(name=HUEBERS_GROUP))
    person = ParticipantFactory(email="gast@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.from_email = "lager@example.test"
    configuration.save()
    client.force_login(sender)
    url = reverse("information-email-compose", args=[person.camp_id])
    assert url.encode() in client.get(reverse("camp-meal-overview", args=[person.camp_id])).content
    subject = 'Abendessen <neu> & "Frist"'
    body = "12.07.2030 um 18:00 Uhr\r\nPreis: 7,50 €\r\n\r\n<img src=x> &amp; 'Test'"
    data = {"subject": subject, "body": body, "channels": "email", "participants": [str(person.pk)]}
    preview = client.post(url, {**data, "action": "preview"})
    assert not EmailDelivery.objects.exists()
    confirm = {**data, "action": "confirm", "preview_token": preview.context["preview_token"]}
    assert client.post(url, confirm).status_code == 302
    client.post(url, confirm)
    delivery = EmailDelivery.objects.get()
    connection = get_connection("django.core.mail.backends.locmem.EmailBackend")
    assert send_due_email_deliveries(connection=connection).sent == 1
    assert send_due_email_deliveries(connection=connection).sent == 0
    message = mail.outbox[0].message()
    assert message.get_content_type() == "multipart/alternative"
    plain, rich = message.iter_parts()
    assert plain.get_content_type() == "text/plain"
    assert rich.get_content_type() == "text/html"
    expected = body.replace("\r\n", "\n") + "\n\n---\nGesendet von: Team A & B"
    assert delivery.body_text.replace("\r\n", "\n") == expected
    assert plain.get_content().replace("\r\n", "\n").rstrip("\n") == expected
    html = rich.get_content()
    assert '<html lang="de">' in html
    assert 'name="viewport"' in html
    assert "<main" in html
    assert "Abendessen &lt;neu&gt; &amp; &quot;Frist&quot;</h1>" in html
    assert "<p>12.07.2030 um 18:00 Uhr<br>Preis: 7,50 €</p>" in html
    assert "<p>&lt;img src=x&gt; &amp;amp; &#x27;Test&#x27;</p>" in html
    assert "<img" not in html
    assert "Gesendet von: Team A &amp; B" in html


@pytest.mark.django_db
def test_worker_attaches_pdf_from_selected_settlement_snapshot():
    admin = SuperUserFactory()
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="ada@example.test")
    participant.camp.iban = "DE02120300000000202051"
    participant.camp.save(update_fields=["iban", "updated_at"])
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_name = "Fliegerlager"
    configuration.from_email = "lager@example.test"
    configuration.save()
    batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Im Anhang findest du deine Abrechnung.",
        created_by=admin,
    )
    delivery = batch.deliveries.get()
    frozen_attachment = bytes(delivery.attachment_content)
    assert frozen_attachment.startswith(b"%PDF-")
    assert delivery.attachment_filename == f"abrechnung-{snapshot.pk}-v{run.version}.pdf"
    assert delivery.attachment_sha256 == hashlib.sha256(frozen_attachment).hexdigest()

    participant.camp.iban = "DE89370400440532013000"
    participant.camp.save(update_fields=["iban", "updated_at"])

    result = send_due_email_deliveries(
        connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    assert result.sent == 1
    message = mail.outbox[0]
    attachment = message.attachments[0]
    assert attachment.filename == f"abrechnung-{snapshot.pk}-v{run.version}.pdf"
    assert attachment.mimetype == "application/pdf"
    assert attachment.content == frozen_attachment


@pytest.mark.django_db
def test_admin_manages_smtp_configuration_without_rendering_stored_password(client):
    admin = SuperUserFactory()
    configuration = EmailConfiguration.load()
    configuration.host = "smtp.example.test"
    configuration.port = 465
    configuration.username = "mailer"
    configuration.security = EmailConfiguration.Security.SSL
    configuration.set_password("old-secret")
    configuration.save()
    client.force_login(admin)

    response = client.get(reverse("email-settings"))

    assert response.status_code == 200
    assert b"SMTP-Host" in response.content
    assert b"old-secret" not in response.content
    assert configuration.password_encrypted.encode() not in response.content

    response = client.post(
        reverse("email-settings"),
        {
            "action": "save",
            "enabled": "on",
            "host": "smtp.example.test",
            "port": "465",
            "username": "mailer",
            "password": "",
            "security": EmailConfiguration.Security.SSL,
            "from_name": "Fliegerlager",
            "from_email": "lager@example.test",
            "reply_to": "antwort@example.test",
            "timeout": "15",
        },
    )

    assert response.status_code == 302
    configuration.refresh_from_db()
    assert configuration.enabled is True
    assert configuration.host == "smtp.example.test"
    assert configuration.port == 465
    assert configuration.username == "mailer"
    assert configuration.security == EmailConfiguration.Security.SSL
    assert configuration.from_name == "Fliegerlager"
    assert configuration.from_email == "lager@example.test"
    assert configuration.reply_to == "antwort@example.test"
    assert configuration.timeout == 15
    assert configuration.get_password() == "old-secret"
    assert configuration.updated_by == admin


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field_name", "changed_value"),
    [
        ("host", "attacker.example.test"),
        ("port", "465"),
        ("username", "attacker"),
        ("security", EmailConfiguration.Security.SSL),
    ],
)
@patch("billing.email_views.send_configuration_test_email")
def test_admin_cannot_test_changed_smtp_endpoint_with_retained_password(
    send_test,
    client,
    field_name,
    changed_value,
):
    admin = UserFactory(email="admin@example.test")
    admin.groups.add(GroupFactory(name=ADMIN_GROUP))
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.port = 587
    configuration.username = "mailer"
    configuration.security = EmailConfiguration.Security.STARTTLS
    configuration.from_name = "Fliegerlager"
    configuration.from_email = "lager@example.test"
    configuration.set_password("old-secret")
    configuration.save()
    client.force_login(admin)
    form_data = {
        "action": "test",
        "enabled": "on",
        "host": "smtp.example.test",
        "port": "587",
        "username": "mailer",
        "password": "",
        "security": EmailConfiguration.Security.STARTTLS,
        "from_name": "Fliegerlager",
        "from_email": "lager@example.test",
        "reply_to": "",
        "timeout": "15",
        "test_recipient": "test-recipient@example.test",
    }
    form_data[field_name] = changed_value

    response = client.post(reverse("email-settings"), form_data)

    assert response.status_code == 200
    assert b"Verbindungsdaten" in response.content
    send_test.assert_not_called()
    assert not EmailTestLog.objects.exists()
    configuration.refresh_from_db()
    assert configuration.host == "smtp.example.test"
    assert configuration.port == 587
    assert configuration.username == "mailer"
    assert configuration.security == EmailConfiguration.Security.STARTTLS
    assert configuration.get_password() == "old-secret"


@pytest.mark.django_db
@patch("billing.email_views.send_configuration_test_email")
def test_disabled_smtp_configuration_cannot_rebind_retained_password(send_test, client):
    admin = UserFactory(email="admin@example.test")
    admin.groups.add(GroupFactory(name=ADMIN_GROUP))
    configuration = EmailConfiguration.load()
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("old-secret")
    configuration.save()
    client.force_login(admin)

    response = client.post(
        reverse("email-settings"),
        {
            "action": "test",
            "host": "attacker.example.test",
            "port": "587",
            "username": "",
            "password": "",
            "security": EmailConfiguration.Security.STARTTLS,
            "from_name": "Fliegerlager",
            "from_email": "lager@example.test",
            "reply_to": "",
            "timeout": "15",
            "test_recipient": "test-recipient@example.test",
        },
    )

    assert response.status_code == 200
    assert b"Verbindungsdaten" in response.content
    send_test.assert_not_called()
    configuration.refresh_from_db()
    assert configuration.enabled is False
    assert configuration.host == "smtp.example.test"
    assert configuration.get_password() == "old-secret"


@pytest.mark.django_db
def test_admin_must_replace_stored_smtp_password_after_secret_key_rotation(client, settings):
    settings.SECRET_KEY = "old-test-secret-key-with-more-than-fifty-characters-123456"
    admin = SuperUserFactory()
    configuration = EmailConfiguration.load()
    configuration.host = "smtp.example.test"
    configuration.username = "mailer"
    configuration.from_email = "lager@example.test"
    configuration.set_password("old-secret")
    configuration.save()
    settings.SECRET_KEY = "new-test-secret-key-with-more-than-fifty-characters-654321"
    client.force_login(admin)

    response = client.post(
        reverse("email-settings"),
        {
            "action": "save",
            "enabled": "on",
            "host": "smtp.example.test",
            "port": "587",
            "username": "mailer",
            "password": "",
            "security": EmailConfiguration.Security.STARTTLS,
            "from_name": "Fliegerlager",
            "from_email": "lager@example.test",
            "reply_to": "",
            "timeout": "15",
        },
    )

    assert response.status_code == 200
    assert b"neues SMTP-Passwort" in response.content
    configuration.refresh_from_db()
    assert configuration.enabled is False
    with pytest.raises(EmailCredentialError):
        configuration.get_password()


@pytest.mark.django_db
def test_email_configuration_rejects_sender_name_header_newlines(client):
    admin = SuperUserFactory()
    client.force_login(admin)

    response = client.post(
        reverse("email-settings"),
        {
            "action": "save",
            "enabled": "on",
            "host": "smtp.example.test",
            "port": "587",
            "username": "mailer",
            "password": "smtp-secret",
            "security": EmailConfiguration.Security.STARTTLS,
            "from_name": "Fliegerlager\nBcc: attacker@example.test",
            "from_email": "lager@example.test",
            "reply_to": "",
            "timeout": "15",
        },
    )

    assert response.status_code == 200
    assert b"keinen Zeilenumbruch" in response.content
    configuration = EmailConfiguration.load()
    assert configuration.enabled is False
    assert configuration.from_name == ""


@pytest.mark.django_db
@patch("billing.email_views.send_configuration_test_email")
def test_admin_saves_configuration_and_sends_explicit_test_message(send_test, client):
    admin = SuperUserFactory(email="admin@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "old-smtp.example.test"
    configuration.port = 465
    configuration.username = "old-mailer"
    configuration.security = EmailConfiguration.Security.SSL
    configuration.from_name = "Fliegerlager"
    configuration.from_email = "lager@example.test"
    configuration.set_password("old-secret")
    configuration.save()
    client.force_login(admin)

    response = client.post(
        reverse("email-settings"),
        {
            "action": "test",
            "enabled": "on",
            "host": "smtp.example.test",
            "port": "587",
            "username": "mailer",
            "password": "replacement-secret",
            "security": EmailConfiguration.Security.STARTTLS,
            "from_name": "Fliegerlager",
            "from_email": "lager@example.test",
            "reply_to": "",
            "timeout": "15",
            "test_recipient": "test-recipient@example.test",
        },
    )

    assert response.status_code == 302
    configuration = EmailConfiguration.load()
    send_test.assert_called_once_with(configuration, "test-recipient@example.test")
    assert configuration.host == "smtp.example.test"
    assert configuration.port == 587
    assert configuration.username == "mailer"
    assert configuration.security == EmailConfiguration.Security.STARTTLS
    assert configuration.get_password() == "replacement-secret"
    assert configuration.last_tested_at is not None
    assert configuration.last_tested_by == admin
    test_log = EmailTestLog.objects.get()
    assert test_log.requested_by == admin
    assert test_log.recipient_email == "test-recipient@example.test"
    assert test_log.status == EmailTestLog.Status.SUCCESS
    assert test_log.error_code == ""


@pytest.mark.django_db
def test_editor_cannot_open_email_settings(client):
    editor = UserFactory()
    editor.groups.add(GroupFactory(name=EDITOR_GROUP))
    client.force_login(editor)

    response = client.get(reverse("email-settings"))

    assert response.status_code == 302
    assert reverse("login") in response["Location"]


def _assert_no_dispatch():
    assert not EmailBatch.objects.exists()
    assert not EmailDelivery.objects.exists()
    assert not PushMessage.objects.exists()
    assert not CampAnnouncement.objects.exists()


@pytest.fixture(params=["information", "settlement"])
def manual_message(request, logged_in_admin):
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.save()
    participant = ParticipantFactory(email="selected@example.test")
    data = {"subject": "Briefing", "body": "Morgen um 9 Uhr."}
    if request.param == "information":
        url = reverse("information-email-compose", args=[participant.camp_id])
        return url, "participants", {**data, "participants": [str(participant.pk)], "channels": "email"}
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, logged_in_admin)
    url = reverse("settlement-email-compose", args=[run.pk])
    return url, "settlements", {**data, "settlements": [str(run.settlements.get().pk)]}


@pytest.mark.django_db
def test_manual_message_starts_empty_and_bulk_actions_only_change_selection(client, manual_message):
    url, field, data = manual_message
    response = client.get(url)
    assert not response.context["form"][field].value()
    assert b'value="confirm"' not in response.content
    if field == "participants":
        assert not response.context["form"]["channels"].value()
        assert not response.context["form"]["show_in_kiosk"].value()

    draft = {"subject": "Noch ohne Nachricht", "body": ""}
    for action, selection in [("select_all", data[field]), ("clear", [])]:
        response = client.post(url, {**draft, "action": action})
        form = response.context["form"]
        assert form[field].value() == selection
        assert form["subject"].value() == draft["subject"]
        assert not form["body"].value()
        assert not response.context["preview_token"]
        assert b'value="confirm"' not in response.content
        draft[field] = selection
    _assert_no_dispatch()


@pytest.mark.django_db
def test_manual_message_rejects_missing_selection_and_keeps_draft(client, manual_message):
    url, field, data = manual_message
    for action in ("preview", "confirm"):
        response = client.post(url, {**data, field: [], "action": action})
        assert response.status_code == 200
        assert response.context["form"].has_error(field, "required")
        assert response.context["form"]["body"].value() == data["body"]
        assert not response.context["preview_token"]
        assert b'value="confirm"' not in response.content
    _assert_no_dispatch()


@pytest.mark.django_db
def test_information_requires_explicit_channel_even_for_valid_email(client, logged_in_admin):
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.save()
    participant = ParticipantFactory(email="selected@example.test")
    url = reverse("information-email-compose", args=[participant.camp_id])
    data = {"subject": "Briefing", "body": "Um 9 Uhr.", "participants": [participant.pk]}
    for action in ("preview", "confirm"):
        response = client.post(url, {**data, "action": action})
        assert response.context["form"].has_error("channels", "required")
        assert not response.context["preview_token"]
        assert b'value="confirm"' not in response.content
    _assert_no_dispatch()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "change", ["subject", "body", "camp", "missing", "invalid", "expired", "user", "permission", "csrf"]
)
def test_manual_message_requires_unchanged_authorized_preview(client, logged_in_admin, manual_message, change):
    url, _, data = manual_message
    preview = client.post(url, {**data, "action": "preview"})
    token = preview.context["preview_token"]
    assert token
    assert b'value="confirm"' in preview.content
    _assert_no_dispatch()
    confirmation = {**data, "action": "confirm", "preview_token": token}
    if change in ("subject", "body"):
        confirmation[change] += " geändert"
    elif change == "camp":
        camp = preview.context["camp"]
        camp.year += 1
        camp.save()
    elif change == "missing":
        del confirmation["preview_token"]
    elif change == "invalid":
        confirmation["preview_token"] += "x"
    elif change == "user":
        client.force_login(SuperUserActorFactory())
    elif change == "permission":
        logged_in_admin.groups.clear()
    elif change == "csrf":
        client = Client(enforce_csrf_checks=True)
        client.force_login(logged_in_admin)
    with patch("django.core.signing.time.time", return_value=time.time() + (3601 if change == "expired" else 0)):
        response = client.post(url, confirmation)
    if change == "permission":
        assert response.status_code == 302
        assert response.url.startswith(reverse("login"))
    elif change == "csrf":
        assert response.status_code == 403
    else:
        assert response.status_code == 200
        assert response.context["form"].non_field_errors()
        assert not response.context["preview_token"]
        assert b'value="confirm"' not in response.content
    _assert_no_dispatch()


@pytest.mark.django_db
def test_disabled_email_refuses_preview_and_invalidates_confirmation(client, manual_message):
    url, _, data = manual_message
    preview = {**data, "action": "preview"}
    token = client.post(url, preview).context["preview_token"]
    assert token
    confirmation = {**data, "action": "confirm", "preview_token": token}
    EmailConfiguration.objects.update(enabled=False)
    rejected = client.post(url, confirmation)
    assert rejected.status_code == 200
    assert "deaktiviert" in str(rejected.context["form"].non_field_errors())
    assert not rejected.context["preview_token"]
    _assert_no_dispatch()

    EmailConfiguration.objects.update(enabled=True)
    assert client.post(url, confirmation).status_code == 200
    _assert_no_dispatch()
    EmailConfiguration.objects.update(enabled=False)
    unavailable = client.post(url, preview)
    assert "deaktiviert" in str(unavailable.context["form"].non_field_errors())
    assert b'value="confirm"' not in unavailable.content
    _assert_no_dispatch()


@pytest.mark.django_db
def test_preview_storage_expires_independently_of_the_signed_form(client, manual_message):
    url, _, data = manual_message
    token = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    record = ManualDispatchPreview.objects.get()
    assert data["subject"] not in str(record)
    assert record.expires_at <= timezone.now() + timedelta(hours=1)
    ManualDispatchPreview.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    rejected = client.post(url, {**data, "action": "confirm", "preview_token": token})
    assert rejected.status_code == 200
    assert not rejected.context["preview_token"]
    assert rejected.context["form"].non_field_errors()
    _assert_no_dispatch()


@pytest.mark.django_db
def test_incomplete_confirmation_needs_another_preview(client, manual_message):
    url, field, data = manual_message
    token = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    confirmation = {**data, "action": "confirm", "preview_token": token}
    invalid = client.post(url, {**confirmation, field: []})
    assert invalid.context["form"].has_error(field, "required")
    assert not invalid.context["preview_token"]
    assert client.post(url, confirmation).status_code == 200
    _assert_no_dispatch()


@pytest.mark.django_db
def test_manual_message_return_to_edit_requires_fresh_preview(client, manual_message):
    url, field, data = manual_message
    preview = client.post(url, {**data, "action": "preview"})
    token = preview.context["preview_token"]
    assert token
    assert b'value="edit"' in preview.content
    assert b"<textarea" not in preview.content
    response = client.post(url, {**data, "action": "edit", "preview_token": token})
    form = response.context["form"]
    assert form[field].value() == data[field]
    assert form["body"].value() == data["body"]
    assert form["subject"].value() == data["subject"]
    assert b'value="confirm"' not in response.content
    assert not response.context["preview_token"]
    for action in ("confirm", ["preview", "confirm"]):
        rejected = client.post(url, {**data, "action": action, "preview_token": token})
        assert rejected.status_code == 200
        assert not rejected.context["preview_token"]
        _assert_no_dispatch()

    new_token = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    assert new_token and new_token != token
    confirmed = {**data, "action": "confirm", "preview_token": new_token}
    # A concurrent tab can finish writing an older session after this POST returns.
    stale = client.session
    stale["unrelated"] = True
    assert client.post(url, confirmed).status_code == 302
    assert client.post(url, confirmed).status_code == 200
    stale.save()
    assert client.post(url, confirmed).status_code == 200
    assert EmailBatch.objects.count() == EmailDelivery.objects.count() == 1
    assert not PushMessage.objects.exists()
    assert not CampAnnouncement.objects.exists()


@pytest.mark.django_db
def test_only_the_latest_preview_for_this_session_and_form_can_be_confirmed(client, logged_in_admin, manual_message):
    url, _, data = manual_message
    first = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    second = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    assert first and second and first != second
    confirmation = {**data, "action": "confirm", "preview_token": second}
    other_session = Client()
    other_session.force_login(logged_in_admin)
    assert other_session.post(url, confirmation).status_code == 200
    assert client.post(url, {**confirmation, "preview_token": first}).status_code == 200
    _assert_no_dispatch()
    assert client.post(url, confirmation).status_code == 302
    assert EmailBatch.objects.count() == EmailDelivery.objects.count() == 1


@pytest.mark.django_db
def test_admin_previews_and_confirms_exact_information_recipients(client):
    admin = SuperUserFactory()
    first = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="Family@example.test")
    second = ParticipantFactory(
        camp=first.camp,
        first_name="Grace",
        last_name="Hopper",
        email="family@example.test",
    )
    missing = ParticipantFactory(camp=first.camp, first_name="Ohne", last_name="Adresse", email="")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(admin)
    url = reverse("information-email-compose", args=[first.camp_id])

    response = client.get(url)

    assert response.status_code == 200
    assert first.full_name.encode() in response.content
    assert second.full_name.encode() in response.content
    assert missing.full_name.encode() in response.content
    assert b"Keine g\xc3\xbcltige E-Mail-Adresse" in response.content

    data = {
        "subject": "Treffpunkt",
        "body": "Wir treffen uns um 18 Uhr.",
        "channels": "email",
        "participants": [str(first.pk), str(second.pk)],
    }
    preview = client.post(url, {**data, "action": "preview"})

    assert preview.status_code == 200
    assert b"Versandvorschau" in preview.content
    assert b"family@example.test" in preview.content
    assert b"Ada Lovelace" in preview.content
    assert b"Grace Hopper" in preview.content
    assert EmailBatch.objects.count() == 0
    preview_token = preview.context["preview_token"]

    changed_confirmation = client.post(
        url,
        {
            **data,
            "participants": [str(first.pk)],
            "action": "confirm",
            "preview_token": preview_token,
        },
    )

    assert changed_confirmation.status_code == 200
    assert b"nach der Vorschau ge\xc3\xa4ndert" in changed_confirmation.content
    assert EmailBatch.objects.count() == 0
    assert not changed_confirmation.context["preview_token"]
    assert b'value="confirm"' not in changed_confirmation.content
    preview_token = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    assert preview_token

    confirmed = client.post(
        url,
        {
            **data,
            "action": "confirm",
            "preview_token": preview_token,
        },
    )

    batch = EmailBatch.objects.get()
    assert confirmed.status_code == 302
    assert confirmed["Location"] == reverse("email-batch-detail", args=[batch.pk])
    assert batch.deliveries.count() == 1


@pytest.mark.django_db
def test_huebers_information_confirmation_returns_to_meal_overview(client):
    huebers = UserFactory()
    huebers.groups.add(GroupFactory(name=HUEBERS_GROUP))
    participant = ParticipantFactory(email="participant@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(huebers)
    url = reverse("information-email-compose", args=[participant.camp_id])
    data = {
        "subject": "Treffpunkt",
        "body": "Wir treffen uns um 18 Uhr.",
        "channels": "email",
        "participants": [str(participant.pk)],
    }

    preview = client.post(url, {**data, "action": "preview"})
    response = client.post(url, {**data, "action": "confirm", "preview_token": preview.context["preview_token"]})

    assert response.status_code == 302
    assert response["Location"] == reverse("camp-meal-overview", args=[participant.camp_id])
    assert EmailBatch.objects.count() == 1


@pytest.mark.django_db
def test_information_email_form_omits_email_addresses_by_default():
    camp = CampFactory()
    with_email = ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace", email="ada@example.test")
    without_email = ParticipantFactory(camp=camp, first_name="Ohne", last_name="Adresse", email="")

    redacted_form = InformationEmailForm(camp=camp)
    admin_form = InformationEmailForm(camp=camp, include_email_addresses=True)

    assert dict(redacted_form.fields["participants"].choices) == {
        str(without_email.pk): "Ohne Adresse (Keine E-Mail)",
        str(with_email.pk): "Ada Lovelace (E-Mail hinterlegt)",
    }
    assert dict(admin_form.fields["participants"].choices) == {
        str(without_email.pk): "Ohne Adresse (Keine E-Mail)",
        str(with_email.pk): "Ada Lovelace · ada@example.test",
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("group_name", "expected_redirect_name"),
    [
        (EDITOR_GROUP, "camp-detail"),
        (HUEBERS_GROUP, "camp-meal-overview"),
    ],
)
def test_editor_and_huebers_compose_and_deliver_information_emails_without_leaking_addresses(
    client,
    group_name,
    expected_redirect_name,
):
    mail.outbox.clear()
    user = UserFactory(username=f"user-{group_name.lower()}")
    user.groups.add(GroupFactory(name=group_name))
    first = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="Ada.Private@example.test")
    second = ParticipantFactory(
        camp=first.camp,
        first_name="Grace",
        last_name="Hopper",
        email="grace.private@example.test",
    )
    ParticipantFactory(camp=first.camp, first_name="Ohne", last_name="Adresse", email="")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(user)
    url = reverse("information-email-compose", args=[first.camp_id])

    entry = client.get(reverse(expected_redirect_name, args=[first.camp_id]))
    assert url.encode() in entry.content
    get_response = client.get(url)

    assert get_response.status_code == 200
    assert reverse(expected_redirect_name, args=[first.camp_id]).encode() in get_response.content
    get_html = get_response.content.decode()
    assert "Ada Lovelace (E-Mail hinterlegt)" in get_html
    assert "Grace Hopper (E-Mail hinterlegt)" in get_html
    assert "Ohne Adresse (Keine E-Mail)" in get_html
    for raw_email in ("Ada.Private@example.test", "ada.private@example.test", "grace.private@example.test"):
        assert raw_email not in get_html

    data = {
        "subject": "Treffpunkt",
        "body": "Wir treffen uns um 18 Uhr.",
        "channels": "email",
        "participants": [str(first.pk), str(second.pk)],
    }
    preview = client.post(url, {**data, "action": "preview"})

    assert preview.status_code == 200
    preview_html = preview.content.decode()
    assert "Versandvorschau" in preview_html
    assert "<th>Adresse</th>" not in preview_html
    assert "<th>Empfängerstatus</th>" in preview_html
    assert "E-Mail-Adresse geschützt" in preview_html
    assert "Ada Lovelace" in preview_html
    assert "Grace Hopper" in preview_html
    for raw_email in ("Ada.Private@example.test", "ada.private@example.test", "grace.private@example.test"):
        assert raw_email not in preview_html
    assert EmailBatch.objects.count() == 0

    confirmed = client.post(
        url,
        {
            **data,
            "action": "confirm",
            "preview_token": preview.context["preview_token"],
        },
    )

    batch = EmailBatch.objects.get()
    expected_location = reverse(expected_redirect_name, args=[first.camp_id])
    assert confirmed.status_code == 302
    assert confirmed["Location"] == expected_location
    destination = client.get(confirmed["Location"])
    assert destination.status_code == 200
    assert "Versand vorgemerkt" in destination.content.decode()
    for address in (first.email, second.email):
        assert address.casefold() not in destination.content.decode().casefold()
    assert sorted(batch.deliveries.values_list("recipient_email", flat=True)) == [
        "ada.private@example.test",
        "grace.private@example.test",
    ]
    batch_detail_response = client.get(reverse("email-batch-detail", args=[batch.pk]))
    assert batch_detail_response.status_code == 302
    assert reverse("login") in batch_detail_response["Location"]

    result = send_due_email_deliveries(
        connection=get_connection("django.core.mail.backends.locmem.EmailBackend"),
    )

    assert result.sent == 2
    assert result.failed == 0
    assert sorted(message.to for message in mail.outbox) == [
        ["ada.private@example.test"],
        ["grace.private@example.test"],
    ]


@pytest.mark.django_db
def test_admin_group_user_retains_email_visibility_in_information_compose(client):
    admin_group_user = UserFactory(username="admin-group-compose")
    admin_group_user.groups.add(GroupFactory(name=ADMIN_GROUP))
    participant = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="ada-admin@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(admin_group_user)
    url = reverse("information-email-compose", args=[participant.camp_id])

    get_response = client.get(url)
    preview_response = client.post(
        url,
        {
            "action": "preview",
            "subject": "Treffpunkt",
            "body": "Wir treffen uns um 18 Uhr.",
            "channels": "email",
            "participants": [str(participant.pk)],
        },
    )

    assert get_response.status_code == 200
    assert "Ada Lovelace · ada-admin@example.test" in get_response.content.decode()
    assert preview_response.status_code == 200
    preview_html = preview_response.content.decode()
    assert "<th>Adresse</th>" in preview_html
    assert "ada-admin@example.test" in preview_html


@pytest.mark.django_db
def test_admin_previews_and_confirms_selected_snapshot_recipient_mapping(client):
    admin = SuperUserFactory()
    recipient = ParticipantFactory(first_name="Ada", last_name="Lovelace", email="ada@example.test")
    other_recipient = ParticipantFactory(
        camp=recipient.camp,
        first_name="Grace",
        last_name="Hopper",
        email="grace@example.test",
    )
    missing = ParticipantFactory(camp=recipient.camp, first_name="Ohne", last_name="Adresse", email="")
    ChargeFactory(participant=recipient)
    ChargeFactory(participant=other_recipient)
    ChargeFactory(participant=missing)
    run = create_settlement_run(recipient.camp, admin)
    snapshot = run.settlements.get(participant=recipient)
    other_snapshot = run.settlements.get(participant=other_recipient)
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(admin)
    url = reverse("settlement-email-compose", args=[run.pk])

    response = client.get(url)

    assert response.status_code == 200
    assert b"Ada Lovelace" in response.content
    assert b"ada@example.test" in response.content
    assert b"Ohne Adresse" in response.content
    assert b"Keine g\xc3\xbcltige E-Mail-Adresse" in response.content

    data = {
        "subject": "Abrechnung",
        "body": "Im Anhang findest du deine Abrechnung.",
        "settlements": [str(snapshot.pk)],
    }
    preview = client.post(url, {**data, "action": "preview"})

    assert preview.status_code == 200
    assert b"Versandvorschau" in preview.content
    assert b"ada@example.test" in preview.content
    assert f"abrechnung-{snapshot.pk}-v{run.version}.pdf".encode() in preview.content
    assert EmailBatch.objects.count() == 0
    preview_token = preview.context["preview_token"]

    changed_confirmation = client.post(
        url,
        {
            **data,
            "settlements": [str(other_snapshot.pk)],
            "action": "confirm",
            "preview_token": preview_token,
        },
    )

    assert changed_confirmation.status_code == 200
    assert b"nach der Vorschau ge\xc3\xa4ndert" in changed_confirmation.content
    assert EmailBatch.objects.count() == 0
    assert not changed_confirmation.context["preview_token"]
    assert b'value="confirm"' not in changed_confirmation.content
    preview_token = client.post(url, {**data, "action": "preview"}).context["preview_token"]
    assert preview_token

    confirmed = client.post(
        url,
        {
            **data,
            "action": "confirm",
            "preview_token": preview_token,
        },
    )

    batch = EmailBatch.objects.get()
    assert confirmed.status_code == 302
    assert confirmed["Location"] == reverse("email-batch-detail", args=[batch.pk])
    assert batch.settlement_run == run
    assert batch.deliveries.get().settlement == snapshot


@pytest.mark.django_db
def test_compose_confirmation_rejects_recipient_address_changed_after_preview(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="previewed@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(admin)
    information_url = reverse("information-email-compose", args=[participant.camp_id])
    information_data = {
        "subject": "Information",
        "body": "Nachricht",
        "channels": "email",
        "participants": [str(participant.pk)],
    }
    information_preview = client.post(information_url, {**information_data, "action": "preview"})
    settlement_url = reverse("settlement-email-compose", args=[run.pk])
    settlement_data = {
        "subject": "Abrechnung",
        "body": "Deine Abrechnung.",
        "settlements": [str(snapshot.pk)],
    }
    settlement_preview = client.post(settlement_url, {**settlement_data, "action": "preview"})

    assert information_preview.context["preview_token"]
    assert settlement_preview.context["preview_token"]
    participant.email = "changed@example.test"
    participant.save(update_fields=["email", "updated_at"])

    information_confirmation = client.post(
        information_url,
        {
            **information_data,
            "action": "confirm",
            "preview_token": information_preview.context["preview_token"],
        },
    )
    settlement_confirmation = client.post(
        settlement_url,
        {
            **settlement_data,
            "action": "confirm",
            "preview_token": settlement_preview.context["preview_token"],
        },
    )

    assert information_confirmation.status_code == 200
    assert settlement_confirmation.status_code == 200
    assert b"nach der Vorschau ge\xc3\xa4ndert" in information_confirmation.content
    assert b"nach der Vorschau ge\xc3\xa4ndert" in settlement_confirmation.content
    assert EmailBatch.objects.count() == 0


@pytest.mark.django_db
def test_queue_revalidates_previewed_recipient_mapping_inside_transaction():
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="previewed@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    information_mapping = information_recipient_mapping(
        resolve_information_recipients(
            camp=participant.camp,
            participant_ids=[participant.pk],
        )
    )
    settlement_mapping = settlement_recipient_mapping(
        resolve_settlement_recipients(
            run=run,
            settlement_ids=[snapshot.pk],
        )
    )

    participant.email = "changed@example.test"
    participant.save(update_fields=["email", "updated_at"])

    with pytest.raises(ValueError, match="Empfängerzuordnung"):
        queue_information_email_batch(
            camp=participant.camp,
            participant_ids=[participant.pk],
            subject="Information",
            body="Nachricht",
            created_by=admin,
            expected_recipient_mapping=information_mapping,
        )
    with pytest.raises(ValueError, match="Empfängerzuordnung"):
        queue_settlement_email_batch(
            run=run,
            settlement_ids=[snapshot.pk],
            subject="Abrechnung",
            body="Deine Abrechnung.",
            created_by=admin,
            expected_recipient_mapping=settlement_mapping,
        )

    assert EmailBatch.objects.count() == 0


@pytest.mark.django_db
def test_compose_views_exclude_invalid_imported_email_addresses(client):
    admin = SuperUserFactory()
    valid = ParticipantFactory(email="valid@example.test")
    invalid = ParticipantFactory(camp=valid.camp, email="not-an-email")
    ChargeFactory(participant=valid)
    ChargeFactory(participant=invalid)
    run = create_settlement_run(valid.camp, admin)
    invalid_snapshot = run.settlements.get(participant=invalid)
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(admin)

    information_url = reverse("information-email-compose", args=[valid.camp_id])
    information_response = client.get(information_url)

    assert information_response.status_code == 200
    assert invalid.full_name.encode() in information_response.content
    assert f'value="{invalid.pk}"'.encode() in information_response.content
    invalid_information_post = client.post(
        information_url,
        {
            "action": "preview",
            "subject": "Information",
            "body": "Nachricht",
            "channels": "email",
            "participants": [str(invalid.pk)],
        },
    )
    assert invalid_information_post.status_code == 200
    assert (
        b"keine g\xc3\xbcltige E-Mail-Adresse" in invalid_information_post.content
        or b"keine G\xc3\xbcltige E-Mail-Adresse" in invalid_information_post.content
        or b"keine g\xc3\xbcltige E-Mail" in invalid_information_post.content
        or b"wurde keine" in invalid_information_post.content
    )

    settlement_url = reverse("settlement-email-compose", args=[run.pk])
    settlement_response = client.get(settlement_url)

    assert settlement_response.status_code == 200
    assert invalid.full_name.encode() in settlement_response.content
    assert b"Keine g\xc3\xbcltige E-Mail-Adresse" in settlement_response.content
    assert f'value="{invalid_snapshot.pk}"'.encode() not in settlement_response.content
    invalid_settlement_post = client.post(
        settlement_url,
        {
            "action": "preview",
            "subject": "Abrechnung",
            "body": "Nachricht",
            "settlements": [str(invalid_snapshot.pk)],
        },
    )
    assert invalid_settlement_post.status_code == 200
    assert b"g\xc3\xbcltige Auswahl" in invalid_settlement_post.content
    assert EmailBatch.objects.count() == 0


@pytest.mark.django_db
def test_admin_manually_requeues_only_failed_delivery(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Treffpunkt",
        body="Wir treffen uns um 18 Uhr.",
        created_by=admin,
    )
    delivery = batch.deliveries.get()
    delivery.status = EmailDelivery.Status.FAILED
    delivery.attempts = 5
    delivery.last_error_code = "550"
    delivery.save()
    client.force_login(admin)

    response = client.post(reverse("email-delivery-retry", args=[delivery.pk]))

    assert response.status_code == 302
    assert response["Location"] == reverse("email-batch-detail", args=[batch.pk])
    delivery.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.PENDING
    assert delivery.attempts == 0
    assert delivery.last_error_code == ""
    assert delivery.next_attempt_at is not None


@pytest.mark.django_db
def test_admin_cannot_requeue_superseded_failed_invoice_delivery(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    failed_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    failed_delivery = failed_batch.deliveries.get()
    failed_delivery.status = EmailDelivery.Status.FAILED
    failed_delivery.save(update_fields=["status", "updated_at"])
    active_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Korrigierte Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    client.force_login(admin)

    response = client.post(
        reverse("email-delivery-retry", args=[failed_delivery.pk]),
        follow=True,
    )

    assert response.status_code == 200
    response_messages = [str(message) for message in get_messages(response.wsgi_request)]
    assert response_messages == ["Für diese Rechnung ist bereits ein Versand vorgemerkt."]
    failed_delivery.refresh_from_db()
    assert failed_delivery.status == EmailDelivery.Status.FAILED
    assert active_batch.deliveries.get().status == EmailDelivery.Status.PENDING


@pytest.mark.django_db
def test_admin_cannot_requeue_failed_invoice_after_newer_delivery_was_sent(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    failed_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    failed_delivery = failed_batch.deliveries.get()
    failed_delivery.status = EmailDelivery.Status.FAILED
    failed_delivery.save(update_fields=["status", "updated_at"])
    newer_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Korrigierte Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    newer_delivery = newer_batch.deliveries.get()
    newer_delivery.status = EmailDelivery.Status.SENT
    newer_delivery.save(update_fields=["status", "updated_at"])
    client.force_login(admin)

    response = client.post(
        reverse("email-delivery-retry", args=[failed_delivery.pk]),
        follow=True,
    )

    assert response.status_code == 200
    response_messages = [str(message) for message in get_messages(response.wsgi_request)]
    assert response_messages == ["Für diese Rechnung wurde bereits ein neuerer Versand abgeschlossen."]
    failed_delivery.refresh_from_db()
    assert failed_delivery.status == EmailDelivery.Status.FAILED
    assert newer_delivery.status == EmailDelivery.Status.SENT


@pytest.mark.django_db
def test_admin_can_requeue_confirmed_resend_after_older_delivery_was_sent(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    older_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    older_delivery = older_batch.deliveries.get()
    older_delivery.status = EmailDelivery.Status.SENT
    older_delivery.save(update_fields=["status", "updated_at"])
    resend_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Erneute Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
        confirm_resend=True,
    )
    resend_delivery = resend_batch.deliveries.get()
    resend_delivery.status = EmailDelivery.Status.FAILED
    resend_delivery.save(update_fields=["status", "updated_at"])
    client.force_login(admin)

    response = client.post(reverse("email-delivery-retry", args=[resend_delivery.pk]))

    assert response.status_code == 302
    resend_delivery.refresh_from_db()
    assert resend_delivery.status == EmailDelivery.Status.PENDING
    older_delivery.refresh_from_db()
    assert older_delivery.status == EmailDelivery.Status.SENT


@pytest.mark.django_db
@patch(
    "billing.management.commands.run_email_worker.send_due_email_deliveries",
    return_value=EmailDeliveryResult(sent=2, retried=1, failed=0),
)
def test_run_email_worker_processes_only_confirmed_outbox_once(send_due):
    output = StringIO()

    call_command("run_email_worker", stdout=output)

    send_due.assert_called_once_with()
    assert "2 gesendet, 1 erneut eingeplant, 0 fehlgeschlagen" in output.getvalue()


@pytest.mark.django_db
@patch("billing.email_delivery._smtp_connection")
def test_worker_does_not_open_smtp_connection_without_due_deliveries(smtp_connection):
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()

    result = send_due_email_deliveries()

    assert result == EmailDeliveryResult()
    smtp_connection.assert_not_called()


@pytest.mark.django_db
@patch("billing.email_delivery._send_delivery", return_value="")
@patch("billing.email_delivery._smtp_connection")
def test_worker_reuses_one_owned_smtp_connection_for_bounded_batch(smtp_connection, send_delivery):
    admin = SuperUserFactory()
    first = ParticipantFactory(email="ada@example.test")
    second = ParticipantFactory(camp=first.camp, email="grace@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=first.camp,
        participant_ids=[first.pk, second.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )
    connection = smtp_connection.return_value

    result = send_due_email_deliveries()

    assert result.sent == 2
    assert batch.deliveries.filter(status=EmailDelivery.Status.SENT).count() == 2
    connection.open.assert_called_once_with()
    connection.close.assert_called_once_with()
    assert send_delivery.call_count == 2
    assert all(call.kwargs["connection"] is connection for call in send_delivery.call_args_list)


@pytest.mark.django_db
@patch("billing.email_delivery._send_delivery")
def test_worker_records_actual_claim_time_for_each_delivery(send_delivery):
    admin = SuperUserFactory()
    first = ParticipantFactory(email="ada@example.test")
    second = ParticipantFactory(camp=first.camp, email="grace@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    queue_information_email_batch(
        camp=first.camp,
        participant_ids=[first.pk, second.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )
    batch_start = timezone.now()
    first_claim = batch_start + timedelta(minutes=16)
    second_claim = first_claim + timedelta(minutes=16)
    first_sent = first_claim + timedelta(seconds=1)
    second_sent = second_claim + timedelta(seconds=1)
    observed_claims = []

    def observe_claim(delivery, **_kwargs):
        observed_claims.append(delivery.processing_started_at)
        return ""

    send_delivery.side_effect = observe_claim
    with patch(
        "billing.email_delivery.timezone.now",
        side_effect=[batch_start, first_claim, first_sent, second_claim, second_sent],
    ):
        result = send_due_email_deliveries(connection=object())

    assert result.sent == 2
    assert observed_claims == [first_claim, second_claim]


@pytest.mark.django_db
@patch("billing.email_delivery._send_delivery")
@patch("billing.email_delivery._smtp_connection")
def test_worker_applies_one_owned_connection_failure_to_entire_bounded_batch(smtp_connection, send_delivery):
    admin = SuperUserFactory()
    first = ParticipantFactory(email="ada@example.test")
    second = ParticipantFactory(camp=first.camp, email="grace@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("outdated-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=first.camp,
        participant_ids=[first.pk, second.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )
    connection = Mock()
    connection.open.side_effect = smtplib.SMTPAuthenticationError(535, b"authentication failed")
    smtp_connection.return_value = connection

    result = send_due_email_deliveries()

    assert result.retried == 2
    assert result.failed == 0
    assert (
        batch.deliveries.filter(
            status=EmailDelivery.Status.PENDING,
            attempts=1,
            last_error_code="535",
        ).count()
        == 2
    )
    connection.open.assert_called_once_with()
    connection.close.assert_not_called()
    send_delivery.assert_not_called()


@pytest.mark.django_db
@patch(
    "billing.management.commands.run_email_worker.send_due_email_deliveries",
    side_effect=EmailCredentialError("smtp-secret-must-not-appear"),
)
def test_run_email_worker_reports_credential_error_without_exposing_details(send_due):
    error_output = StringIO()

    call_command("run_email_worker", stderr=error_output)

    send_due.assert_called_once_with()
    assert "SMTP-Zugangsdaten" in error_output.getvalue()
    assert "smtp-secret-must-not-appear" not in error_output.getvalue()


@pytest.mark.django_db
def test_admin_navigation_links_manual_email_workflows(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    client.force_login(admin)

    camp_response = client.get(reverse("camp-detail", args=[participant.camp_id]))
    run_response = client.get(reverse("settlement-run-detail", args=[run.pk]))

    assert reverse("email-settings").encode() in camp_response.content
    assert reverse("information-email-compose", args=[participant.camp_id]).encode() in camp_response.content
    assert reverse("settlement-email-compose", args=[run.pk]).encode() in run_response.content


@pytest.mark.django_db
def test_repeated_invoice_delivery_requires_additional_confirmation(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    previous_batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    previous_batch.deliveries.update(status=EmailDelivery.Status.SENT)
    client.force_login(admin)
    url = reverse("settlement-email-compose", args=[run.pk])
    data = {
        "subject": "Abrechnung",
        "body": "Deine Abrechnung.",
        "settlements": [str(snapshot.pk)],
    }

    preview = client.post(url, {**data, "action": "preview"})

    assert preview.status_code == 200
    assert b"Bereits versendete Rechnungen erneut senden" in preview.content
    refused = client.post(url, {**data, "action": "confirm", "preview_token": preview.context["preview_token"]})
    assert refused.status_code == 200
    assert refused.context["form"].non_field_errors()
    assert EmailBatch.objects.count() == 1

    confirmed = client.post(
        url,
        {
            **data,
            "action": "confirm",
            "preview_token": preview.context["preview_token"],
            "confirm_resend": "yes",
        },
    )

    assert confirmed.status_code == 302
    assert EmailBatch.objects.count() == 2


@pytest.mark.django_db
def test_invoice_confirmation_refuses_changed_resend_status_even_with_extra_checkbox(client, logged_in_admin):
    person = ParticipantFactory(email="person@example.test")
    ChargeFactory(participant=person)
    run = create_settlement_run(person.camp, logged_in_admin)
    snapshot = run.settlements.get()
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.save()
    url = reverse("settlement-email-compose", args=[run.pk])
    draft = {"subject": "Abrechnung", "body": "Im Anhang.", "settlements": [snapshot.pk]}
    preview = client.post(url, {**draft, "action": "preview"})
    assert b"confirm_resend" not in preview.content
    other = queue_settlement_email_batch(
        run=run, settlement_ids=[snapshot.pk], created_by=logged_in_admin, subject="Rechnung", body="Im Anhang."
    )
    other.deliveries.update(status=EmailDelivery.Status.SENT, sent_at=timezone.now())
    response = client.post(
        url, {**draft, "action": "confirm", "confirm_resend": "yes", "preview_token": preview.context["preview_token"]}
    )
    assert response.status_code == 200
    assert not response.context["preview_token"]
    assert response.context["form"].non_field_errors()
    assert EmailBatch.objects.count() == EmailDelivery.objects.count() == 1


@pytest.mark.django_db
def test_pending_invoice_delivery_blocks_duplicate_batch_and_web_confirmation(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    snapshot = run.settlements.get()
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    queue_settlement_email_batch(
        run=run,
        settlement_ids=[snapshot.pk],
        subject="Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )

    with pytest.raises(ValueError, match="bereits zum Versand vorgemerkt"):
        queue_settlement_email_batch(
            run=run,
            settlement_ids=[snapshot.pk],
            subject="Abrechnung",
            body="Deine Abrechnung.",
            created_by=admin,
        )

    client.force_login(admin)
    url = reverse("settlement-email-compose", args=[run.pk])
    data = {
        "subject": "Abrechnung",
        "body": "Deine Abrechnung.",
        "settlements": [str(snapshot.pk)],
    }
    preview = client.post(url, {**data, "action": "preview"})
    response = client.post(
        url,
        {
            **data,
            "action": "confirm",
            "preview_token": preview.context["preview_token"],
        },
    )

    assert response.status_code == 200
    assert b"bereits zum Versand vorgemerkt" in response.content
    assert EmailBatch.objects.count() == 1


@pytest.mark.django_db
def test_email_batch_requires_run_exactly_for_settlement_kind():
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    run = create_settlement_run(participant.camp, admin)

    with pytest.raises(IntegrityError), transaction.atomic():
        EmailBatch.objects.create(
            camp=participant.camp,
            kind=EmailBatch.Kind.SETTLEMENT,
            subject="Abrechnung",
            body="Nachricht",
            created_by=admin,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        EmailBatch.objects.create(
            camp=participant.camp,
            settlement_run=run,
            kind=EmailBatch.Kind.INFORMATION,
            subject="Information",
            body="Nachricht",
            created_by=admin,
        )


@pytest.mark.django_db
def test_worker_retries_temporary_smtp_failure_without_logging_recipient(caplog):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="private-person@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )

    with (
        patch(
            "billing.email_delivery._send_delivery",
            side_effect=smtplib.SMTPResponseException(451, b"temporary failure"),
        ),
        caplog.at_level(logging.WARNING),
    ):
        result = send_due_email_deliveries(connection=object())

    assert result.retried == 1
    delivery = batch.deliveries.get()
    assert delivery.status == EmailDelivery.Status.PENDING
    assert delivery.attempts == 1
    assert delivery.last_error_code == "451"
    assert participant.email not in caplog.text


@pytest.mark.django_db
def test_worker_retries_smtp_authentication_failure_after_configuration_can_be_fixed():
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="private-person@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("outdated-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )

    with patch(
        "billing.email_delivery._send_delivery",
        side_effect=smtplib.SMTPAuthenticationError(535, b"authentication failed"),
    ):
        result = send_due_email_deliveries(connection=object())

    assert result.retried == 1
    assert result.failed == 0
    delivery = batch.deliveries.get()
    assert delivery.status == EmailDelivery.Status.PENDING
    assert delivery.attempts == 1
    assert delivery.last_error_code == "535"


@pytest.mark.django_db
def test_worker_marks_permanent_smtp_failure_without_retry():
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="private-person@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )

    with patch(
        "billing.email_delivery._send_delivery",
        side_effect=smtplib.SMTPResponseException(550, b"recipient rejected"),
    ):
        result = send_due_email_deliveries(connection=object())

    assert result.failed == 1
    delivery = batch.deliveries.get()
    assert delivery.status == EmailDelivery.Status.FAILED
    assert delivery.attempts == 1
    assert delivery.last_error_code == "550"


@pytest.mark.django_db
def test_worker_marks_recipient_refusal_permanent_without_logging_address(caplog):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="private-person@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )

    with (
        patch(
            "billing.email_delivery._send_delivery",
            side_effect=smtplib.SMTPRecipientsRefused(
                {participant.email: (550, b"mailbox unavailable")},
            ),
        ),
        caplog.at_level(logging.WARNING),
    ):
        result = send_due_email_deliveries(connection=object())

    assert result.failed == 1
    assert result.retried == 0
    delivery = batch.deliveries.get()
    assert delivery.status == EmailDelivery.Status.FAILED
    assert delivery.attempts == 1
    assert delivery.last_error_code == "550"
    assert participant.email not in caplog.text


@pytest.mark.django_db
def test_worker_schedules_final_configured_retry_delay():
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="private-person@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Information",
        body="Nachricht",
        created_by=admin,
    )
    delivery = batch.deliveries.get()
    delivery.attempts = len(EMAIL_RETRY_DELAYS) - 1
    delivery.save(update_fields=["attempts", "updated_at"])
    attempted_at = delivery.next_attempt_at + timedelta(minutes=1)

    with (
        patch("billing.email_delivery.timezone.now", return_value=attempted_at),
        patch(
            "billing.email_delivery._send_delivery",
            side_effect=smtplib.SMTPResponseException(451, b"temporary failure"),
        ),
    ):
        result = send_due_email_deliveries(connection=object())

    assert result.retried == 1
    assert result.failed == 0
    delivery.refresh_from_db()
    assert delivery.status == EmailDelivery.Status.PENDING
    assert delivery.attempts == len(EMAIL_RETRY_DELAYS)
    assert delivery.next_attempt_at == attempted_at + timedelta(seconds=EMAIL_RETRY_DELAYS[-1])


@pytest.mark.django_db
def test_email_settings_lists_recent_manual_batches(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    batch = queue_information_email_batch(
        camp=participant.camp,
        participant_ids=[participant.pk],
        subject="Aktuelle Lagerinformation",
        body="Nachricht",
        created_by=admin,
    )
    client.force_login(admin)

    response = client.get(reverse("email-settings"))

    assert response.status_code == 200
    assert b"Aktuelle Lagerinformation" in response.content
    assert reverse("email-batch-detail", args=[batch.pk]).encode() in response.content
    recent_batch = list(response.context["recent_batches"])[0]
    assert recent_batch.delivery_count == 1
    assert "deliveries" not in getattr(recent_batch, "_prefetched_objects_cache", {})


@pytest.mark.django_db
def test_email_batch_status_defers_frozen_invoice_attachment(client):
    admin = SuperUserFactory()
    participant = ParticipantFactory(email="ada@example.test")
    ChargeFactory(participant=participant)
    run = create_settlement_run(participant.camp, admin)
    batch = queue_settlement_email_batch(
        run=run,
        settlement_ids=[run.settlements.get().pk],
        subject="Abrechnung",
        body="Deine Abrechnung.",
        created_by=admin,
    )
    client.force_login(admin)

    response = client.get(reverse("email-batch-detail", args=[batch.pk]))

    assert response.status_code == 200
    delivery = list(response.context["deliveries"])[0]
    assert "attachment_content" in delivery.get_deferred_fields()


@pytest.mark.django_db
def test_information_compose_rejects_foreign_recipient_and_header_injection(client):
    admin = SuperUserFactory()
    local = ParticipantFactory(email="local@example.test")
    foreign = ParticipantFactory(camp=CampFactory(name="Anderes Lager", year=2026), email="foreign@example.test")
    configuration = EmailConfiguration.load()
    configuration.enabled = True
    configuration.host = "smtp.example.test"
    configuration.from_email = "lager@example.test"
    configuration.set_password("smtp-secret")
    configuration.save()
    client.force_login(admin)
    url = reverse("information-email-compose", args=[local.camp_id])

    response = client.post(
        url,
        {
            "action": "confirm",
            "subject": "Information\nBcc: attacker@example.test",
            "body": "Nachricht",
            "channels": "email",
            "participants": [str(foreign.pk)],
        },
    )

    assert response.status_code == 200
    assert b"keinen Zeilenumbruch" in response.content
    assert b"g\xc3\xbcltige Auswahl" in response.content
    assert EmailBatch.objects.count() == 0
