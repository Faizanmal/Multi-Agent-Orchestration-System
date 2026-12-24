from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orchestration_contracts", "0007_productevent_workspacefeatureflag"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacefeatureflag",
            name="rollout_stage",
            field=models.CharField(
                choices=[
                    ("internal", "Internal"),
                    ("invite_only", "Invite only"),
                    ("small_cohort", "Small cohort"),
                    ("public", "Public"),
                ],
                default="internal",
                max_length=20,
            ),
        ),
    ]
