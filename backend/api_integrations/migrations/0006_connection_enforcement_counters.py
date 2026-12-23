# ruff: noqa: RUF012
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api_integrations", "0005_integrationconnection")]

    operations = [
        migrations.AddField(
            model_name="integrationconnection",
            name="budget_used",
            field=models.DecimalField(decimal_places=4, default=0, max_digits=12),
        ),
        migrations.AddField(
            model_name="integrationconnection",
            name="calls_in_window",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="integrationconnection",
            name="rate_window_started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
