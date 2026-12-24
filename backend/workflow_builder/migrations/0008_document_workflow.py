import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("authentication", "0001_initial"),
        ("workflow_builder", "0007_execution_mode"),
        ("orchestration_contracts", "0002_approval_inbox"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DocumentWorkflowCase",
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
                ("idempotency_key", models.CharField(max_length=255)),
                ("source_sha256", models.CharField(max_length=64)),
                ("source_filename", models.CharField(max_length=255)),
                ("source_content_type", models.CharField(blank=True, max_length=128)),
                ("source_bytes", models.PositiveIntegerField(default=0)),
                ("encrypted_payload", models.BinaryField()),
                ("encryption_version", models.PositiveSmallIntegerField(default=1)),
                ("schema_version", models.PositiveSmallIntegerField(default=1)),
                ("revision", models.PositiveIntegerField(default=1)),
                ("status", models.CharField(default="needs_review", max_length=24)),
                ("processing_ms", models.PositiveIntegerField(default=0)),
                ("retention_until", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="document_workflow_cases",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="document_workflow_cases",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={
                "ordering": ("-created_at",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workspace", "idempotency_key"),
                        name="uniq_document_idempotency",
                    ),
                    models.UniqueConstraint(
                        fields=("workspace", "source_sha256"),
                        name="uniq_document_source_hash",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DocumentWorkflowEvent",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("sequence", models.PositiveIntegerField()),
                ("event_type", models.CharField(max_length=40)),
                ("details", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "case",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="events",
                        to="workflow_builder.documentworkflowcase",
                    ),
                ),
            ],
            options={
                "ordering": ("sequence",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("case", "sequence"), name="uniq_document_event_sequence"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="DocumentExportReceipt",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("idempotency_key", models.CharField(max_length=255)),
                ("mode", models.CharField(default="mock_read_only", max_length=24)),
                (
                    "status",
                    models.CharField(default="mock_receipt_created", max_length=24),
                ),
                ("payload_sha256", models.CharField(max_length=64)),
                ("receipt", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "case",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="export_receipts",
                        to="workflow_builder.documentworkflowcase",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ("-created_at",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("case", "idempotency_key"),
                        name="uniq_document_export_idempotency",
                    )
                ],
            },
        ),
    ]
