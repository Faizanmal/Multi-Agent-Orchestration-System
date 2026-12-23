# ruff: noqa: RUF012
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api_integrations", "0006_connection_enforcement_counters")]

    operations = [
        migrations.AddField(
            model_name="integrationconnection",
            name="integration",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="connection_records",
                to="api_integrations.apiintegration",
            ),
        ),
    ]
