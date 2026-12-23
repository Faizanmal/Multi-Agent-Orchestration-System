from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("workflow_builder", "0006_execution_workspace")]

    operations = [
        migrations.AddField(
            model_name="workflowexecution",
            name="execution_mode",
            field=models.CharField(default="live", max_length=32),
        ),
    ]
