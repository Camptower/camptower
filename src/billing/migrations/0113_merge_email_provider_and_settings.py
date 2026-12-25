"""Join email-provider and operator/tariff migration histories without replaying either."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0109_email_provider_configuration"),
        ("billing", "0112_merge_tariffs_and_settings"),
    ]

    operations = []
