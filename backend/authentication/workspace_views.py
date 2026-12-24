"""Authorized workspace listing and selection (fail closed)."""

from __future__ import annotations

from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.models import Workspace, WorkspaceMembership

_ACTIVE_WS_CACHE_TTL = 60 * 60 * 24 * 30


def _cache_key(user_id) -> str:
    return f"active_workspace:{user_id}"


def _memberships_for(user):
    return (
        WorkspaceMembership.objects.filter(user=user)
        .select_related("workspace")
        .order_by("workspace__name")
    )


def _serialize_membership(m: WorkspaceMembership) -> dict:
    return {
        "id": str(m.workspace_id),
        "name": m.workspace.name,
        "slug": m.workspace.slug,
        "role": m.role,
        "subscription_tier": m.workspace.subscription_tier,
    }


def ensure_default_workspace(user) -> WorkspaceMembership:
    membership = _memberships_for(user).first()
    if membership:
        return membership
    workspace = Workspace.objects.create(name=f"{user.username}'s Workspace")
    return WorkspaceMembership.objects.create(
        workspace=workspace, user=user, role="admin"
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_workspaces_view(request):
    """GET /api/auth/workspaces/ — memberships only for the authenticated user."""
    ensure_default_workspace(request.user)
    items = [_serialize_membership(m) for m in _memberships_for(request.user)]
    active_id = cache.get(_cache_key(request.user.id))
    authorized_ids = {i["id"] for i in items}
    if active_id and str(active_id) not in authorized_ids:
        active_id = None
        cache.delete(_cache_key(request.user.id))
    if not active_id and items:
        active_id = items[0]["id"]
        cache.set(_cache_key(request.user.id), active_id, _ACTIVE_WS_CACHE_TTL)
    return Response(
        {
            "workspaces": items,
            "active_workspace_id": active_id,
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def select_workspace_view(request):
    """
    POST /api/auth/workspaces/select/
    Body: { "workspace_id": "<uuid>" }
    Only succeeds if the caller is a member (fail closed).
    """
    workspace_id = request.data.get("workspace_id")
    if not workspace_id:
        return Response(
            {"error": "workspace_id is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    membership = (
        WorkspaceMembership.objects.filter(user=request.user, workspace_id=workspace_id)
        .select_related("workspace")
        .first()
    )
    if not membership:
        from authentication.audit_stream import append_event

        source_workspace_id = (
            WorkspaceMembership.objects.filter(user=request.user)
            .values_list("workspace_id", flat=True)
            .first()
        )
        append_event(
            event_type="security.cross_tenant_idor",
            action="workspace_select_denied",
            user=request.user,
            workspace_id=source_workspace_id,
            outcome="denied",
            severity="high",
            target_type="workspace",
            target_id=workspace_id,
            metadata={
                "reason": "membership_required",
                "requested_workspace_id": workspace_id,
            },
        )
        return Response(
            {"error": "workspace_not_found"},
            status=status.HTTP_404_NOT_FOUND,
        )
    cache.set(
        _cache_key(request.user.id),
        str(membership.workspace_id),
        _ACTIVE_WS_CACHE_TTL,
    )
    from authentication.audit_stream import append_event

    append_event(
        event_type="workspace.access_selected",
        action="workspace_selected",
        user=request.user,
        workspace_id=membership.workspace_id,
        target_type="workspace",
        target_id=membership.workspace_id,
    )
    return Response(
        {
            "active_workspace_id": str(membership.workspace_id),
            "workspace": _serialize_membership(membership),
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def workspace_admin_gate_view(request):
    """
    GET /api/auth/workspaces/admin-gate/?workspace_id=
    Negative-test surface: requires workspace admin (or staff). Viewers get 403.
    """
    workspace_id = request.query_params.get("workspace_id") or request.headers.get(
        "X-Workspace-Id"
    )
    if not workspace_id:
        active = cache.get(_cache_key(request.user.id))
        workspace_id = active
    if not workspace_id:
        return Response(
            {"error": "workspace_id is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    membership = WorkspaceMembership.objects.filter(
        user=request.user, workspace_id=workspace_id
    ).first()
    if not membership:
        return Response(
            {"error": "workspace_not_found"},
            status=status.HTTP_404_NOT_FOUND,
        )
    if membership.role != "admin" and not request.user.is_staff:
        return Response(
            {"error": "admin_required"},
            status=status.HTTP_403_FORBIDDEN,
        )
    return Response(
        {
            "ok": True,
            "workspace_id": str(membership.workspace_id),
            "role": membership.role,
        }
    )
