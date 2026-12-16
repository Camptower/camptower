from django.db import migrations, models
from django.db.models import OuterRef, Subquery


def remember_sent_settlement_emails(apps, schema_editor):
    settlement = apps.get_model("billing", "Settlement")
    delivery = apps.get_model("billing", "EmailDelivery")
    alias = schema_editor.connection.alias
    latest_send = Subquery(
        delivery.objects.using(alias)
        .filter(settlement_id=OuterRef("pk"), status="sent")
        .order_by("-pk")
        .values("pk")[:1]
    )
    settlement.objects.using(alias).filter(
        pk__in=delivery.objects.using(alias).filter(status="sent").values("settlement_id")
    ).update(last_sent_email_delivery_id=latest_send)


class Migration(migrations.Migration):
    dependencies = [("billing", "0086_encrypt_and_randomize_expense_receipts")]

    operations = [
        migrations.AddField(
            model_name="settlement",
            name="last_sent_email_delivery_id",
            field=models.PositiveBigIntegerField(editable=False, null=True),
        ),
        migrations.RunPython(remember_sent_settlement_emails, migrations.RunPython.noop),
    ]
