import uuid

import django.conf
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def backfill_case_workflow_and_creator(apps, schema_editor):
    Case = apps.get_model("orchestration_contracts", "RegressionCase")
    for case in Case.objects.select_related("workflow_version").iterator():
        case.workflow_id = case.workflow_version.workflow_id
        case.created_by_id = case.workflow_version.created_by_id
        case.save(update_fields=("workflow", "created_by"))


class Migration(migrations.Migration):
    dependencies = [
        ("orchestration_contracts", "0004_replayjob"),
        ("workflow_builder", "0008_document_workflow"),
        ("authentication", "0001_initial"),
        migrations.swappable_dependency(django.conf.settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            "regressioncase",
            "workflow",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="regression_cases",
                to="workflow_builder.visualworkflow",
            ),
        ),
        migrations.AddField(
            "regressioncase",
            "created_by",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="created_regression_cases",
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            "regressioncase", "case_version", models.PositiveIntegerField(default=1)
        ),
        migrations.AddField(
            "regressioncase",
            "input_payload",
            models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            "regressioncase", "fixtures", models.JSONField(blank=True, default=dict)
        ),
        migrations.AddField(
            "regressioncase", "assertions", models.JSONField(blank=True, default=dict)
        ),
        migrations.AddField(
            "regressioncase",
            "effect_allowlist",
            models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            "regressioncase",
            "output_schema",
            models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            "regressioncase",
            "max_cost",
            models.DecimalField(blank=True, decimal_places=4, max_digits=10, null=True),
        ),
        migrations.AddField(
            "regressioncase",
            "max_latency_ms",
            models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            "regressioncase",
            "state",
            models.CharField(
                choices=[
                    ("active", "Active"),
                    ("ignored", "Ignored"),
                    ("flaky", "Flaky"),
                ],
                default="active",
                max_length=16,
            ),
        ),
        migrations.AddField(
            "regressioncase", "review_reason", models.TextField(blank=True)
        ),
        migrations.AddField(
            "regressioncase",
            "reviewed_by",
            models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="reviewed_regression_cases",
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(
            backfill_case_workflow_and_creator, migrations.RunPython.noop
        ),
        migrations.AlterField(
            "regressioncase",
            "workflow",
            models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="regression_cases",
                to="workflow_builder.visualworkflow",
            ),
        ),
        migrations.AlterField(
            "regressioncase",
            "created_by",
            models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="created_regression_cases",
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterModelOptions(
            name="regressioncase", options={"ordering": ("name", "id")}
        ),
        migrations.CreateModel(
            name="RegressionCaseRevision",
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
                ("version", models.PositiveIntegerField()),
                ("snapshot", models.JSONField()),
                ("change_reason", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="regression_case_revisions",
                        to=django.conf.settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "case",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="revisions",
                        to="orchestration_contracts.regressioncase",
                    ),
                ),
            ],
            options={
                "ordering": ("case_id", "version"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("case", "version"), name="uniq_regression_case_revision"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ReleaseGate",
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
                (
                    "minimum_pass_ratio",
                    models.DecimalField(decimal_places=4, default=1, max_digits=5),
                ),
                ("block_unknown", models.BooleanField(default=True)),
                ("enabled", models.BooleanField(default=True)),
                ("revision", models.PositiveIntegerField(default=1)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=django.conf.settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "workflow",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="release_gates",
                        to="workflow_builder.visualworkflow",
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="release_gates",
                        to="authentication.workspace",
                    ),
                ),
                (
                    "required_cases",
                    models.ManyToManyField(
                        blank=True,
                        related_name="release_gates",
                        to="orchestration_contracts.regressioncase",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workspace", "workflow"),
                        name="uniq_release_gate_workspace_workflow",
                    )
                ]
            },
        ),
        migrations.CreateModel(
            name="RegressionEvaluation",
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
                ("case_version", models.PositiveIntegerField()),
                ("snapshot_hash", models.CharField(max_length=64)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pass", "Pass"),
                            ("fail", "Fail"),
                            ("unknown", "Unknown"),
                            ("ignored", "Ignored"),
                        ],
                        max_length=16,
                    ),
                ),
                ("failures", models.JSONField(blank=True, default=list)),
                ("evidence", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "candidate_version",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="regression_evaluations",
                        to="workflow_builder.workflowversion",
                    ),
                ),
                (
                    "case",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="evaluations",
                        to="orchestration_contracts.regressioncase",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="regression_evaluations",
                        to=django.conf.settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "workflow",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="regression_evaluations",
                        to="workflow_builder.visualworkflow",
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="regression_evaluations",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.CreateModel(
            name="ReleaseGateOverride",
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
                ("reason", models.TextField()),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="release_gate_overrides",
                        to=django.conf.settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "workflow",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="release_gate_overrides",
                        to="workflow_builder.visualworkflow",
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="release_gate_overrides",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={"ordering": ("-created_at",)},
        ),
    ]
