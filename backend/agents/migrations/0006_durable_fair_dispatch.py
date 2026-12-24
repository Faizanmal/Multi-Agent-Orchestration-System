# ruff: noqa: RUF012
import django.db.models.deletion
from django.db import migrations, models


def create_dispatch_cursor(apps, schema_editor):
    apps.get_model("agents", "AgentDispatchState").objects.using(
        schema_editor.connection.alias
    ).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0005_agent_workspace_session_workspace"),
        ("authentication", "0002_workspace_workspacemembership"),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentDispatchState",
            fields=[
                (
                    "id",
                    models.PositiveSmallIntegerField(
                        default=1, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("turn", models.PositiveBigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="WorkspaceDispatchState",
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
                ("last_turn", models.PositiveBigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "workspace",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="agent_dispatch_state",
                        to="authentication.workspace",
                    ),
                ),
            ],
        ),
        migrations.RunPython(create_dispatch_cursor, migrations.RunPython.noop),
    ]
