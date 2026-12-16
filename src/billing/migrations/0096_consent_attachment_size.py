"""Store validated attachment byte lengths without reading BLOBs into Python."""

from django.db import migrations, models
from django.db.models.functions import Length


def backfill_attachment_sizes(apps, schema_editor):
    submission = apps.get_model("billing", "ConsentSubmission")
    alias = schema_editor.connection.alias
    submission.objects.using(alias).filter(attachment_data__isnull=False).update(
        attachment_size=Length("attachment_data")
    )


class Migration(migrations.Migration):
    dependencies = [("billing", "0095_guardian_grant_invalidation")]

    operations = [
        migrations.AddField(
            model_name="consentsubmission",
            name="attachment_size",
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.RunPython(backfill_attachment_sizes, migrations.RunPython.noop),
    ]
