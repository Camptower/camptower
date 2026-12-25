from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("billing", "0108_merge_cost_centers_and_login_email")]

    operations = [
        migrations.AddField(
            model_name="emailconfiguration",
            name="provider",
            field=models.CharField(
                choices=[("smtp", "SMTP"), ("cloudflare", "Cloudflare Email Sending API")],
                default="smtp",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="emailconfiguration",
            name="cloudflare_account_id",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            model_name="emailconfiguration",
            name="cloudflare_token_encrypted",
            field=models.TextField(blank=True),
        ),
    ]
