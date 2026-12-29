from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0114_payment_audit_updated"),
    ]

    operations = [
        migrations.AddField(
            model_name="charge",
            name="entry_nonce",
            field=models.UUIDField(editable=False, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="payment",
            name="entry_nonce",
            field=models.UUIDField(editable=False, null=True, unique=True),
        ),
    ]
