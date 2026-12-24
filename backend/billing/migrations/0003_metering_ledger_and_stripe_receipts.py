import uuid

import django.db.models.deletion
from django.db import migrations, models


def install_usage_ledger_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name("billing_usageledger")
    schema_editor.execute("""
        CREATE FUNCTION billing_usageledger_reject_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'billing usage ledger rows are immutable';
        END;
        $$ LANGUAGE plpgsql;
    """)
    schema_editor.execute(
        f"CREATE TRIGGER billing_usageledger_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION billing_usageledger_reject_mutation()"
    )


def remove_usage_ledger_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        "DROP TRIGGER IF EXISTS billing_usageledger_immutable ON billing_usageledger"
    )
    schema_editor.execute(
        "DROP FUNCTION IF EXISTS billing_usageledger_reject_mutation()"
    )


class Migration(migrations.Migration):
    dependencies = [("billing", "0002_monthlyusage")]

    operations = [
        migrations.AddField(
            "subscription", "trial_end", models.DateTimeField(blank=True, null=True)
        ),
        migrations.AddField(
            "subscription", "grace_until", models.DateTimeField(blank=True, null=True)
        ),
        migrations.AddField(
            "subscription",
            "last_event_created",
            models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            "invoice", "currency", models.CharField(default="usd", max_length=3)
        ),
        migrations.AddField(
            "invoice", "last_event_created", models.PositiveBigIntegerField(default=0)
        ),
        migrations.CreateModel(
            name="UsageCounter",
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
                ("period", models.DateField()),
                ("run_count", models.PositiveBigIntegerField(default=0)),
                ("tool_invocations", models.PositiveBigIntegerField(default=0)),
                ("ai_tokens", models.PositiveBigIntegerField(default=0)),
                ("reserved_ai_tokens", models.PositiveBigIntegerField(default=0)),
                ("storage_bytes", models.PositiveBigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="usage_counters",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workspace", "period"),
                        name="unique_usage_counter_period",
                    )
                ]
            },
        ),
        migrations.CreateModel(
            name="WorkspaceQuota",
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
                ("active_runs", models.PositiveIntegerField(default=0)),
                ("storage_bytes", models.PositiveBigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "workspace",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="quota_state",
                        to="authentication.workspace",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="ActiveRunReservation",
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
                ("run_id", models.UUIDField()),
                ("status", models.CharField(default="active", max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="active_run_reservations",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workspace", "run_id"),
                        name="unique_workspace_run_reservation",
                    )
                ]
            },
        ),
        migrations.CreateModel(
            name="UsageLedger",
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
                ("event_key", models.CharField(max_length=255)),
                ("run_id", models.UUIDField(blank=True, db_index=True, null=True)),
                ("step_id", models.CharField(blank=True, max_length=255)),
                ("provider", models.CharField(blank=True, max_length=100)),
                ("tool", models.CharField(blank=True, max_length=160)),
                (
                    "unit",
                    models.CharField(
                        choices=[
                            ("run", "Run"),
                            ("tool_invocation", "Tool Invocation"),
                            ("ai_token", "Ai Token"),
                            ("storage_byte", "Storage Byte"),
                            ("seat", "Seat"),
                            ("message", "Message"),
                            ("replay", "Replay"),
                            ("comparison", "Comparison"),
                        ],
                        max_length=32,
                    ),
                ),
                ("quantity", models.PositiveBigIntegerField()),
                ("measured", models.BooleanField(default=True)),
                ("source", models.CharField(max_length=80)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="usage_ledger",
                        to="authentication.workspace",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("workspace", "event_key"), name="unique_usage_event_key"
                    )
                ],
            },
        ),
        migrations.RunPython(install_usage_ledger_trigger, remove_usage_ledger_trigger),
        migrations.CreateModel(
            name="UsageReservation",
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
                ("reservation_key", models.CharField(max_length=255, unique=True)),
                ("quantity", models.PositiveBigIntegerField()),
                ("period", models.DateField()),
                ("status", models.CharField(default="reserved", max_length=16)),
                (
                    "actual_quantity",
                    models.PositiveBigIntegerField(blank=True, null=True),
                ),
                ("run_id", models.UUIDField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("settled_at", models.DateTimeField(blank=True, null=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="usage_reservations",
                        to="authentication.workspace",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="StripeEventReceipt",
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
                ("event_id", models.CharField(max_length=255, unique=True)),
                ("event_type", models.CharField(max_length=160)),
                ("stripe_created", models.PositiveBigIntegerField(default=0)),
                ("payload_sha256", models.CharField(max_length=64)),
                ("status", models.CharField(default="received", max_length=20)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("error_code", models.CharField(blank=True, max_length=80)),
                ("received_at", models.DateTimeField(auto_now_add=True)),
                ("processed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-received_at"]},
        ),
    ]
