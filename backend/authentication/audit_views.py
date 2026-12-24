"""Workspace-admin audit explorer and retention controls."""

import csv
import io
import uuid

from django.db import transaction
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.audit_stream import append_event, verify_chain
from authentication.models import AuditLog, AuditRetentionPolicy, WorkspaceMembership


def _scope(request):
    workspace_id = (
        request.query_params.get("workspace_id")
        or request.headers.get("X-Workspace-ID")
        or request.headers.get("X-Workspace-Id")
    )
    if not workspace_id:
        return None, Response({"error": "workspace_id_required"}, status=400)
    try:
        workspace_id = str(uuid.UUID(str(workspace_id)))
    except (TypeError, ValueError, AttributeError):
        return None, Response({"error": "workspace_not_found"}, status=404)
    membership = WorkspaceMembership.objects.filter(
        workspace_id=workspace_id, user=request.user
    ).first()
    if not request.user.is_staff and (not membership or membership.role != "admin"):
        # Same response for nonexistent and unauthorized workspaces prevents enumeration.
        source_workspace_id = (
            WorkspaceMembership.objects.filter(user=request.user)
            .values_list("workspace_id", flat=True)
            .first()
        )
        append_event(
            event_type="security.cross_tenant_idor",
            action="audit_workspace_read_denied",
            user=request.user,
            workspace_id=source_workspace_id,
            outcome="denied",
            severity="high",
            target_type="workspace",
            target_id=workspace_id,
            metadata={
                "reason": "workspace_admin_required",
                "requested_workspace_id": workspace_id,
            },
        )
        return None, Response({"error": "workspace_not_found"}, status=404)
    return str(workspace_id), None


def _serialize(row):
    return {
        "id": str(row.pk),
        "sequence": row.sequence,
        "event_type": row.event_type or row.action,
        "action": row.action,
        "severity": row.severity,
        "outcome": row.outcome,
        "actor_id": str(row.user_id) if row.user_id else None,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "correlation_id": row.correlation_id,
        "metadata": row.metadata,
        "timestamp": row.timestamp.isoformat(),
        "evidence": {"sequence": row.sequence, "hash": row.integrity_hash},
    }


@api_view(["GET", "PUT"])
@permission_classes([IsAuthenticated])
def audit_log_view(request):
    workspace_id, denied = _scope(request)
    if denied:
        return denied
    append_event(
        event_type=(
            "audit.export"
            if request.query_params.get("export") == "csv"
            else "audit.explorer_read"
        ),
        action=(
            "audit_exported"
            if request.query_params.get("export") == "csv"
            else "audit_explorer_read"
        ),
        user=request.user,
        workspace_id=workspace_id,
        severity="info",
        target_type="workspace",
        target_id=workspace_id,
        metadata={
            "filters": {
                key: request.query_params.get(key)
                for key in (
                    "event_type",
                    "provider",
                    "entity",
                    "severity",
                    "outcome",
                    "high_risk",
                )
                if request.query_params.get(key)
            }
        },
    )
    if request.method == "PUT":
        try:
            days = int(request.data.get("retention_days", 365))
        except (TypeError, ValueError):
            return Response({"error": "invalid_retention_days"}, status=400)
        if not 30 <= days <= 3650:
            return Response({"error": "retention_days_out_of_range"}, status=400)
        if "legal_hold" in request.data and not isinstance(
            request.data["legal_hold"], bool
        ):
            return Response({"error": "legal_hold_must_be_boolean"}, status=400)
        with transaction.atomic():
            policy, _ = AuditRetentionPolicy.objects.select_for_update().get_or_create(
                workspace_id=workspace_id
            )
            policy.retention_days = days
            policy.legal_hold = bool(request.data.get("legal_hold", policy.legal_hold))
            policy.updated_by = request.user
            policy.save()
            append_event(
                event_type="audit.retention_policy_changed",
                action="audit_retention_changed",
                workspace_id=workspace_id,
                user=request.user,
                target_type="workspace",
                target_id=workspace_id,
                metadata={"retention_days": days, "legal_hold": policy.legal_hold},
            )
        return Response(
            {"retention_days": policy.retention_days, "legal_hold": policy.legal_hold}
        )

    qs = AuditLog.objects.filter(workspace_id=workspace_id).order_by("-sequence")
    filters = {
        "event_type": "event_type",
        "provider": "provider",
        "entity": "target_type",
        "severity": "severity",
        "outcome": "outcome",
    }
    for param, field in filters.items():
        value = request.query_params.get(param)
        if value:
            qs = qs.filter(**{f"{field}__iexact": value})
    if request.query_params.get("target_id"):
        qs = qs.filter(target_id=request.query_params["target_id"])
    if request.query_params.get("high_risk") == "true":
        qs = qs.filter(severity__in=["high", "critical"])
    if request.query_params.get("export") == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "sequence",
                "timestamp",
                "event_type",
                "severity",
                "outcome",
                "actor_id",
                "target_type",
                "target_id",
                "correlation_id",
                "integrity_hash",
            ]
        )
        for row in qs[:5000]:
            writer.writerow(
                [
                    row.sequence,
                    row.timestamp.isoformat(),
                    row.event_type or row.action,
                    row.severity,
                    row.outcome,
                    row.user_id or "",
                    row.target_type,
                    row.target_id,
                    row.correlation_id,
                    row.integrity_hash,
                ]
            )
        response = HttpResponse(buffer.getvalue(), content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="audit-events.csv"'
        return response
    rows = [_serialize(row) for row in qs[:200]]
    policy = AuditRetentionPolicy.objects.filter(workspace_id=workspace_id).first()
    # Alert facts are scoped to the authorized workspace. Sensitive details stay redacted.
    alerts = [
        r
        for r in rows
        if r["severity"] in ("high", "critical")
        or r["event_type"]
        in (
            "security.approval_bypass_attempt",
            "security.repeated_tool_denials",
            "security.cross_tenant_idor",
        )
    ]
    return Response(
        {
            "events": rows,
            "alerts": alerts,
            "chain": verify_chain(),
            "retention": {
                "retention_days": policy.retention_days if policy else 365,
                "legal_hold": policy.legal_hold if policy else False,
            },
        }
    )
