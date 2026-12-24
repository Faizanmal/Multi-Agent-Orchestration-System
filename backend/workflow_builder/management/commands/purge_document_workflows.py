from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from billing.usage import release_storage_bytes
from orchestration_contracts.models import Artifact
from workflow_builder.models import DocumentWorkflowCase


class Command(BaseCommand):
    help = "Purge encrypted document workflow payloads past their retention deadline."

    def handle(self, *args, **options):
        expired = DocumentWorkflowCase.objects.filter(
            retention_until__lte=timezone.now()
        ).select_related("workspace")
        count = 0
        for case in expired.iterator():
            with transaction.atomic():
                locked = (
                    DocumentWorkflowCase.objects.select_for_update()
                    .filter(pk=case.pk, retention_until__lte=timezone.now())
                    .first()
                )
                if not locked:
                    continue
                Artifact.objects.filter(
                    workspace_id=locked.workspace_id, metadata__case_id=str(locked.pk)
                ).delete()
                release_storage_bytes(
                    locked.workspace_id,
                    event_key=f"document-retention-release:{locked.pk}",
                    byte_count=len(locked.encrypted_payload),
                    source="document_retention_purge",
                )
                locked.delete()
                count += 1
        self.stdout.write(
            self.style.SUCCESS(f"Purged {count} expired document workflow case(s).")
        )
