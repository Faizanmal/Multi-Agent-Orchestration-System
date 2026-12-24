# ruff: noqa: RUF012
import django.db.models.deletion
from django.db import migrations, models


def seed_chain_head(apps, schema_editor):
    apps.get_model("authentication", "AuditChainHead").objects.using(
        schema_editor.connection.alias
    ).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("authentication", "0006_oauthstate_nonce")]
    operations = [
        migrations.AddField(
            "auditlog",
            "workspace",
            models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="audit_events",
                to="authentication.workspace",
            ),
        ),
        migrations.AddField(
            "auditlog",
            "event_type",
            models.CharField(blank=True, db_index=True, max_length=100),
        ),
        migrations.AddField(
            "auditlog",
            "severity",
            models.CharField(db_index=True, default="info", max_length=12),
        ),
        migrations.AddField(
            "auditlog", "outcome", models.CharField(default="success", max_length=24)
        ),
        migrations.AddField(
            "auditlog", "target_type", models.CharField(blank=True, max_length=100)
        ),
        migrations.AddField(
            "auditlog", "target_id", models.CharField(blank=True, max_length=128)
        ),
        migrations.AddField(
            "auditlog",
            "correlation_id",
            models.CharField(blank=True, db_index=True, max_length=128),
        ),
        migrations.AddField(
            "auditlog", "actor_ref", models.CharField(blank=True, max_length=64)
        ),
        migrations.AddField(
            "auditlog",
            "workspace_ref",
            models.CharField(blank=True, db_index=True, max_length=64),
        ),
        migrations.AddField(
            "auditlog",
            "sequence",
            models.PositiveBigIntegerField(blank=True, null=True, unique=True),
        ),
        migrations.AddField(
            "auditlog", "previous_hash", models.CharField(blank=True, max_length=64)
        ),
        migrations.AddField(
            "auditlog",
            "integrity_hash",
            models.CharField(blank=True, db_index=True, max_length=64),
        ),
        migrations.CreateModel(
            name="AuditChainHead",
            fields=[
                (
                    "id",
                    models.PositiveSmallIntegerField(
                        default=1, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("sequence", models.PositiveBigIntegerField(default=0)),
                ("latest_hash", models.CharField(blank=True, max_length=64)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="AuditRetentionPolicy",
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
                ("retention_days", models.PositiveSmallIntegerField(default=365)),
                ("legal_hold", models.BooleanField(default=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "updated_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to="authentication.customuser",
                    ),
                ),
                (
                    "workspace",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="audit_retention_policy",
                        to="authentication.workspace",
                    ),
                ),
            ],
        ),
        migrations.RunPython(seed_chain_head, migrations.RunPython.noop),
    ]
