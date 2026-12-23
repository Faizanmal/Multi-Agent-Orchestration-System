# ruff: noqa: RUF012
import django.db.models.deletion
from django.db import migrations, models


def backfill_unambiguous_workspace(apps, schema_editor):
    Execution = apps.get_model("workflow_builder", "WorkflowExecution")
    Membership = apps.get_model("authentication", "WorkspaceMembership")
    db = schema_editor.connection.alias
    for execution in Execution.objects.using(db).select_related("workflow").iterator():
        workspace_ids = list(
            Membership.objects.using(db)
            .filter(user_id=execution.workflow.user_id)
            .values_list("workspace_id", flat=True)[:2]
        )
        if len(workspace_ids) == 1:
            Execution.objects.using(db).filter(pk=execution.pk).update(
                workspace_id=workspace_ids[0]
            )


class Migration(migrations.Migration):
    dependencies = [
        (
            "authentication",
            "0005_rename_authenticat_user_id_32f3b1_idx_authenticat_user_id_163694_idx_and_more",
        ),
        ("workflow_builder", "0005_run_inspector_metadata"),
    ]

    operations = [
        migrations.AddField(
            model_name="workflowexecution",
            name="workspace",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="workflow_executions",
                to="authentication.workspace",
            ),
        ),
        migrations.RunPython(backfill_unambiguous_workspace, migrations.RunPython.noop),
    ]
