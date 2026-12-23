import json

from django.core.management.base import BaseCommand, CommandError

from authentication.audit_stream import verify_chain


class Command(BaseCommand):
    help = "Verify the append-only audit stream sequence and SHA-256 hash chain."

    def handle(self, *args, **options):
        result = verify_chain()
        self.stdout.write(json.dumps(result, sort_keys=True))
        if not result["valid"]:
            raise CommandError("Audit chain integrity verification failed.")
