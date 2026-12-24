"""Fail-closed authorization for workspace integration credentials."""

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from .models import IntegrationConnection


class ConnectionDenied(PermissionError):
    """Raised when a connection cannot be used for the requested action."""


def authorize_connection_tool(
    *,
    connection_id,
    run_workspace_id,
    tool_name,
    action,
    mode="live",
    estimated_cost=None,
    resource=None,
    fields=None,
    risk_level="low",
    run_id=None,
    actor=None,
):
    try:
        return _authorize_connection_tool(
            connection_id=connection_id,
            run_workspace_id=run_workspace_id,
            tool_name=tool_name,
            action=action,
            mode=mode,
            estimated_cost=estimated_cost,
            resource=resource,
            fields=fields,
            risk_level=risk_level,
            run_id=run_id,
            actor=actor,
        )
    except ConnectionDenied as exc:
        from datetime import timedelta

        from authentication.audit_stream import append_event
        from authentication.models import AuditLog

        append_event(
            event_type="security.tool_denied",
            action="tool_policy_denied",
            workspace_id=run_workspace_id,
            outcome="denied",
            severity="warning",
            target_type="integration_connection",
            target_id=connection_id,
            provider=tool_name.split(".", 1)[0],
            metadata={"tool": tool_name, "action": action, "reason": str(exc)},
        )
        recent = AuditLog.objects.filter(
            workspace_id=run_workspace_id,
            event_type="security.tool_denied",
            timestamp__gte=timezone.now() - timedelta(minutes=10),
        ).count()
        if recent >= 5:
            append_event(
                event_type="security.repeated_tool_denials",
                action="repeated_tool_denials",
                workspace_id=run_workspace_id,
                outcome="denied",
                severity="high",
                target_type="integration_connection",
                target_id=connection_id,
                metadata={"count_last_10m": recent},
            )
        raise


def _authorize_connection_tool(
    *,
    connection_id,
    run_workspace_id,
    tool_name,
    action,
    mode="live",
    estimated_cost=None,
    resource=None,
    fields=None,
    risk_level="low",
    run_id=None,
    actor=None,
):
    """Resolve and authorize against current locked connection state at execution time."""
    if action not in {"read", "write"}:
        raise ConnectionDenied("Unsupported connection action.")
    if mode in {"replay", "dry_run", "compare", "demo"} and action == "write":
        raise ConnectionDenied("Live writes are disabled in this execution mode.")
    decision = None
    policy_action = None
    try:
        with transaction.atomic():
            connection = IntegrationConnection.objects.select_for_update().get(
                pk=connection_id, workspace_id=run_workspace_id
            )
            if connection.status != "active" or connection.revoked_at is not None:
                raise ConnectionDenied("Connection is not active.")
            if connection.expires_at and connection.expires_at <= timezone.now():
                raise ConnectionDenied("Connection has expired.")
            if tool_name not in connection.allowed_tools:
                raise ConnectionDenied("Tool is not allowlisted for this connection.")

            from orchestration_contracts.effects import tool_is_read_only

            if (action == "read") != tool_is_read_only(tool_name):
                raise ConnectionDenied(
                    "Requested action does not match the tool's declared effect."
                )
            if f"{connection.provider}.{action}" not in connection.scopes:
                raise ConnectionDenied("Connection lacks the required action scope.")
            from orchestration_contracts.policy import (
                action_context,
                evaluate_workspace_action,
            )

            policy_action = action_context(
                tool=tool_name,
                params={"target": resource, **{str(f): None for f in (fields or [])}},
                provider=connection.provider,
                region=connection.region,
                risk_level=risk_level,
                action=action,
            )
            if fields is not None:
                policy_action["fields"] = sorted(set(map(str, fields)))
            if estimated_cost is not None:
                policy_action["spend"] = estimated_cost
            decision = evaluate_workspace_action(run_workspace_id, policy_action)
            if decision.allowed:
                _enforce_limits(connection, estimated_cost)
    except (IntegrationConnection.DoesNotExist, ValueError, TypeError) as exc:
        raise ConnectionDenied("Connection is unavailable for this workspace.") from exc
    if decision is not None:
        from orchestration_contracts.policy import record_policy_evaluation

        record_policy_evaluation(
            workspace_id=run_workspace_id,
            action=policy_action,
            decision=decision,
            run_id=run_id,
            actor=actor,
        )
        if not decision.allowed:
            raise ConnectionDenied(
                f"Workspace policy denied action: {decision.reason}."
            )
    return connection


def _enforce_limits(connection, estimated_cost):
    now = timezone.now()
    limits = connection.rate_limit if isinstance(connection.rate_limit, dict) else {}
    max_calls = limits.get("max_calls")
    window_seconds = limits.get("window_seconds", 60)
    if max_calls is not None:
        try:
            max_calls, window_seconds = int(max_calls), max(1, int(window_seconds))
        except (TypeError, ValueError) as exc:
            raise ConnectionDenied(
                "Connection rate limit configuration is invalid."
            ) from exc
        if max_calls < 1:
            raise ConnectionDenied("Connection rate limit configuration is invalid.")
        if (
            connection.rate_window_started_at is None
            or connection.rate_window_started_at + timedelta(seconds=window_seconds)
            <= now
        ):
            connection.rate_window_started_at = now
            connection.calls_in_window = 0
        if connection.calls_in_window >= max_calls:
            raise ConnectionDenied("Connection rate limit exceeded.")
        connection.calls_in_window += 1

    if connection.budget_limit is not None:
        if estimated_cost is None:
            raise ConnectionDenied(
                "An estimated cost is required by this connection's budget policy."
            )
        try:
            cost = Decimal(str(estimated_cost))
        except (InvalidOperation, TypeError) as exc:
            raise ConnectionDenied("Estimated cost is invalid.") from exc
        if (
            not cost.is_finite()
            or cost < 0
            or connection.budget_used + cost > connection.budget_limit
        ):
            raise ConnectionDenied("Connection budget would be exceeded.")
        connection.budget_used += cost

    if max_calls is not None or connection.budget_limit is not None:
        connection.save(
            update_fields=[
                "calls_in_window",
                "rate_window_started_at",
                "budget_used",
                "updated_at",
            ]
        )
