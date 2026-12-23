import uuid

from django.db import migrations


def retire_raw_keys(apps, schema_editor):
    LegacyKey = apps.get_model("authentication", "APIKey")
    alias = schema_editor.connection.alias
    for row in LegacyKey.objects.using(alias).all().iterator():
        row.key = f"retired-{uuid.uuid4().hex}"
        row.is_active = False
        row.save(update_fields=["key", "is_active"], using=alias)


class Migration(migrations.Migration):
    dependencies = [("authentication", "0007_audit_integrity_stream")]
    operations = [migrations.RunPython(retire_raw_keys, migrations.RunPython.noop)]
