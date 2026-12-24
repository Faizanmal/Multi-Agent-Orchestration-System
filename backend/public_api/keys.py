import hashlib
import secrets

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.models import WorkspaceMembership
from workflow_builder.models import VisualWorkflow

from .models import WorkspaceAPIKey
from .permissions import ALL_SCOPES


def _manage_workspace(request, workspace_id):
    membership = WorkspaceMembership.objects.filter(
        user=request.user, workspace_id=workspace_id, role="admin"
    ).first()
    if not membership:
        raise PermissionDenied(
            {
                "code": "workspace_admin_required",
                "message": "Workspace administrator access is required.",
            }
        )
    return membership.workspace


def _new_key(workspace, user, name, scopes, workflow_ids, expires_at):
    prefix = "wsk_" + secrets.token_hex(6)
    secret = secrets.token_urlsafe(32)
    row = WorkspaceAPIKey.objects.create(
        workspace=workspace,
        created_by=user,
        name=name[:120],
        key_prefix=prefix,
        key_hash=hashlib.sha256(secret.encode()).hexdigest(),
        scopes=scopes,
        workflow_ids=workflow_ids,
        expires_at=expires_at,
    )
    from authentication.audit_stream import append_event

    append_event(
        event_type="developer_key.created",
        action="developer_key_created",
        user=user,
        workspace_id=workspace.pk,
        target_type="workspace_api_key",
        target_id=row.pk,
        metadata={"key_prefix": prefix, "scopes": scopes, "workflow_ids": workflow_ids},
    )
    return row, f"{prefix}.{secret}"


class DeveloperKeyListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id):
        workspace = _manage_workspace(request, workspace_id)
        rows = WorkspaceAPIKey.objects.filter(workspace=workspace).order_by(
            "-created_at"
        )
        return Response(
            {
                "data": [
                    {
                        "id": str(row.pk),
                        "name": row.name,
                        "prefix": row.key_prefix,
                        "scopes": row.scopes,
                        "workflow_ids": row.workflow_ids,
                        "expires_at": row.expires_at,
                        "revoked_at": row.revoked_at,
                        "last_used_at": row.last_used_at,
                        "created_at": row.created_at,
                    }
                    for row in rows
                ]
            }
        )

    def post(self, request, workspace_id):
        workspace = _manage_workspace(request, workspace_id)
        name = str(request.data.get("name", "")).strip()
        scopes, workflow_ids = request.data.get("scopes"), request.data.get(
            "workflow_ids"
        )
        if not name or len(name) > 120:
            raise ValidationError(
                {
                    "code": "invalid_name",
                    "message": "name is required and must be at most 120 characters.",
                }
            )
        if (
            not isinstance(scopes, list)
            or not scopes
            or len(scopes) != len(set(scopes))
            or not set(scopes).issubset(ALL_SCOPES)
        ):
            raise ValidationError(
                {
                    "code": "invalid_scopes",
                    "message": "Choose one or more supported least-privilege scopes.",
                }
            )
        if (
            not isinstance(workflow_ids, list)
            or not workflow_ids
            or len(workflow_ids) > 100
        ):
            raise ValidationError(
                {
                    "code": "invalid_workflow_allowlist",
                    "message": "workflow_ids must contain 1..100 workflows you own.",
                }
            )
        owned = list(
            VisualWorkflow.objects.filter(
                user=request.user, pk__in=workflow_ids
            ).values_list("pk", flat=True)
        )
        normalized = sorted(map(str, owned))
        if len(normalized) != len(set(map(str, workflow_ids))):
            raise ValidationError(
                {
                    "code": "invalid_workflow_allowlist",
                    "message": "Every workflow must exist and be owned by the key creator.",
                }
            )
        expires_at = None
        if request.data.get("expires_at"):
            expires_at = parse_datetime(str(request.data["expires_at"]))
            if (
                not expires_at
                or timezone.is_naive(expires_at)
                or expires_at <= timezone.now()
            ):
                raise ValidationError(
                    {
                        "code": "invalid_expiry",
                        "message": "expires_at must be a future timezone-aware timestamp.",
                    }
                )
        row, raw = _new_key(
            workspace, request.user, name, scopes, normalized, expires_at
        )
        return Response(
            {
                "id": str(row.pk),
                "key": raw,
                "prefix": row.key_prefix,
                "scopes": row.scopes,
                "workflow_ids": row.workflow_ids,
                "expires_at": row.expires_at,
                "warning": "Store this key now. It is shown once and cannot be recovered.",
            },
            status=status.HTTP_201_CREATED,
        )


class DeveloperKeyRevokeRotateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, workspace_id, key_id):
        workspace = _manage_workspace(request, workspace_id)
        row = get_object_or_404(
            WorkspaceAPIKey.objects.filter(workspace=workspace), pk=key_id
        )
        if not row.active():
            raise ValidationError(
                {
                    "code": "credential_inactive",
                    "message": "This key is expired or already revoked.",
                }
            )
        action = request.data.get("action", "revoke")
        if action == "revoke":
            row.revoked_at = timezone.now()
            row.save(update_fields=["revoked_at"])
            from authentication.audit_stream import append_event

            append_event(
                event_type="developer_key.revoked",
                action="developer_key_revoked",
                user=request.user,
                workspace_id=workspace.pk,
                target_type="workspace_api_key",
                target_id=row.pk,
                metadata={"key_prefix": row.key_prefix},
            )
            return Response({"id": str(row.pk), "revoked_at": row.revoked_at})
        if action != "rotate":
            raise ValidationError(
                {
                    "code": "invalid_action",
                    "message": "action must be revoke or rotate.",
                }
            )
        row.revoked_at = timezone.now()
        row.save(update_fields=["revoked_at"])
        from authentication.audit_stream import append_event

        append_event(
            event_type="developer_key.rotated",
            action="developer_key_rotated",
            user=request.user,
            workspace_id=workspace.pk,
            target_type="workspace_api_key",
            target_id=row.pk,
            metadata={"old_key_prefix": row.key_prefix},
        )
        rotated, raw = _new_key(
            workspace,
            request.user,
            row.name,
            row.scopes,
            row.workflow_ids,
            row.expires_at,
        )
        return Response(
            {
                "id": str(rotated.pk),
                "key": raw,
                "prefix": rotated.key_prefix,
                "scopes": rotated.scopes,
                "workflow_ids": rotated.workflow_ids,
                "warning": "The old key is revoked. Store the replacement now; it is shown once.",
            }
        )
