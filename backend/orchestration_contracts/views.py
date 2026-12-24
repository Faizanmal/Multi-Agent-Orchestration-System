import hashlib
import json
import logging
from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from workflow_builder.serializers import WorkflowExecutionSerializer

from .models import Approval, ApprovalAudit, EffectIntent

logger = logging.getLogger(__name__)


def _intent_digest(effect):
    canonical = json.dumps(
        effect.canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _safe(value):
    import re

    secret = re.compile(
        r"(secret|token|password|authorization|api[_-]?key|credential|phone|ssn)",
        re.IGNORECASE,
    )
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if secret.search(str(k)) else _safe(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_safe(v) for v in value]
    if isinstance(value, str):
        value = re.sub(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", value
        )
        return re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*", r"\1[REDACTED]", value)
    return value


class ApprovalInboxViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = (IsAuthenticated,)

    def _memberships(self):
        return self.request.user.workspace_memberships.filter(
            role__in=("admin", "member")
        )

    def get_queryset(self):
        memberships = self._memberships().values_list("workspace_id", flat=True)
        admin_workspaces = self.request.user.workspace_memberships.filter(
            role="admin"
        ).values_list("workspace_id", flat=True)
        qs = (
            Approval.objects.filter(workspace_id__in=memberships)
            .select_related(
                "effect",
                "effect__run",
                "effect__requester",
                "actor",
                "assigned_to",
                "workspace",
            )
            .exclude(effect__requester=self.request.user)
        )
        # Assigned requests are actionable only by their assignee.
        qs = qs.filter(
            Q(assigned_to__isnull=True)
            | Q(assigned_to=self.request.user)
            | Q(workspace_id__in=admin_workspaces)
        )
        params = self.request.query_params
        for key, field in (
            ("workspace", "workspace_id"),
            ("workflow", "effect__run__workflow_id"),
            ("requester", "effect__requester_id"),
            ("connector", "effect__integration_key"),
            ("status", "status"),
            ("risk", "effect__risk_level"),
        ):
            value = params.get(key)
            if value:
                if key == "status" and value == "expired":
                    qs = qs.filter(
                        Q(status="expired")
                        | Q(status="pending", expires_at__lte=timezone.now())
                    )
                elif key == "status" and value == "pending":
                    qs = qs.filter(status="pending", expires_at__gt=timezone.now())
                elif key == "status" and value == "consumed":
                    qs = qs.filter(
                        Q(status="consumed")
                        | Q(status="granted", effect__status="verified")
                    )
                else:
                    qs = qs.filter(**{field: value})
        deadline_before = params.get("deadline_before")
        if deadline_before:
            qs = qs.filter(expires_at__lte=deadline_before)
        deadline_after = params.get("deadline_after")
        if deadline_after:
            qs = qs.filter(expires_at__gte=deadline_after)
        return qs.order_by("expires_at", "created_at")

    def _expire_due(self):
        now = timezone.now()
        workspace_ids = self._memberships().values_list("workspace_id", flat=True)
        expired_ids = Approval.objects.filter(
            workspace_id__in=workspace_ids, status="pending", expires_at__lte=now
        ).values_list("pk", flat=True)
        from notifications.models import Notification

        for approval_id in expired_ids.iterator():
            with transaction.atomic():
                approval = (
                    Approval.objects.select_for_update()
                    .select_related("effect")
                    .filter(pk=approval_id, status="pending", expires_at__lte=now)
                    .first()
                )
                if not approval:
                    continue
                approval.status = "expired"
                approval.revision += 1
                approval.save(update_fields=["status", "revision"])
                if approval.effect.status == "proposed":
                    approval.effect.status = "expired"
                    approval.effect.save(update_fields=["status", "updated_at"])
                ApprovalAudit.objects.create(
                    approval=approval,
                    actor=None,
                    action="expired",
                    intent_digest=approval.payload_digest,
                    policy_version=approval.effect.policy_version,
                    connection_ref=approval.effect.connection_ref,
                    revision=approval.revision,
                )
                requester = approval.effect.requester
                if (
                    requester
                    and requester.workspace_memberships.filter(
                        workspace_id=approval.workspace_id
                    ).exists()
                ):
                    Notification.objects.create(
                        user=requester,
                        title="Approval expired",
                        message="An approval request expired before a decision was recorded.",
                        notification_type="warning",
                        data={
                            "approval_id": str(approval.id),
                            "intent_digest": approval.payload_digest,
                        },
                        action_url=f"/approvals?approval={approval.id}",
                    )

    def _can_act(self, approval):
        membership = self.request.user.workspace_memberships.filter(
            workspace_id=approval.workspace_id, role__in=("admin", "member")
        ).first()
        if not membership:
            raise PermissionDenied("You cannot review approvals in this workspace.")
        if (
            approval.assigned_to_id
            and approval.assigned_to_id != self.request.user.id
            and membership.role != "admin"
        ):
            raise PermissionDenied("This approval is assigned to another reviewer.")
        captured_roles = approval.effect.policy_decision.get("approver_roles")
        if captured_roles is not None and membership.role not in captured_roles:
            raise PermissionDenied(
                "Your role is not an approver for the policy version that proposed this action."
            )
        if approval.effect.requester_id == self.request.user.id:
            raise PermissionDenied(
                "The requester cannot approve or execute their own effect."
            )

    def _serialize(self, approval, include_audit=False):
        effect = approval.effect
        now_expired = (
            approval.status == "pending" and approval.expires_at <= timezone.now()
        )
        effective_status = (
            "expired"
            if now_expired
            else (
                "consumed"
                if approval.status == "granted" and effect.status == "verified"
                else approval.status
            )
        )
        data = {
            "id": str(approval.id),
            "revision": approval.revision,
            "status": effective_status,
            "workspace": {
                "id": str(approval.workspace_id),
                "name": approval.workspace.name,
            },
            "workflow": {
                "id": str(effect.run.workflow_id),
                "name": effect.run.workflow.name,
            },
            "run_id": str(effect.run_id),
            "requester": {
                "id": (
                    str(effect.requester_id)
                    if effect.requester_id
                    and effect.requester.workspace_memberships.filter(
                        workspace_id=approval.workspace_id
                    ).exists()
                    else None
                ),
                "name": (
                    effect.requester.get_full_name()
                    if effect.requester_id
                    and effect.requester.workspace_memberships.filter(
                        workspace_id=approval.workspace_id
                    ).exists()
                    else "Unknown"
                ),
            },
            "risk": effect.risk_level,
            "deadline": approval.expires_at,
            "connector": effect.integration_key,
            "connection_ref": effect.connection_ref,
            "method": effect.method,
            "target": _safe(
                effect.canonical_payload.get(
                    "target", effect.canonical_payload.get("url", "")
                )
            ),
            "proposed_action": _safe(effect.canonical_payload),
            "pre_action_snapshot": _safe(effect.pre_action_snapshot),
            "reason": _safe(effect.reason),
            "source_artifact_id": (
                str(effect.source_artifact_id) if effect.source_artifact_id else None
            ),
            "approval_scope": effect.approval_scope,
            "intent_digest": effect.payload_digest,
            "approval_digest": approval.payload_digest,
            "assigned_to": (
                str(approval.assigned_to_id) if approval.assigned_to_id else None
            ),
            "comment": _safe(approval.comment),
            "effect_status": effect.status,
        }
        if include_audit:
            data["audit"] = [
                {
                    "actor": str(a.actor_id) if a.actor_id else "system",
                    "action": a.action,
                    "comment": _safe(a.comment),
                    "intent_digest": a.intent_digest,
                    "policy_version": a.policy_version,
                    "connection_ref": a.connection_ref,
                    "revision": a.revision,
                    "created_at": a.created_at,
                }
                for a in approval.audit_entries.select_related("actor").all()
            ]
        return data

    def list(self, request, *args, **kwargs):
        self._expire_due()
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        data = (
            [self._serialize(x) for x in page]
            if page is not None
            else [self._serialize(x) for x in queryset]
        )
        return self.get_paginated_response(data) if page is not None else Response(data)

    def retrieve(self, request, *args, **kwargs):
        approval = self.get_object()
        self._can_act(approval)
        return Response(self._serialize(approval, include_audit=True))

    def _notify(self, approval, title, message):
        from notifications.models import Notification

        requester = approval.effect.requester
        if (
            requester
            and requester.workspace_memberships.filter(
                workspace_id=approval.workspace_id
            ).exists()
        ):
            Notification.objects.create(
                user=requester,
                title=title,
                message=message,
                notification_type="warning",
                data={
                    "approval_id": str(approval.id),
                    "intent_digest": approval.payload_digest,
                },
                action_url=f"/approvals?approval={approval.id}",
            )

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def open_for_review(self, request):
        """Create a review record from a persisted authoritative effect ID only."""
        effect_id = request.data.get("effect_id")
        memberships = self._memberships()
        effect = get_object_or_404(
            EffectIntent.objects.select_for_update().filter(
                workspace_id__in=memberships.values_list("workspace_id", flat=True)
            ),
            pk=effect_id,
        )
        if (
            effect.status != "proposed"
            or effect.execution_mode != "live"
            or effect.approval_scope != "single_intent"
            or _intent_digest(effect) != effect.payload_digest
            or "*" in json.dumps(effect.canonical_payload, sort_keys=True)
        ):
            return Response(
                {"error": "Effect is not an eligible immutable single-intent request."},
                status=status.HTTP_409_CONFLICT,
            )
        approval = Approval.objects.filter(effect=effect, status="pending").first()
        if approval is None:
            assignee_id = request.data.get("assigned_to")
            assignee = None
            if assignee_id:
                assignee = get_object_or_404(type(request.user), pk=assignee_id)
                if not assignee.workspace_memberships.filter(
                    workspace_id=effect.workspace_id, role__in=("admin", "member")
                ).exists():
                    return Response(
                        {"error": "Assignee must be an eligible workspace member."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            approval = Approval.objects.create(
                workspace=effect.workspace,
                effect=effect,
                actor=request.user,
                assigned_to=assignee,
                payload_digest=effect.payload_digest,
                expires_at=timezone.now() + timedelta(hours=1),
            )
            self._audit(approval, "requested")
            if assignee:
                from notifications.models import Notification

                Notification.objects.create(
                    user=assignee,
                    title="Approval requested",
                    message=f"Review a {effect.risk_level}-risk {effect.integration_key} action.",
                    notification_type="warning",
                    data={
                        "approval_id": str(approval.id),
                        "intent_digest": approval.payload_digest,
                    },
                    action_url=f"/approvals?approval={approval.id}",
                )
            else:
                from notifications.models import Notification

                reviewer_ids = memberships.filter(
                    workspace_id=effect.workspace_id
                ).values_list("user_id", flat=True)
                Notification.objects.bulk_create(
                    [
                        Notification(
                            user_id=user_id,
                            title="Approval requested",
                            message=f"Review a {effect.risk_level}-risk {effect.integration_key} action.",
                            notification_type="warning",
                            data={
                                "approval_id": str(approval.id),
                                "intent_digest": approval.payload_digest,
                            },
                            action_url=f"/approvals?approval={approval.id}",
                        )
                        for user_id in reviewer_ids
                    ]
                )
        else:
            self._can_act(approval)
        return Response(
            self._serialize(approval, include_audit=True),
            status=status.HTTP_201_CREATED,
        )

    def _audit(self, approval, action_name, comment=""):
        ApprovalAudit.objects.create(
            approval=approval,
            actor=self.request.user,
            action=action_name,
            comment=comment,
            intent_digest=approval.effect.payload_digest,
            policy_version=approval.effect.policy_version,
            connection_ref=approval.effect.connection_ref,
            revision=approval.revision,
        )
        from authentication.audit_stream import append_event

        append_event(
            event_type=f"approval.{action_name}",
            action=f"approval_{action_name}",
            user=self.request.user,
            workspace_id=approval.workspace_id,
            outcome="success",
            severity="info",
            target_type="approval",
            target_id=approval.pk,
            correlation_id=approval.effect_id,
            metadata={
                "approval_id": str(approval.pk),
                "effect_id": str(approval.effect_id),
                "intent_digest": approval.effect.payload_digest,
                "policy_version": approval.effect.policy_version,
                "revision": approval.revision,
            },
        )
        if action_name in {"requested", "approve", "deny", "expired"}:
            try:
                from public_api.webhook_service import emit_workspace_event

                emit_workspace_event(
                    approval.workspace_id,
                    "approval.status",
                    approval.pk,
                    approval.status,
                )
            except Exception as exc:  # webhook outbox must not change approval outcome
                logger.warning(
                    "approval_webhook_enqueue_failed approval=%s error=%s",
                    approval.pk,
                    type(exc).__name__,
                )

    def _lock_pending(self, pk, request):
        approval = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        self._can_act(approval)
        if approval.status != "pending" or approval.expires_at <= timezone.now():
            if approval.status == "pending":
                approval.status = "expired"
                approval.revision += 1
                approval.save(update_fields=["status", "revision"])
                approval.effect.status = "expired"
                approval.effect.save(update_fields=["status", "updated_at"])
                self._audit(approval, "expired")
                self._notify(
                    approval,
                    "Approval expired",
                    "An approval request expired before a decision was recorded.",
                )
            return approval, Response(
                {"error": "Approval is no longer pending."},
                status=status.HTTP_409_CONFLICT,
            )
        if approval.effect.status != "proposed":
            return approval, Response(
                {"error": "Effect is no longer in a proposed state."},
                status=status.HTTP_409_CONFLICT,
            )
        if approval.payload_digest != approval.effect.payload_digest:
            return approval, Response(
                {"error": "Intent changed after this approval was created."},
                status=status.HTTP_409_CONFLICT,
            )
        if approval.effect.approval_scope != "single_intent" or "*" in json.dumps(
            approval.effect.canonical_payload, sort_keys=True
        ):
            return approval, Response(
                {"error": "Broad or wildcard approval scopes are not permitted."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if _intent_digest(approval.effect) != approval.effect.payload_digest:
            return approval, Response(
                {
                    "error": "Stored intent payload does not match its authoritative digest."
                },
                status=status.HTTP_409_CONFLICT,
            )
        try:
            expected_revision = int(request.data.get("expected_revision"))
        except (TypeError, ValueError):
            expected_revision = -1
        if (
            expected_revision != approval.revision
            or request.data.get("expected_digest") != approval.payload_digest
        ):
            return approval, Response(
                {"error": "Approval changed or intent digest is stale."},
                status=status.HTTP_409_CONFLICT,
            )
        return approval, None

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def decide(self, request, pk=None):
        approval, error = self._lock_pending(pk, request)
        if error:
            return error
        decision = request.data.get("decision")
        if decision not in ("approve", "deny"):
            return Response(
                {"error": "decision must be approve or deny"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if decision == "approve" and approval.effect.execution_mode != "live":
            return Response(
                {"error": "Only live-mode intents can be approved for execution."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if decision == "approve":
            from .product_control import feature_enabled

            if not feature_enabled("policy_gates", approval.workspace_id):
                return Response(
                    {
                        "error": "Approvals are paused by the workspace policy safety switch."
                    },
                    status=503,
                )
        high_risk = approval.effect.risk_level in (
            "high",
            "critical",
        ) or approval.effect.method.upper() in ("DELETE", "PURGE", "DESTROY")
        if (
            decision == "approve"
            and high_risk
            and request.data.get("confirm_high_risk") is not True
        ):
            return Response(
                {
                    "error": "Explicit confirmation is required for this high-risk or destructive effect."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        approval.status = "granted" if decision == "approve" else "denied"
        approval.comment = str(request.data.get("comment", ""))[:4000]
        approval.revision += 1
        approval.save(update_fields=["status", "comment", "revision"])
        approval.effect.status = "approved" if decision == "approve" else "denied"
        approval.effect.save(update_fields=["status", "updated_at"])
        self._audit(approval, decision, approval.comment)
        from .product_control import record_product_event

        record_product_event(
            workspace_id=approval.workspace_id,
            event_type="approval_resolved",
            event_key=f"approval_resolved:{approval.pk}:{approval.revision}",
            actor=request.user,
            properties={
                "run_id": str(approval.effect.run_id),
                "status": approval.status,
            },
        )
        self._notify(
            approval,
            f"Approval {approval.status}",
            f"Your requested {approval.effect.method} action was {approval.status}.",
        )
        return Response(self._serialize(approval, include_audit=True))

    @action(detail=True, methods=["post"])
    def execute_approved(self, request, pk=None):
        """Execute the approved effect once and resume its durable workflow run."""
        approval = get_object_or_404(self.get_queryset(), pk=pk)
        self._can_act(approval)
        from .effects import execute_approved_effect

        outcome = execute_approved_effect(approval.pk, request.user)
        if outcome.get("status") != "verified":
            return Response(outcome, status=status.HTTP_409_CONFLICT)
        effect = approval.effect
        run = effect.run
        run.refresh_from_db()
        if run.status == "awaiting_approval":
            saved = run.output_data or {}
            paused_node = saved.get("_paused_node_id")
            if not paused_node:
                return Response(
                    {
                        "status": "verified",
                        "warning": "Effect executed, but the run has no resumable node checkpoint.",
                    },
                    status=status.HTTP_200_OK,
                )
            from agents.services.workflow_executor import VisualWorkflowExecutor

            context = {
                k: v
                for k, v in saved.items()
                if k not in ("_execution_log", "_paused_node_id", "_skipped_nodes")
            }
            context[f"node_{paused_node}"] = outcome.get("result", {})
            context["run_id"] = str(run.pk)
            definition = {
                "nodes": run.workflow_version.nodes_snapshot,
                "edges": run.workflow_version.edges_snapshot,
            }
            from .models import StepAttempt
            from .run_events import append_run_event

            append_run_event(
                run,
                "effect_executed",
                {
                    "node_id": paused_node,
                    "approval_id": str(approval.pk),
                    "effect_id": str(effect.pk),
                    "status": "verified",
                },
            )
            StepAttempt.objects.filter(
                run=run, node_id=str(paused_node), status="awaiting_approval"
            ).update(status="completed", finished_at=timezone.now())
            run.status = "running"
            run.save(update_fields=["status"])

            def persist_step_event(entry):
                safe_entry = WorkflowExecutionSerializer._sanitize(entry)
                append_run_event(
                    run, "step." + str(entry.get("status", "unknown")), safe_entry
                )
                try:
                    started = (
                        datetime.fromisoformat(entry["started_at"])
                        if entry.get("started_at")
                        else None
                    )
                    finished = (
                        datetime.fromisoformat(entry["timestamp"])
                        if entry.get("timestamp")
                        else None
                    )
                except (TypeError, ValueError):
                    started = finished = None
                node_id = str(entry.get("node_id", "unknown"))
                attempt_number = (
                    StepAttempt.objects.filter(run=run, node_id=node_id).count() + 1
                )
                StepAttempt.objects.create(
                    workspace=approval.workspace,
                    run=run,
                    node_id=node_id,
                    attempt_number=attempt_number,
                    status={
                        "success": "completed",
                        "failed": "failed",
                        "skipped": "failed",
                    }.get(entry.get("status"), str(entry.get("status", "unknown"))),
                    error_message=str(safe_entry.get("error", ""))[:2000],
                    started_at=started,
                    finished_at=finished,
                )

            try:
                resumed = VisualWorkflowExecutor(
                    definition,
                    context=context,
                    user=run.workflow.user,
                    event_callback=persist_step_event,
                    resume_after_node=paused_node,
                ).execute()
                run.status = (
                    resumed.get("status")
                    if resumed.get("status")
                    in ("completed", "cancelled", "awaiting_approval")
                    else "failed"
                )
                run.output_data = {
                    **resumed.get("context", {}),
                    "_execution_log": (saved.get("_execution_log") or [])
                    + resumed.get("log", []),
                    "_paused_node_id": resumed.get("paused_node_id"),
                    "_skipped_nodes": resumed.get("skipped_nodes", []),
                }
                if run.status == "failed":
                    run.stop_reason = "Workflow failed after the approved action was executed. Review the run event timeline."
            except Exception as exc:
                run.status = "failed"
                run.error_message = f"Workflow resume failed after effect execution: {type(exc).__name__}"
                run.stop_reason = "The approved action executed, but workflow resumption failed. Review the run and effect audit before recovery."
                run.output_data = {
                    **context,
                    "_execution_log": saved.get("_execution_log", []),
                    "_paused_node_id": paused_node,
                }
            run.completed_at = (
                None if run.status == "awaiting_approval" else timezone.now()
            )
            from .provenance import scrub as scrub_provenance

            run.output_data = scrub_provenance(run.output_data)
            run.error_message = scrub_provenance(run.error_message)
            run.save(
                update_fields=[
                    "status",
                    "output_data",
                    "completed_at",
                    "stop_reason",
                    "error_message",
                ]
            )
            if run.status in ("completed", "failed", "cancelled"):
                from .provenance import capture_run_manifest

                try:
                    capture_run_manifest(run)
                except Exception:
                    logger.exception(
                        "Run provenance capture failed after approval for run %s",
                        run.pk,
                    )
        return Response(
            {
                "status": "verified",
                "run_status": run.status,
                "approval": self._serialize(approval, include_audit=True),
            }
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def assign(self, request, pk=None):
        approval = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        self._can_act(approval)
        try:
            expected = int(request.data.get("expected_revision"))
        except (TypeError, ValueError):
            expected = -1
        if (
            approval.status != "pending"
            or approval.expires_at <= timezone.now()
            or expected != approval.revision
        ):
            return Response(
                {"error": "Approval is stale or no longer pending."},
                status=status.HTTP_409_CONFLICT,
            )
        assignee = get_object_or_404(
            type(request.user), pk=request.data.get("assignee_id")
        )
        if not assignee.workspace_memberships.filter(
            workspace_id=approval.workspace_id, role__in=("admin", "member")
        ).exists():
            return Response(
                {"error": "Assignee must be an eligible workspace member."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        approval.assigned_to = assignee
        approval.revision += 1
        approval.save(update_fields=["assigned_to", "revision"])
        self._audit(approval, "assign", str(assignee.pk))
        self._notify(
            approval, "Approval assigned", "An approval was assigned to you for review."
        )
        return Response(self._serialize(approval, include_audit=True))

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def revoke(self, request, pk=None):
        approval = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        self._can_act(approval)
        if (
            approval.status not in ("pending", "granted")
            or approval.effect.status == "verified"
            or approval.expires_at <= timezone.now()
        ):
            return Response(
                {
                    "error": "Only pending or granted, unconsumed approvals can be revoked."
                },
                status=status.HTTP_409_CONFLICT,
            )
        try:
            expected = int(request.data.get("expected_revision"))
        except (TypeError, ValueError):
            expected = -1
        if (
            expected != approval.revision
            or request.data.get("expected_digest") != approval.payload_digest
            or approval.payload_digest != approval.effect.payload_digest
            or _intent_digest(approval.effect) != approval.effect.payload_digest
        ):
            return Response(
                {"error": "Approval or intent digest is stale."},
                status=status.HTTP_409_CONFLICT,
            )
        approval.status = "revoked"
        approval.comment = str(request.data.get("comment", ""))[:4000]
        approval.revision += 1
        approval.save(update_fields=["status", "comment", "revision"])
        approval.effect.status = "proposed"
        approval.effect.save(update_fields=["status", "updated_at"])
        self._audit(approval, "revoke", approval.comment)
        self._notify(approval, "Approval revoked", "An approval request was revoked.")
        return Response(self._serialize(approval, include_audit=True))

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def comment(self, request, pk=None):
        approval = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        self._can_act(approval)
        try:
            expected = int(request.data.get("expected_revision"))
        except (TypeError, ValueError):
            expected = -1
        if approval.revision != expected:
            return Response(
                {"error": "Approval changed since it was opened."},
                status=status.HTTP_409_CONFLICT,
            )
        approval.comment = str(request.data.get("comment", ""))[:4000]
        approval.revision += 1
        approval.save(update_fields=["comment", "revision"])
        self._audit(approval, "comment", approval.comment)
        return Response(self._serialize(approval, include_audit=True))

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def bulk_approve(self, request):
        ids = request.data.get("approval_ids")
        revisions = request.data.get("expected_revisions")
        digests = request.data.get("expected_digests")
        if (
            not isinstance(ids, list)
            or not 1 < len(ids) <= 25
            or not isinstance(revisions, dict)
            or not isinstance(digests, dict)
        ):
            return Response(
                {
                    "error": "Provide 2–25 approval IDs with expected revisions and digests."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        approvals = list(
            self.get_queryset()
            .select_for_update()
            .filter(pk__in=ids)
            .select_related("effect", "workspace")
        )
        if len(approvals) != len(set(ids)):
            return Response(
                {"error": "One or more approvals are unavailable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        signatures = {
            (a.workspace_id, a.effect.integration_key, a.effect.method)
            for a in approvals
        }
        now = timezone.now()
        for a in approvals:
            self._can_act(a)
            try:
                expected_revision = int(revisions.get(str(a.id), -1))
            except (TypeError, ValueError):
                expected_revision = -1
            if (
                a.status != "pending"
                or a.expires_at <= now
                or a.effect.status != "proposed"
                or a.effect.execution_mode != "live"
                or a.effect.risk_level != "low"
                or a.effect.approval_scope != "single_intent"
                or a.payload_digest != a.effect.payload_digest
                or expected_revision != a.revision
                or digests.get(str(a.id)) != a.payload_digest
                or "*" in str(a.effect.canonical_payload)
                or _intent_digest(a.effect) != a.effect.payload_digest
            ):
                return Response(
                    {
                        "error": "Bulk approval failed independent validation; review each intent separately."
                    },
                    status=status.HTTP_409_CONFLICT,
                )
        if len(signatures) != 1:
            return Response(
                {
                    "error": "Bulk approval requires one workspace and homogeneous connector and method."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        for a in approvals:
            a.status = "granted"
            a.revision += 1
            a.save(update_fields=["status", "revision"])
            a.effect.status = "approved"
            a.effect.save(update_fields=["status", "updated_at"])
            self._audit(a, "bulk_approve")
            self._notify(
                a,
                "Approval granted",
                f"Your requested {a.effect.method} action was approved.",
            )
        return Response({"approved": [str(a.id) for a in approvals]})
