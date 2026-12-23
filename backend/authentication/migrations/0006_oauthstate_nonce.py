# ruff: noqa: RUF012
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        (
            "authentication",
            "0005_rename_authenticat_user_id_32f3b1_idx_authenticat_user_id_163694_idx_and_more",
        )
    ]

    operations = [
        migrations.AddField(
            model_name="oauthstate",
            name="nonce",
            field=models.CharField(blank=True, max_length=128),
        ),
    ]
