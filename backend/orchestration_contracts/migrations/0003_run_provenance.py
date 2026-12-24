import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("authentication", "0001_initial"),
        ("orchestration_contracts", "0002_approval_inbox"),
        ("workflow_builder", "0008_document_workflow"),
    ]

    operations = [
        migrations.AddField(
            "runevent",
            "previous_hash",
            models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddField(
            "runevent",
            "integrity_hash",
            models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AlterField(
            "runevent",
            "created_at",
            models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.CreateModel(
            name="RunManifest",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("schema_version", models.PositiveSmallIntegerField(default=1)),
                ("manifest", models.JSONField(default=dict)),
                ("integrity_hash", models.CharField(max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "run",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="manifest",
                        to="workflow_builder.workflowexecution",
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="run_manifests",
                        to="authentication.workspace",
                    ),
                ),
            ],
        ),
    ]
