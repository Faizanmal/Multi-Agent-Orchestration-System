import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("workflow_builder", "0003_alter_visualworkflow_options_and_more")]
    operations = [
        migrations.AddField(
            model_name="visualworkflow",
            name="draft_revision",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="visualworkflow",
            name="published_version",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="published_by_workflows",
                to="workflow_builder.workflowversion",
            ),
        ),
        migrations.AddField(
            model_name="workflowexecution",
            name="workflow_version",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="executions",
                to="workflow_builder.workflowversion",
            ),
        ),
        migrations.AddField(
            model_name="workflowversion",
            name="schema_version",
            field=models.PositiveSmallIntegerField(default=1),
        ),
    ]
