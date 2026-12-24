from rest_framework.exceptions import PermissionDenied

ALL_SCOPES = {
    "workflows:read",
    "runs:write",
    "runs:read",
    "approvals:read",
    "approvals:decide",
    "artifacts:read",
    "runs:compare",
}


def require_scope(request, scope):
    credential = getattr(request, "auth", None)
    if credential is None or scope not in credential.scopes:
        raise PermissionDenied(
            {"code": "scope_required", "message": f"Credential requires scope {scope}."}
        )


def has_workspace_role(user, workspace_id, allowed=("admin", "member")):
    return user.workspace_memberships.filter(
        workspace_id=workspace_id, role__in=allowed
    ).exists()
