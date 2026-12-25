import pytest
from django.utils import timezone

from billing.email_credentials import EmailCredentialError
from billing.email_forms import EmailConfigurationForm
from billing.models import EmailConfiguration


@pytest.mark.django_db
def test_email_configuration_defaults_to_smtp_and_supports_encrypted_cloudflare_token(settings):
    settings.SECRET_KEY = "test-only-secret-key-with-more-than-fifty-characters-123456"
    config = EmailConfiguration.load()

    assert config.provider == EmailConfiguration.Provider.SMTP
    config.cloudflare_account_id = "a" * 32
    config.set_cloudflare_token("test-cloudflare-token")
    config.save()
    config.refresh_from_db()

    assert config.cloudflare_token_encrypted
    assert "test-cloudflare-token" not in config.cloudflare_token_encrypted
    assert config.get_cloudflare_token() == "test-cloudflare-token"


def cloudflare_form_data(**updates):
    data = {
        "provider": EmailConfiguration.Provider.CLOUDFLARE,
        "enabled": "",
        "host": "",
        "port": "587",
        "username": "",
        "password": "",
        "security": EmailConfiguration.Security.STARTTLS,
        "from_name": "CampTower",
        "from_email": "mailer@example.test",
        "reply_to": "",
        "timeout": "10",
        "cloudflare_account_id": "a" * 32,
        "cloudflare_token": "synthetic-token",
    }
    data.update(updates)
    return data


@pytest.mark.django_db
def test_cloudflare_form_requires_valid_account_and_token_even_when_disabled():
    config = EmailConfiguration.load()

    invalid = EmailConfigurationForm(cloudflare_form_data(cloudflare_account_id="not-an-account"), instance=config)
    assert not invalid.is_valid()
    assert "cloudflare_account_id" in invalid.errors

    missing_token = EmailConfigurationForm(cloudflare_form_data(cloudflare_token=""), instance=config)
    assert not missing_token.is_valid()
    assert "cloudflare_token" in missing_token.errors


@pytest.mark.django_db
def test_cloudflare_form_stores_write_only_token_and_keeps_inactive_smtp_values(settings):
    settings.SECRET_KEY = "test-only-secret-key-with-more-than-fifty-characters-123456"
    config = EmailConfiguration.load()
    config.host = "smtp.example.test"
    config.username = "smtp-user"
    config.set_password("smtp-secret")
    config.save()

    form = EmailConfigurationForm(cloudflare_form_data(), instance=config)
    assert "cloudflare_token" not in form.initial
    assert form.is_valid(), form.errors
    saved = form.save()
    saved.refresh_from_db()

    assert saved.provider == EmailConfiguration.Provider.CLOUDFLARE
    assert saved.get_cloudflare_token() == "synthetic-token"
    assert saved.host == "smtp.example.test"
    assert saved.username == "smtp-user"
    assert saved.get_password() == "smtp-secret"


@pytest.mark.django_db
def test_cloudflare_form_ignores_omitted_or_malicious_inactive_smtp_fields():
    config = EmailConfiguration.load()
    config.host = "smtp.example.test"
    config.port = 465
    config.username = "stored-smtp-user"
    config.security = EmailConfiguration.Security.SSL
    config.set_password("smtp-secret")
    config.save()
    data = cloudflare_form_data(host="attacker.invalid", username="attacker", port="1", security="starttls")
    data.pop("port")
    data.pop("security")
    data.pop("timeout")

    form = EmailConfigurationForm(data, instance=config)
    assert form.is_valid(), form.errors
    form.save()
    config.refresh_from_db()
    assert (config.host, config.port, config.username, config.security) == (
        "smtp.example.test",
        465,
        "stored-smtp-user",
        EmailConfiguration.Security.SSL,
    )
    assert config.get_password() == "smtp-secret"


@pytest.mark.django_db
def test_cloudflare_token_must_be_replaced_when_account_changes():
    config = EmailConfiguration.load()
    config.provider = EmailConfiguration.Provider.CLOUDFLARE
    config.cloudflare_account_id = "a" * 32
    config.set_cloudflare_token("old-token")
    config.set_password("smtp-secret")
    config.save()

    form = EmailConfigurationForm(
        cloudflare_form_data(cloudflare_account_id="b" * 32, cloudflare_token=""), instance=config
    )
    assert not form.is_valid()
    assert "cloudflare_token" in form.errors


@pytest.mark.django_db
def test_cloudflare_token_rejects_control_characters():
    form = EmailConfigurationForm(
        cloudflare_form_data(cloudflare_token="synthetic\ntoken"), instance=EmailConfiguration.load()
    )
    assert not form.is_valid()
    assert "cloudflare_token" in form.errors


@pytest.mark.django_db
def test_smtp_form_remains_backward_compatible_and_requires_password_on_endpoint_change():
    config = EmailConfiguration.load()
    config.host = "smtp.example.test"
    config.set_password("old-secret")
    config.save()
    data = cloudflare_form_data(
        provider=EmailConfiguration.Provider.SMTP,
        host="smtp.example.test",
        from_email="mailer@example.test",
        cloudflare_account_id="",
        cloudflare_token="",
    )
    form = EmailConfigurationForm(data, instance=config)
    assert form.is_valid(), form.errors

    data["host"] = "other.example.test"
    changed = EmailConfigurationForm(data, instance=config)
    assert not changed.is_valid()
    assert "password" in changed.errors


@pytest.mark.django_db
def test_switching_back_to_smtp_requires_complete_settings_and_clears_test_metadata():
    config = EmailConfiguration.load()
    config.provider = EmailConfiguration.Provider.CLOUDFLARE
    config.cloudflare_account_id = "a" * 32
    config.set_cloudflare_token("old-token")
    config.set_password("smtp-secret")
    config.from_email = "mailer@example.test"
    config.last_tested_at = timezone.now()
    config.save()

    incomplete = EmailConfigurationForm(
        cloudflare_form_data(
            provider=EmailConfiguration.Provider.SMTP, host="", cloudflare_account_id="", cloudflare_token=""
        ),
        instance=config,
    )
    assert not incomplete.is_valid()
    assert "host" in incomplete.errors
    config.refresh_from_db()

    complete = EmailConfigurationForm(
        cloudflare_form_data(
            provider=EmailConfiguration.Provider.SMTP,
            host="smtp.example.test",
            password="replacement-smtp-secret",
            cloudflare_account_id="",
            cloudflare_token="",
        ),
        instance=config,
    )
    assert complete.is_valid(), complete.errors
    complete.save()
    config.refresh_from_db()
    assert config.provider == EmailConfiguration.Provider.SMTP
    assert config.last_tested_at is None
    assert config.last_tested_by is None


@pytest.mark.django_db
def test_invalid_cloudflare_ciphertext_is_reported_as_credential_error():
    config = EmailConfiguration.load()
    config.cloudflare_token_encrypted = "corrupt"
    with pytest.raises(EmailCredentialError):
        config.get_cloudflare_token()
