import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("authentication", "0001_initial"),
        ("orchestration_contracts", "0003_run_provenance"),
        ("workflow_builder", "0008_document_workflow"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReplayJob",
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
                ("idempotency_key", models.CharField(max_length=200)),
                ("request_hash", models.CharField(max_length=64)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "Queued"),
                            ("running", "Running"),
                            ("completed", "Completed"),
                            ("blocked", "Blocked"),
                            ("failed", "Failed"),
                            ("cancelled", "Cancelled"),
                            ("timed_out", "Timed out"),
                        ],
                        default="queued",
                        max_length=16,
                    ),
                ),
                ("cancel_requested", models.BooleanField(default=False)),
                ("input_snapshot", models.JSONField(default=dict)),
                ("input_manifest_hash", models.CharField(max_length=64)),
                ("candidate_settings", models.JSONField(default=dict)),
                ("encrypted_fixtures", models.BinaryField(blank=True, default=bytes)),
                ("fixture_expires_at", models.DateTimeField(blank=True, null=True)),
                ("timeout_seconds", models.PositiveSmallIntegerField(default=30)),
                ("result_manifest", models.JSONField(blank=True, default=dict)),
                ("result_manifest_hash", models.CharField(blank=True, max_length=64)),
                ("error", models.TextField(blank=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="replay_jobs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "replay_run",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="replay_job",
                        to="workflow_builder.workflowexecution",
                    ),
                ),
                (
                    "source_run",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="replay_jobs",
                        to="workflow_builder.workflowexecution",
                    ),
                ),
                (
                    "workflow_version",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="replay_jobs",
                        to="workflow_builder.workflowversion",
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="replay_jobs",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.AddConstraint(
            model_name="replayjob",
            constraint=models.UniqueConstraint(
                fields=("workspace", "idempotency_key"),
                name="uniq_replay_idempotency_workspace",
            ),
        ),
    ]
