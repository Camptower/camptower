"""Join independent append-only settings and camp cost centers without rewriting either history."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0107_customcostcenter"),
        ("billing", "0108_operator_policy"),
    ]

    operations = []
