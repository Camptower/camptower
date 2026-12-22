"""Persist immutable plaintext receipt sizes for transactional quota accounting."""

from django.core.exceptions import SuspiciousOperation
from django.db import migrations, models


def backfill_receipt_sizes(apps, schema_editor):
    expense = apps.get_model("billing", "Expense")
    alias = schema_editor.connection.alias
    storage = expense._meta.get_field("receipt").storage
    receipts = (
        expense.objects.using(alias).exclude(receipt="").exclude(receipt__isnull=True).values_list("pk", "receipt")
    )
    for expense_id, receipt_name in receipts.iterator(chunk_size=500):
        try:
            receipt_size = storage.size(str(receipt_name))
        except (OSError, SuspiciousOperation):
            # Media may be offline during deployment. Reserve the original per-file limit.
            receipt_size = 5 * 1024 * 1024
        expense.objects.using(alias).filter(pk=expense_id).update(receipt_size=max(0, receipt_size))


class Migration(migrations.Migration):
    dependencies = [("billing", "0104_camp_kiosk_maintenance")]

    operations = [
        migrations.AddField(
            model_name="expense",
            name="receipt_size",
            field=models.PositiveBigIntegerField(default=0, editable=False),
        ),
        migrations.RunPython(backfill_receipt_sizes, migrations.RunPython.noop),
    ]
