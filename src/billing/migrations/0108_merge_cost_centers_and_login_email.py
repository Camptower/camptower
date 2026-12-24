"""Join the independent 0107 histories without replaying either schema change."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0107_customcostcenter"),
        ("billing", "0107_login_email_change"),
    ]

    operations = []
