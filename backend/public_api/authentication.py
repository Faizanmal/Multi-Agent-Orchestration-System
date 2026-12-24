import hashlib
import hmac

from django.utils import timezone
from rest_framework import authentication, exceptions

from .models import WorkspaceAPIKey


class WorkspaceAPIKeyAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = (
            authentication.get_authorization_header(request)
            .decode("utf-8", "ignore")
            .split()
        )
        if not header or header[0].lower() != self.keyword.lower() or len(header) != 2:
            return None
        token = header[1]
        if not token.startswith("wsk_"):
            return None
        if "." not in token:
            raise exceptions.AuthenticationFailed("Invalid developer credential.")
        prefix, secret = token.split(".", 1)
        if len(secret) < 32 or len(secret) > 200:
            raise exceptions.AuthenticationFailed("Invalid developer credential.")
        row = (
            WorkspaceAPIKey.objects.select_related("workspace", "created_by")
            .filter(key_prefix=prefix)
            .first()
        )
        digest = hashlib.sha256(secret.encode("utf-8")).hexdigest()
        if (
            not row
            or not hmac.compare_digest(row.key_hash, digest)
            or not row.active()
            or not row.created_by.is_active
        ):
            raise exceptions.AuthenticationFailed(
                "Developer credential is invalid, expired, or revoked."
            )
        row.last_used_at = timezone.now()
        row.save(update_fields=["last_used_at"])
        return row.created_by, row

    def authenticate_header(self, request):
        return "Bearer"
