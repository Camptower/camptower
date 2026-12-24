"""Join tariff groups and operator settings without replaying either deployed history."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0110_camp_tariff_mode"),
        ("billing", "0111_merge_login_email_and_settings"),
    ]

    operations = []
