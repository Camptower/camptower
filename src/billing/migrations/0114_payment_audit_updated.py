"""Permit immutable payment edit audits without rewriting existing records."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0113_merge_email_provider_and_settings"),
    ]

    operations = [
        migrations.AlterField(
            model_name="paymentauditlog",
            name="action",
            field=models.CharField(
                choices=[("deleted", "Gelöscht"), ("restored", "Wiederhergestellt"), ("updated", "Geändert")],
                default="deleted",
                max_length=20,
            ),
        ),
    ]
