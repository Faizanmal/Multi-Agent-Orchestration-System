"""Approval-gated execution helpers for integration effects."""

import hashlib
import json
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

READ_PREFIXES = (
    "get_",
    "list_",
    "read_",
    "search_",
    "fetch_",
    "query_",
    "check_",
    "find_",
)


def tool_is_read_only(tool_name):
    action = tool_name.split(".", 1)[-1].lower()
    return action.startswith(READ_PREFIXES) or action in {
        "get",
        "list",
        "read",
        "search",
        "query",
        "fetch",
    }


def _digest(payload):
    return hashlib.sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def propose_effect(*, run, integration, tool_name, params, requester, node_id=""):
    """Persist an immutable intent and pause the run; never calls the provider."""
    from orchestration_contracts.models import Approval, ApprovalAudit, EffectIntent
    from security.injection import classify_effect_risk

    if not isinstance(params, dict):
        return {"status": "error", "message": "Effect arguments must be an object."}
    risk = classify_effect_risk(tool_name, params)

    workspace_id = run.workspace_id
    if (
        not workspace_id
        or not requester.workspace_memberships.filter(
            workspace_id=workspace_id, role__in=("admin", "member")
        ).exists()
    ):
        return {
            "status": "error",
            "message": "Workflow run has no authorized workspace.",
        }
    from api_integrations.models import IntegrationConnection
    from orchestration_contracts.policy import action_context, evaluate_workspace_action

    matching_connections = [
        row
        for row in IntegrationConnection.objects.filter(
            workspace_id=workspace_id,
            integration=integration,
            status="active",
            revoked_at__isnull=True,
        )
        if tool_name in row.allowed_tools
    ]
    region = (
        matching_connections[0].region if len(matching_connections) == 1 else "unknown"
    )
    policy_action = action_context(
        tool=tool_name,
        params=params,
        provider=tool_name.split(".", 1)[0],
        region=region,
        risk_level=risk.risk.value,
        action="write",
    )
    policy_decision = evaluate_workspace_action(workspace_id, policy_action)
    from orchestration_contracts.policy import record_policy_evaluation

    record_policy_evaluation(
        workspace_id=workspace_id,
        action=policy_action,
        decision=policy_decision,
        run=run,
        actor=requester,
    )
    from authentication.audit_stream import append_event

    append_event(
        event_type="policy.action_evaluated",
        action="policy_preflight",
        user=requester,
        workspace_id=workspace_id,
        outcome="allowed" if policy_decision.allowed else "denied",
        severity="warning" if not policy_decision.allowed else "info",
        target_type="workflow_run",
        target_id=run.pk,
        provider=tool_name.split(".", 1)[0],
        metadata={
            "tool": tool_name,
            "policy_version": policy_decision.policy_version,
            "rule_id": policy_decision.rule_id,
            "reason": policy_decision.reason,
            "risk_level": risk.risk.value,
            "decision": policy_decision.as_dict(),
        },
    )
    if not policy_decision.allowed:
        return {
            "status": "policy_denied",
            "message": f"Policy blocked {tool_name}: {policy_decision.reason}.",
            "policy_decision": policy_decision.as_dict(),
        }
    eligible = list(
        type(requester)
        .objects.filter(
            workspace_memberships__workspace_id=workspace_id,
            workspace_memberships__role__in=policy_decision.approver_roles,
        )
        .exclude(pk=requester.pk)
        .distinct()
        .values_list("pk", flat=True)
    )
    if not eligible:
        return {
            "status": "error",
            "message": "A separate eligible reviewer is required before proposing an effect.",
        }
    payload = {
        "tool": tool_name,
        "workflow_node_id": node_id,
        "target": params.get("target", params.get("url", integration.name)),
        "params": params,
    }
    digest = _digest(payload)
    with transaction.atomic():
        effect = EffectIntent.objects.create(
            workspace_id=workspace_id,
            run=run,
            integration_key=tool_name.split(".", 1)[0],
            method=tool_name,
            payload_digest=digest,
            canonical_payload=payload,
            idempotency_key=f"{run.pk}:{tool_name}:{digest[:24]}",
            requester=requester,
            risk_level=risk.risk.value,
            reason=risk.reason,
            connection_ref=str(integration.pk),
            policy_version=policy_decision.policy_version,
            policy_decision=policy_decision.as_dict(),
            execution_mode=run.execution_mode,
        )
        approval = Approval.objects.create(
            workspace_id=workspace_id,
            effect=effect,
            actor=requester,
            payload_digest=digest,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        ApprovalAudit.objects.create(
            approval=approval,
            actor=requester,
            action="requested",
            intent_digest=digest,
            policy_version=effect.policy_version,
            connection_ref=effect.connection_ref,
            revision=approval.revision,
        )
        append_event(
            event_type="effect.proposed",
            action="effect_proposed",
            user=requester,
            workspace_id=workspace_id,
            severity="warning" if risk.risk.value != "low" else "info",
            target_type="effect_intent",
            target_id=effect.pk,
            correlation_id=effect.pk,
            provider=tool_name.split(".", 1)[0],
            metadata={
                "approval_id": str(approval.pk),
                "intent_digest": digest,
                "run_id": str(run.pk),
                "workflow_step_id": node_id,
                "tool": tool_name,
                "risk_level": risk.risk.value,
                "status": "proposed",
                "executed": False,
            },
        )
        append_event(
            event_type="approval.requested",
            action="approval_requested",
            user=requester,
            workspace_id=workspace_id,
            target_type="approval",
            target_id=approval.pk,
            correlation_id=effect.pk,
            provider=tool_name.split(".", 1)[0],
            metadata={
                "effect_id": str(effect.pk),
                "intent_digest": digest,
                "risk_level": risk.risk.value,
                "status": "pending",
            },
        )
        from notifications.models import Notification

        Notification.objects.bulk_create(
            [
                Notification(
                    user_id=uid,
                    title="Approval requested",
                    message=f"Review a {tool_name} workflow action.",
                    notification_type="warning",
                    data={"approval_id": str(approval.pk), "intent_digest": digest},
                    action_url=f"/approvals?approval={approval.pk}",
                )
                for uid in eligible
            ]
        )
    return {
        "status": "awaiting_approval",
        "approval_id": str(approval.pk),
        "effect_id": str(effect.pk),
        "message": "The action is paused until an eligible reviewer approves it.",
        "policy_decision": policy_decision.as_dict(),
    }


def execute_approved_effect(approval_id, actor):
    """Execute a granted immutable intent once; ambiguous outcomes require reconciliation."""
    from api_integrations.models import APIIntegration
    from api_integrations.registry import IntegrationToolRegistry
    from orchestration_contracts.models import Approval, ApprovalAudit, EffectIntent

    with transaction.atomic():
        approval = (
            Approval.objects.select_for_update()
            .select_related("effect", "workspace")
            .filter(pk=approval_id)
            .first()
        )
        if not approval:
            from authentication.audit_stream import append_event

            append_event(
                event_type="security.approval_bypass_attempt",
                action="approval_execute_unknown",
                user=actor,
                outcome="denied",
                severity="critical",
                target_type="approval",
                target_id=approval_id,
                metadata={"reason": "approval_not_found"},
            )
            return {"status": "error", "message": "Approval not found."}
        if not actor.workspace_memberships.filter(
            workspace_id=approval.workspace_id, role__in=("admin", "member")
        ).exists():
            from authentication.audit_stream import append_event

            append_event(
                event_type="security.cross_tenant_idor",
                action="effect_execute_denied",
                user=actor,
                workspace_id=approval.workspace_id,
                outcome="denied",
                severity="high",
                target_type="approval",
                target_id=approval.pk,
                correlation_id=approval.effect_id,
                metadata={"reason": "membership_required"},
            )
            return {
                "status": "error",
                "message": "Not authorized to execute this approval.",
            }
        effect = EffectIntent.objects.select_for_update().get(pk=approval.effect_id)
        if (
            approval.status != "granted"
            or approval.expires_at <= timezone.now()
            or effect.status != "approved"
        ):
            from authentication.audit_stream import append_event

            append_event(
                event_type="security.approval_bypass_attempt",
                action="approval_execute_not_granted",
                user=actor,
                workspace_id=approval.workspace_id,
                outcome="denied",
                severity="critical",
                target_type="approval",
                target_id=approval.pk,
                correlation_id=approval.effect_id,
                metadata={
                    "reason": "expired_unapproved_or_consumed",
                    "approval_status": approval.status,
                    "effect_status": effect.status,
                },
            )
            return {
                "status": "error",
                "message": "Approval is expired, unapproved, or already consumed.",
            }
        if effect.run.workspace_id != approval.workspace_id:
            from authentication.audit_stream import append_event

            append_event(
                event_type="security.approval_bypass_attempt",
                action="approval_workspace_mismatch",
                user=actor,
                workspace_id=approval.workspace_id,
                outcome="denied",
                severity="critical",
                target_type="approval",
                target_id=approval.pk,
                correlation_id=effect.pk,
                metadata={"reason": "effect_run_workspace_mismatch"},
            )
            return {
                "status": "error",
                "message": "Approval workspace does not match the workflow run.",
            }
        if (
            approval.payload_digest != effect.payload_digest
            or _digest(effect.canonical_payload) != effect.payload_digest
        ):
            from authentication.audit_stream import append_event

            append_event(
                event_type="security.approval_bypass_attempt",
                action="approval_digest_mismatch",
                user=actor,
                workspace_id=approval.workspace_id,
                outcome="denied",
                severity="critical",
                target_type="effect_intent",
                target_id=effect.pk,
                correlation_id=effect.pk,
                metadata={"reason": "intent_digest_mismatch"},
            )
            return {
                "status": "error",
                "message": "The approved intent digest no longer matches.",
            }
        integration = APIIntegration.objects.filter(
            pk=effect.connection_ref, created_by=effect.requester, status="active"
        ).first()
        if not integration:
            return {
                "status": "error",
                "message": "The approved connection is unavailable.",
            }
        provider = IntegrationToolRegistry.get_provider(integration)
        if not provider or not effect.method.startswith(provider.provider_key + "."):
            return {
                "status": "error",
                "message": "The approved tool does not belong to this connection.",
            }
        from api_integrations.models import IntegrationConnection

        connections = [
            row
            for row in IntegrationConnection.objects.filter(
                integration=integration, workspace_id=approval.workspace_id
            )
            if effect.method in row.allowed_tools
        ]
        if len(connections) != 1:
            return {
                "status": "error",
                "message": "The approved workspace connection is unavailable or ambiguous.",
            }
        connection = connections[0]
        params = effect.canonical_payload.get("params", {})
        from orchestration_contracts.policy import (
            action_context,
            evaluate_workspace_action,
        )

        current_policy_action = action_context(
            tool=effect.method,
            params=params,
            provider=effect.integration_key,
            region=connection.region,
            risk_level=effect.risk_level,
            action="write",
        )
        current_decision = evaluate_workspace_action(
            approval.workspace_id, current_policy_action
        )
        from orchestration_contracts.policy import record_policy_evaluation

        record_policy_evaluation(
            workspace_id=approval.workspace_id,
            action=current_policy_action,
            decision=current_decision,
            run=effect.run,
            actor=actor,
        )
        actor_role = (
            actor.workspace_memberships.filter(workspace_id=approval.workspace_id)
            .values_list("role", flat=True)
            .first()
        )
        if (
            not current_decision.allowed
            or actor_role not in current_decision.approver_roles
        ):
            denial_reason = (
                current_decision.reason
                if not current_decision.allowed
                else "approver_role_not_allowed_by_current_policy"
            )
            effect.status = "failed"
            effect.provider_receipt = {
                "status": "policy_denied",
                "reason": denial_reason,
                "decision": current_decision.as_dict(),
            }
            effect.save(update_fields=["status", "provider_receipt", "updated_at"])
            approval.status = "revoked"
            approval.save(update_fields=["status"])
            ApprovalAudit.objects.create(
                approval=approval,
                actor=actor,
                action="policy_revoked",
                intent_digest=effect.payload_digest,
                policy_version=current_decision.policy_version,
                connection_ref=effect.connection_ref,
                revision=approval.revision,
            )
            from authentication.audit_stream import append_event

            append_event(
                event_type="policy.action_evaluated",
                action="policy_recheck_denied",
                user=actor,
                workspace_id=approval.workspace_id,
                outcome="denied",
                severity="high",
                target_type="effect_intent",
                target_id=effect.pk,
                correlation_id=effect.pk,
                provider=effect.integration_key,
                metadata={
                    "tool": effect.method,
                    "policy_version": current_decision.policy_version,
                    "reason": denial_reason,
                    "decision": current_decision.as_dict(),
                    "approval_id": str(approval.pk),
                },
            )
            return {
                "status": "policy_denied",
                "message": "Current workspace policy blocked this previously approved action.",
                "policy_decision": current_decision.as_dict(),
            }
        from billing.usage import QuotaExceeded, admit_usage

        try:
            admit_usage(
                approval.workspace_id,
                "tool_invocations",
                event_key=f"approved-effect:{approval.pk}",
                run_id=effect.run_id,
                step_id=effect.canonical_payload.get("workflow_node_id", ""),
                provider=effect.integration_key,
                tool=effect.method,
                source="approved_effect",
            )
        except QuotaExceeded as exc:
            return {
                "status": "quota_exceeded",
                "message": str(exc),
                "metric": exc.metric,
            }
        effect.status = "executing"
        effect.save(update_fields=["status", "updated_at"])
        approval.consumed_at = timezone.now()
        approval.save(update_fields=["consumed_at"])
        ApprovalAudit.objects.create(
            approval=approval,
            actor=actor,
            action="execution_started",
            intent_digest=effect.payload_digest,
            policy_version=effect.policy_version,
            connection_ref=effect.connection_ref,
            revision=approval.revision,
        )
        from authentication.audit_stream import append_event

        append_event(
            event_type="effect.execution_started",
            action="effect_execution_started",
            user=actor,
            workspace_id=approval.workspace_id,
            severity="high",
            target_type="effect_intent",
            target_id=effect.pk,
            correlation_id=effect.pk,
            provider=effect.integration_key,
            metadata={
                "approval_id": str(approval.pk),
                "run_id": str(effect.run_id),
                "workflow_step_id": effect.canonical_payload.get(
                    "workflow_node_id", ""
                ),
                "intent_digest": effect.payload_digest,
                "status": "execution_started",
            },
        )
    try:
        from api_integrations.connection_policy import ConnectionDenied
        from api_integrations.credential_context import provide_authorized_credentials

        with provide_authorized_credentials(
            integration,
            connection,
            approval.workspace_id,
            effect.method,
            "write",
            mode=effect.execution_mode,
            estimated_cost=effect.canonical_payload.get("estimated_cost"),
            resource=params.get("target", params.get("id", params.get("record_id"))),
            fields=[
                key
                for key in params
                if key not in {"target", "id", "record_id", "estimated_cost", "region"}
            ],
            risk_level=effect.risk_level,
            run_id=effect.run_id,
            actor=actor,
        ):
            result = provider.timed_execute(integration, effect.method, params)
    except ConnectionDenied:
        result = {
            "status": "policy_denied",
            "message": "Connection policy denied the approved action.",
        }
    except Exception as exc:  # noqa: BLE001 - provider outcomes may be ambiguous
        result = {
            "status": "reconcile_needed",
            "message": f"Provider outcome is uncertain ({type(exc).__name__}); do not retry automatically.",
        }
    with transaction.atomic():
        effect = EffectIntent.objects.select_for_update().get(pk=effect.pk)
        effect.status = (
            "verified"
            if result.get("status") == "success"
            else (
                "failed"
                if result.get("status") == "policy_denied"
                else "reconcile_needed"
            )
        )
        effect.provider_receipt = {
            "status": result.get("status"),
            "message": str(result.get("message", ""))[:500],
        }
        effect.save(update_fields=["status", "provider_receipt", "updated_at"])
        if effect.status in {"verified", "failed"}:
            approval.status = "consumed"
            approval.save(update_fields=["status"])
        audit_action = {
            "verified": "executed",
            "failed": "execution_denied_by_policy",
        }.get(effect.status, "execution_uncertain")
        ApprovalAudit.objects.create(
            approval=approval,
            actor=actor,
            action=audit_action,
            intent_digest=effect.payload_digest,
            policy_version=effect.policy_version,
            connection_ref=effect.connection_ref,
            revision=approval.revision,
        )
        append_event(
            event_type="effect.execution_outcome",
            action=audit_action,
            user=actor,
            workspace_id=approval.workspace_id,
            outcome=effect.status,
            severity=(
                "high" if effect.status in {"reconcile_needed", "failed"} else "info"
            ),
            target_type="effect_intent",
            target_id=effect.pk,
            correlation_id=effect.pk,
            provider=effect.integration_key,
            metadata={
                "approval_id": str(approval.pk),
                "intent_digest": effect.payload_digest,
                "run_id": str(effect.run_id),
                "workflow_step_id": effect.canonical_payload.get(
                    "workflow_node_id", ""
                ),
                "provider_status": result.get("status"),
                "effect_status": effect.status,
                "executed": effect.status == "verified",
            },
        )
    return {"status": effect.status, "result": result}
