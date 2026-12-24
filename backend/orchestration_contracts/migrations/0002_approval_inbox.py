import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orchestration_contracts", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField(
            "effectintent",
            "requester",
            models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="requested_effect_intents",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            "effectintent",
            "risk_level",
            models.CharField(default="medium", max_length=16),
        ),
        migrations.AddField("effectintent", "reason", models.TextField(blank=True)),
        migrations.AddField(
            "effectintent",
            "source_artifact",
            models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="source_for_effects",
                to="orchestration_contracts.artifact",
            ),
        ),
        migrations.AddField(
            "effectintent",
            "pre_action_snapshot",
            models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            "effectintent",
            "approval_scope",
            models.CharField(default="single_intent", max_length=32),
        ),
        migrations.AddField(
            "effectintent",
            "connection_ref",
            models.CharField(blank=True, max_length=128),
        ),
        migrations.AddField(
            "effectintent",
            "policy_version",
            models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            "approval",
            "assigned_to",
            models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="assigned_approvals",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            "approval", "revision", models.PositiveIntegerField(default=1)
        ),
        migrations.AddField("approval", "comment", models.TextField(blank=True)),
        migrations.CreateModel(
            name="ApprovalAudit",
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
                ("action", models.CharField(max_length=32)),
                ("comment", models.TextField(blank=True)),
                ("intent_digest", models.CharField(max_length=64)),
                ("policy_version", models.CharField(blank=True, max_length=64)),
                ("connection_ref", models.CharField(blank=True, max_length=128)),
                ("revision", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="approval_audit_entries",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "approval",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="audit_entries",
                        to="orchestration_contracts.approval",
                    ),
                ),
            ],
            options={"ordering": ("created_at", "id")},
        ),
        migrations.AlterField(
            "approval",
            "status",
            models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("granted", "Granted"),
                    ("denied", "Denied"),
                    ("expired", "Expired"),
                    ("revoked", "Revoked"),
                    ("consumed", "Consumed"),
                ],
                default="pending",
                max_length=32,
            ),
        ),
        migrations.AlterField(
            "approvalaudit",
            "actor",
            models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="approval_audit_entries",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
