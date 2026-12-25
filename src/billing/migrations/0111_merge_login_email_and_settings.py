"""Join login-email and operator settings histories without changing existing data."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0108_merge_cost_centers_and_login_email"),
        ("billing", "0110_restrict_push_provider"),
    ]

    operations = []
