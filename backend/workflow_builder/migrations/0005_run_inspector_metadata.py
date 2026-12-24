from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("workflow_builder", "0004_workflow_publication_revision")]
    operations = [
        migrations.AddField(
            "workflowexecution",
            "risk_level",
            models.CharField(default="low", max_length=16),
        ),
        migrations.AddField(
            "workflowexecution",
            "error_category",
            models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            "workflowexecution", "stop_reason", models.TextField(blank=True)
        ),
        migrations.AddField(
            "workflowexecution",
            "approved_actions",
            models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            "workflowexecution",
            "executed_actions",
            models.JSONField(blank=True, default=list),
        ),
        migrations.AlterField(
            "workflowexecution",
            "status",
            models.CharField(
                choices=[
                    ("queued", "Queued"),
                    ("running", "Running"),
                    ("awaiting_approval", "Waiting approval"),
                    ("stalled", "Stalled"),
                    ("completed", "Completed"),
                    ("failed", "Failed"),
                    ("cancelled", "Cancelled"),
                ],
                default="queued",
                max_length=20,
            ),
        ),
    ]
