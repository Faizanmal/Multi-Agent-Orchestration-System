from django.core.management.base import BaseCommand

from workflow_builder.document_workflow import rotate_ciphertext
from workflow_builder.models import DocumentWorkflowCase


class Command(BaseCommand):
    help = "Re-encrypt document artifacts with the first key in DOCUMENT_WORKFLOW_FERNET_KEYS."

    def handle(self, *args, **options):
        count = 0
        for case in DocumentWorkflowCase.objects.only(
            "pk", "encrypted_payload"
        ).iterator(chunk_size=50):
            rotated = rotate_ciphertext(case.encrypted_payload)
            if rotated != bytes(case.encrypted_payload):
                DocumentWorkflowCase.objects.filter(pk=case.pk).update(
                    encrypted_payload=rotated
                )
                count += 1
        self.stdout.write(
            self.style.SUCCESS(f"Re-encrypted {count} document artifact(s).")
        )
