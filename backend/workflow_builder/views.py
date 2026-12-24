import logging
import uuid
from datetime import datetime

from django.db import models, transaction
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response


class DraftConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Draft revision conflict; reload before saving."
    default_code = "draft_conflict"


from .models import VisualWorkflow, WorkflowExecution, WorkflowTemplate, WorkflowVersion
from .serializers import (
    VisualWorkflowSerializer,
    WorkflowExecutionSerializer,
    WorkflowTemplateSerializer,
    WorkflowVersionSerializer,
)

logger = logging.getLogger(__name__)


class WorkflowTemplateViewSet(viewsets.ModelViewSet):
    """ViewSet for workflow templates"""

    queryset = WorkflowTemplate.objects.all()
    serializer_class = WorkflowTemplateSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        """Filter public templates or user's own templates"""
        if self.request.user.is_staff:
            return WorkflowTemplate.objects.all()
        return WorkflowTemplate.objects.filter(
            models.Q(is_public=True) | models.Q(created_by=self.request.user)
        )

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["post"])
    def use_template(self, request, pk=None):
        """Create a workflow from a template"""
        template = self.get_object()

        # Create workflow from template
        workflow = VisualWorkflow.objects.create(
            name=f"{template.name} (Copy)",
            description=template.description,
            user=request.user,
            template=template,
            nodes=template.workflow_definition.get("nodes", []),
            edges=template.workflow_definition.get("edges", []),
            variables=template.workflow_definition.get("variables", {}),
            settings=template.workflow_definition.get("settings", {}),
        )

        # Increment usage count
        template.usage_count += 1
        template.save()

        serializer = VisualWorkflowSerializer(workflow)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def rate(self, request, pk=None):
        """Rate a template"""
        template = self.get_object()
        rating = request.data.get("rating")

        if not rating or not (1 <= rating <= 5):
            return Response(
                {"error": "Rating must be between 1 and 5"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Simple average rating update
        current_total = template.rating * template.usage_count
        new_total = current_total + rating
        template.rating = new_total / (template.usage_count + 1)
        template.save()

        return Response({"rating": template.rating})

    @action(detail=True, methods=["post"])
    def execute(self, request, pk=None):
        """Execute a template's workflow_definition via VisualWorkflowExecutor."""
        from agents.services.workflow_executor import (
            VisualWorkflowExecutor,
            WorkflowExecutionError,
        )

        template = self.get_object()
        from authentication.models import WorkspaceMembership
        from billing.usage import QuotaExceeded, admit_usage, release_run

        workspace_id = request.headers.get("X-Workspace-ID")
        memberships = WorkspaceMembership.objects.filter(
            user=request.user, role__in=("admin", "member")
        )
        if not workspace_id:
            candidate_ids = list(memberships.values_list("workspace_id", flat=True)[:2])
            workspace_id = candidate_ids[0] if len(candidate_ids) == 1 else None
        if (
            not workspace_id
            or not memberships.filter(workspace_id=workspace_id).exists()
        ):
            return Response(
                {"error": "Select an authorized workspace before starting a run."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        from orchestration_contracts.product_control import feature_enabled

        if not feature_enabled("durable_run_engine", workspace_id):
            return Response(
                {"error": "New workflow runs are paused for this workspace."},
                status=503,
            )
        idempotency_key = request.headers.get("Idempotency-Key", "")
        if not idempotency_key or len(idempotency_key) > 200:
            return Response(
                {"error": "A unique Idempotency-Key header is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        run_id = uuid.uuid4()
        try:
            admission = admit_usage(
                workspace_id,
                "runs",
                event_key=f"template-run:{idempotency_key}",
                run_id=run_id,
                source="template_execution",
            )
        except QuotaExceeded as exc:
            return Response(
                {
                    "error": "Usage limit reached",
                    "metric": exc.metric,
                    "used": exc.used,
                    "limit": exc.limit,
                },
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )
        if admission.duplicate:
            return Response(
                {"error": "This run request was already admitted."},
                status=status.HTTP_409_CONFLICT,
            )
        definition = template.workflow_definition or {}
        input_data = request.data.get("input_data") or request.data.get("trigger") or {}
        if not isinstance(input_data, dict):
            input_data = {"trigger": input_data}

        # Ensure ReactFlow-shaped nodes/edges
        nodes = definition.get("nodes") or []
        edges = definition.get("edges") or []
        if not nodes and definition.get("workflow_definition"):
            nested = definition["workflow_definition"]
            nodes = nested.get("nodes", [])
            edges = nested.get("edges", [])

        try:
            executor = VisualWorkflowExecutor(
                {"nodes": nodes, "edges": edges},
                context={"input_data": input_data, "template_id": str(template.id)},
                user=request.user,
            )
            from billing.context import billing_scope

            with billing_scope(workspace_id, run_id):
                result = executor.execute()
        except WorkflowExecutionError as e:
            release_run(workspace_id, run_id)
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:  # noqa: BLE001
            release_run(workspace_id, run_id)
            return Response(
                {"error": f"Execution failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        template.usage_count += 1
        template.save(update_fields=["usage_count"])
        release_run(workspace_id, run_id)

        return Response(
            {
                "status": result.get("status"),
                "result": result,
                "template_id": str(template.id),
            }
        )


class VisualWorkflowViewSet(viewsets.ModelViewSet):
    """ViewSet for visual workflows"""

    queryset = VisualWorkflow.objects.all()
    serializer_class = VisualWorkflowSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        """Filter by user"""
        return VisualWorkflow.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        self._require_editor()
        workflow = serializer.save(user=self.request.user)
        from orchestration_contracts.product_control import record_product_event

        workspace_id = (
            self.request.headers.get("X-Workspace-ID")
            or self.request.user.workspace_memberships.values_list(
                "workspace_id", flat=True
            ).first()
        )
        if workspace_id:
            record_product_event(
                workspace_id=workspace_id,
                event_type="workflow_created",
                event_key=f"workflow_created:{workflow.pk}",
                actor=self.request.user,
                properties={"workflow_id": str(workflow.pk)},
            )

    def perform_update(self, serializer):
        self._require_editor()
        expected = self.request.data.get("expected_revision")
        with transaction.atomic():
            instance = VisualWorkflow.objects.select_for_update().get(
                pk=serializer.instance.pk, user=self.request.user
            )
            try:
                matches = (
                    expected is not None and int(expected) == instance.draft_revision
                )
            except (TypeError, ValueError):
                matches = False
            if not matches:
                raise DraftConflict()
            serializer.instance = instance
            serializer.save(draft_revision=instance.draft_revision + 1)

    def perform_destroy(self, instance):
        self._require_editor()
        instance.delete()

    def _require_editor(self):
        if getattr(self.request.user, "role", "") == "viewer" or not getattr(
            self.request.user, "is_active", False
        ):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Editor access is required.")

    @action(detail=True, methods=["post"])
    def validate(self, request, pk=None):
        from .validation import validate_definition

        workflow = self.get_object()
        errors = validate_definition(
            workflow.nodes, workflow.edges, request.user, workflow.settings
        )
        return Response({"valid": not errors, "errors": errors})

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def publish(self, request, pk=None):
        self._require_editor()
        from orchestration_contracts.release_gates import (
            release_gate_decision,
            snapshot_for_workflow,
            snapshot_hash,
        )

        from .validation import validate_definition

        workflow = (
            VisualWorkflow.objects.select_for_update()
            .filter(user=request.user)
            .filter(pk=pk)
            .first()
        )
        if not workflow:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            expected_revision = int(request.data.get("expected_revision", -1))
        except (TypeError, ValueError):
            expected_revision = -1
        if expected_revision != workflow.draft_revision:
            from authentication.audit_stream import append_event

            origin_workspace_id = request.user.workspace_memberships.values_list(
                "workspace_id", flat=True
            ).first()
            append_event(
                event_type="workflow.publish_blocked",
                action="workflow_publish_blocked",
                user=request.user,
                workspace_id=origin_workspace_id,
                outcome="blocked",
                severity="warning",
                target_type="workflow",
                target_id=workflow.pk,
                metadata={
                    "reason": "stale_draft_revision",
                    "expected_revision": expected_revision,
                    "current_revision": workflow.draft_revision,
                },
            )
            return Response(
                {
                    "error": "Draft changed since evaluation. Save and evaluate the current revision before publishing.",
                    "current_revision": workflow.draft_revision,
                },
                status=status.HTTP_409_CONFLICT,
            )
        errors = validate_definition(
            workflow.nodes, workflow.edges, request.user, workflow.settings
        )
        if errors:
            return Response(
                {"valid": False, "errors": errors}, status=status.HTTP_400_BAD_REQUEST
            )
        snapshot = snapshot_for_workflow(workflow)
        digest = snapshot_hash(snapshot)
        workspace_id = request.data.get("workspace_id") or request.headers.get(
            "X-Workspace-ID"
        )
        from authentication.models import WorkspaceMembership

        membership = (
            WorkspaceMembership.objects.select_for_update()
            .filter(
                user=request.user,
                workspace_id=workspace_id,
                role__in=("admin", "member"),
            )
            .first()
        )
        if not membership:
            from authentication.audit_stream import append_event

            origin_workspace_id = request.user.workspace_memberships.values_list(
                "workspace_id", flat=True
            ).first()
            append_event(
                event_type="security.cross_tenant_idor",
                action="workflow_publish_denied",
                user=request.user,
                workspace_id=origin_workspace_id,
                outcome="denied",
                severity="high",
                target_type="workflow",
                target_id=pk,
                metadata={
                    "reason": "workspace_membership_required",
                    "requested_workspace_id": workspace_id,
                },
            )
            return Response(
                {"error": "Select an authorized workspace before publishing."},
                status=status.HTTP_403_FORBIDDEN,
            )
        from orchestration_contracts.product_control import feature_enabled

        if not feature_enabled("policy_gates", membership.workspace_id):
            return Response(
                {
                    "error": "Publishing is paused while workspace policy gates are disabled."
                },
                status=503,
            )
        gate_result = release_gate_decision(workflow, membership.workspace, digest)
        if not gate_result["allowed"]:
            from authentication.audit_stream import append_event

            append_event(
                event_type="workflow.publish_blocked",
                action="workflow_publish_blocked",
                user=request.user,
                workspace_id=membership.workspace_id,
                outcome="blocked",
                severity="high",
                target_type="workflow",
                target_id=workflow.pk,
                correlation_id=digest,
                metadata={
                    "revision": workflow.draft_revision,
                    "gate_reasons": gate_result.get("reasons", []),
                },
            )
            return Response(
                {"error": "Release gate blocked publish.", "release_gate": gate_result},
                status=status.HTTP_409_CONFLICT,
            )
        version = workflow.version_history.filter(
            nodes_snapshot=snapshot["nodes"],
            edges_snapshot=snapshot["edges"],
            variables_snapshot=snapshot["variables"],
            settings_snapshot=snapshot["settings"],
        ).first()
        if not version:
            number = (
                workflow.version_history.order_by("-version_number")
                .values_list("version_number", flat=True)
                .first()
                or 0
            ) + 1
            version = WorkflowVersion.objects.create(
                workflow=workflow,
                version_number=number,
                nodes_snapshot=snapshot["nodes"],
                edges_snapshot=snapshot["edges"],
                variables_snapshot=snapshot["variables"],
                settings_snapshot=snapshot["settings"],
                change_description=request.data.get("change_description", "Published"),
                created_by=request.user,
            )
        workflow.version = version.version_number
        workflow.published_version = version
        workflow.status = "active"
        workflow.save(
            update_fields=["version", "published_version", "status", "updated_at"]
        )
        from authentication.audit_stream import append_event

        append_event(
            event_type="workflow.published",
            action="workflow_published",
            user=request.user,
            workspace_id=membership.workspace_id,
            target_type="workflow",
            target_id=workflow.pk,
            correlation_id=digest,
            metadata={
                "version_id": str(version.pk),
                "revision": workflow.draft_revision,
                "snapshot_hash": digest,
            },
        )
        from orchestration_contracts.product_control import record_product_event

        record_product_event(
            workspace_id=membership.workspace_id,
            event_type="published_safe_version",
            event_key=f"published_safe_version:{version.pk}",
            actor=request.user,
            properties={"workflow_id": str(workflow.pk), "version_id": str(version.pk)},
        )
        return Response(
            {**WorkflowVersionSerializer(version).data, "release_gate": gate_result},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def preview(self, request, pk=None):
        """Execute a test preview while rejecting integration nodes (the executor has no write sandbox)."""
        workflow = self.get_object()
        version_id = request.data.get("version_id")
        version = (
            workflow.version_history.filter(pk=version_id).first()
            if version_id
            else None
        )
        nodes = version.nodes_snapshot if version else workflow.nodes
        edges = version.edges_snapshot if version else workflow.edges
        if any((n.get("data") or {}).get("nodeType") == "integration" for n in nodes):
            return Response(
                {
                    "error": "Preview blocks integration nodes because this engine has no write-blocked tool gateway."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        memberships = request.user.workspace_memberships.filter(
            role__in=("admin", "member")
        )
        selected_workspace = request.headers.get("X-Workspace-ID") or request.data.get(
            "workspace_id"
        )
        if selected_workspace:
            membership = memberships.filter(workspace_id=selected_workspace).first()
        else:
            candidates = list(memberships[:2])
            membership = candidates[0] if len(candidates) == 1 else None
        if not membership:
            return Response(
                {
                    "error": "Select an authorized workspace before previewing this workflow."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        from orchestration_contracts.product_control import feature_enabled

        if not feature_enabled("durable_run_engine", membership.workspace_id):
            return Response(
                {"error": "New durable runs are paused for this workspace."}, status=503
            )
        from agents.services.workflow_executor import VisualWorkflowExecutor

        definition = {"nodes": nodes, "edges": edges}
        result = VisualWorkflowExecutor(
            definition,
            context={
                "input_data": request.data.get("input_data", {}),
                "settings": workflow.settings,
                "_preview_mode": True,
            },
            user=request.user,
        ).execute()
        return Response(result)

    @action(detail=True, methods=["post"])
    def execute(self, request, pk=None):
        """Execute a workflow"""
        self._require_editor()
        from agents.services.workflow_executor import VisualWorkflowExecutor

        workflow = self.get_object()
        requested_version_id = request.data.get("version_id")
        run_version = (
            workflow.version_history.filter(pk=requested_version_id).first()
            if requested_version_id
            else workflow.published_version
        )
        if not run_version:
            return Response(
                {"error": "Publish a valid immutable version before running."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        workflow_definition = {
            "nodes": run_version.nodes_snapshot,
            "edges": run_version.edges_snapshot,
        }
        input_data = request.data.get("input_data", {})

        memberships = request.user.workspace_memberships.filter(
            role__in=("admin", "member")
        )
        selected_workspace = request.headers.get("X-Workspace-ID")
        if selected_workspace:
            membership = memberships.filter(workspace_id=selected_workspace).first()
        else:
            candidates = list(memberships[:2])
            membership = candidates[0] if len(candidates) == 1 else None
        if not membership:
            return Response(
                {"error": "Select a workspace before starting this run."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from billing.usage import QuotaExceeded, admit_usage
        from orchestration_contracts.provenance import scrub as scrub_provenance

        run_id = uuid.uuid4()
        idempotency_key = request.headers.get("Idempotency-Key", "")
        if not idempotency_key or len(idempotency_key) > 200:
            return Response(
                {"error": "A unique Idempotency-Key header is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            with transaction.atomic():
                admission = admit_usage(
                    membership.workspace_id,
                    "runs",
                    event_key=f"run:{idempotency_key}",
                    run_id=run_id,
                    source="workflow_builder",
                )
                if admission.duplicate:
                    previous = WorkflowExecution.objects.filter(
                        pk=admission.run_id, workspace=membership.workspace
                    ).first()
                    if previous:
                        return Response(WorkflowExecutionSerializer(previous).data)
                    return Response(
                        {"error": "This idempotency key is already in progress."},
                        status=status.HTTP_409_CONFLICT,
                    )
                execution = WorkflowExecution.objects.create(
                    id=run_id,
                    workflow=workflow,
                    workspace=membership.workspace,
                    workflow_version=run_version,
                    input_data=scrub_provenance(input_data),
                    status="queued",
                )
        except QuotaExceeded as exc:
            return Response(
                {
                    "error": "Usage limit reached",
                    "metric": exc.metric,
                    "used": exc.used,
                    "limit": exc.limit,
                },
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )

        # Update workflow metadata
        workflow.execution_count += 1
        workflow.last_executed = timezone.now()
        workflow.save()

        try:
            # Execute workflow using the visual workflow executor
            execution.status = "running"
            execution.started_at = timezone.now()
            execution.save()
            from orchestration_contracts.run_events import append_run_event

            append_run_event(execution, "run.started", {"status": "running"})
            logger.info(
                "run_started correlation_id=%s workspace_id=%s",
                execution.pk,
                execution.workspace_id,
            )

            # Capture a scrubbed, immutable evidence manifest after final output is durable.
            if execution.status in ("completed", "failed", "cancelled"):
                try:
                    from orchestration_contracts.provenance import capture_run_manifest

                    capture_run_manifest(execution)
                except Exception:
                    logger.exception(
                        "Run provenance capture failed for run %s", execution.pk
                    )

            # Build workflow definition from visual workflow
            # Initial context for execution
            context = {"input_data": input_data, "run_id": str(execution.pk)}

            from orchestration_contracts.models import StepAttempt

            def persist_step_event(entry):
                if not membership:
                    return
                safe_entry = WorkflowExecutionSerializer._sanitize(entry)
                append_run_event(
                    execution, "step." + str(entry.get("status", "unknown")), safe_entry
                )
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
                StepAttempt.objects.create(
                    workspace=membership.workspace,
                    run=execution,
                    node_id=str(entry.get("node_id", "unknown")),
                    attempt_number=1,
                    status={
                        "success": "completed",
                        "failed": "failed",
                        "skipped": "failed",
                    }.get(entry.get("status"), str(entry.get("status", "unknown"))),
                    error_message=WorkflowExecutionSerializer._sanitize(
                        entry.get("error", "")
                    )
                    or "",
                    started_at=started,
                    finished_at=finished,
                )

            executor = VisualWorkflowExecutor(
                workflow_definition=workflow_definition,
                context=context,
                user=request.user,
                cancel_check=lambda: WorkflowExecution.objects.filter(
                    pk=execution.pk, status="cancelled"
                ).exists(),
                event_callback=persist_step_event,
            )

            from billing.context import billing_scope

            with billing_scope(membership.workspace_id, execution.pk):
                result = executor.execute()

            execution.status = (
                result.get("status")
                if result.get("status")
                in ("completed", "cancelled", "awaiting_approval")
                else "failed"
            )
            execution.completed_at = (
                None if execution.status == "awaiting_approval" else timezone.now()
            )
            execution.duration_ms = (
                int(
                    (
                        (execution.completed_at or timezone.now())
                        - execution.started_at
                    ).total_seconds()
                    * 1000
                )
                if execution.started_at
                else None
            )
            execution.output_data = {
                **result.get("context", {}),
                "_execution_log": result.get("log", []),
                "_paused_node_id": result.get("paused_node_id"),
                "_skipped_nodes": result.get("skipped_nodes", []),
            }
            execution.output_data = scrub_provenance(execution.output_data)
            failed_steps = [
                entry
                for entry in result.get("log", [])
                if entry.get("status") == "failed"
            ]
            execution.error_message = (
                "; ".join(
                    f"{entry.get('node_id', 'Step')}: {entry.get('error', 'failed')}"
                    for entry in failed_steps[:3]
                )
                if execution.status == "failed"
                else ""
            )
            execution.error_message = scrub_provenance(execution.error_message)
            if execution.status == "failed":
                error_text = execution.error_message.lower()
                execution.error_category = (
                    "policy"
                    if any(
                        word in error_text
                        for word in (
                            "permission",
                            "unauthorized",
                            "policy",
                            "forbidden",
                        )
                    )
                    else (
                        "transient"
                        if any(
                            word in error_text
                            for word in (
                                "timeout",
                                "temporarily",
                                "connection",
                                "rate limit",
                            )
                        )
                        else "unknown"
                    )
                )
                execution.risk_level = (
                    "high" if execution.error_category == "policy" else "medium"
                )
                execution.stop_reason = (
                    execution.error_message
                    or "Execution failed without a detailed reason."
                )

            # Record analytics-friendly execution metrics when possible
            try:
                from agents.models import Agent, PerformanceMetric

                duration_ms = 0.0
                if execution.started_at and execution.completed_at:
                    duration_ms = (
                        execution.completed_at - execution.started_at
                    ).total_seconds() * 1000
                agent = (
                    Agent.objects.filter(owner=request.user)
                    .order_by("-created_at")
                    .first()
                    if getattr(request.user, "is_authenticated", False)
                    else None
                )
                if agent:
                    PerformanceMetric.objects.create(
                        agent=agent,
                        metric_name="workflow_execution_ms",
                        metric_value=duration_ms,
                        metadata={
                            "workflow_id": str(workflow.id),
                            "execution_id": str(execution.id),
                            "status": execution.status,
                            "nodes_executed": result.get("nodes_executed", 0),
                        },
                    )
            except Exception:  # noqa: BLE001, S110
                pass
            execution.save()
            append_run_event(
                execution,
                "run." + execution.status,
                {
                    "status": execution.status,
                    "duration_ms": execution.duration_ms,
                    "error_category": execution.error_category or None,
                },
            )
            if execution.status == "completed":
                from orchestration_contracts.models import ProductEvent
                from orchestration_contracts.product_control import record_product_event

                first_completion = not ProductEvent.objects.filter(
                    workspace_id=execution.workspace_id, event_type="run_completed"
                ).exists()
                record_product_event(
                    workspace_id=execution.workspace_id,
                    event_type="run_completed",
                    event_key=f"run_completed:{execution.pk}",
                    actor=request.user,
                    properties={
                        "workflow_id": str(workflow.pk),
                        "run_id": str(execution.pk),
                        "status": execution.status,
                        "duration_ms": execution.duration_ms or 0,
                        "category": "first_run" if first_completion else "repeat_run",
                    },
                )
            logger.info(
                "run_finished correlation_id=%s workspace_id=%s status=%s duration_ms=%s",
                execution.pk,
                execution.workspace_id,
                execution.status,
                execution.duration_ms,
            )

            from billing.usage import release_run

            release_run(membership.workspace_id, run_id)

            serializer = WorkflowExecutionSerializer(execution)
            return Response(serializer.data, status=status.HTTP_200_OK)

        except Exception as e:  # noqa: BLE001
            execution.status = "failed"
            execution.completed_at = timezone.now()
            execution.duration_ms = (
                int(
                    (execution.completed_at - execution.started_at).total_seconds()
                    * 1000
                )
                if execution.started_at
                else None
            )
            execution.error_message = str(e)
            execution.save()
            try:
                from orchestration_contracts.run_events import append_run_event

                append_run_event(
                    execution,
                    "run.failed",
                    {"status": "failed", "error_type": type(e).__name__},
                )
                logger.exception(
                    "run_failed correlation_id=%s workspace_id=%s error_type=%s",
                    execution.pk,
                    execution.workspace_id,
                    type(e).__name__,
                )
            except Exception:
                logger.exception(
                    "run_failure_event_persist_failed correlation_id=%s", execution.pk
                )
            from billing.usage import release_run

            release_run(membership.workspace_id, run_id)

            return Response(
                {"error": f"Workflow execution failed: {e!s}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _convert_nodes_to_steps(self, nodes, edges):
        """Convert visual workflow nodes and edges to workflow steps"""
        steps = []

        # Create dependency map from edges
        dependency_map = {}
        for edge in edges:
            target = edge.get("target")
            source = edge.get("source")
            if target not in dependency_map:
                dependency_map[target] = []
            dependency_map[target].append(source)

        # Convert nodes to steps
        for node in nodes:
            data = node.get("data", {})
            node_type = data.get("nodeType") or node.get("type", "agent")
            step = {
                "id": node.get("id"),
                "type": self._map_node_type_to_step_type(node_type),
                "config": data,
                "dependencies": dependency_map.get(node.get("id"), []),
            }
            steps.append(step)

        return steps

    def _map_node_type_to_step_type(self, node_type):
        """Map visual node types to workflow engine step types"""
        mapping = {
            "agent": "agent_task",
            "condition": "conditional",
            "action": "agent_task",
            "trigger": "agent_task",
            "transform": "data_transform",
            "integration": "integration_call",
            "integration_call": "integration_call",
            "delay": "delay",
            "loop": "parallel",
        }
        return mapping.get(node_type, "agent_task")

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def create_version(self, request, pk=None):
        """Create a new version of the workflow"""
        self._require_editor()
        workflow = self.get_object()
        change_description = request.data.get("change_description", "")

        # Create version snapshot
        version = WorkflowVersion.objects.create(
            workflow=workflow,
            version_number=workflow.version + 1,
            nodes_snapshot=workflow.nodes,
            edges_snapshot=workflow.edges,
            variables_snapshot=workflow.variables,
            settings_snapshot=workflow.settings,
            change_description=change_description,
            created_by=request.user,
        )

        # Update workflow version
        workflow.version += 1
        workflow.save()

        serializer = WorkflowVersionSerializer(version)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def restore_version(self, request, pk=None):
        """Restore workflow to a previous version"""
        self._require_editor()
        workflow = self.get_object()
        version_number = request.data.get("version_number")

        if not version_number:
            return Response(
                {"error": "version_number is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            version = WorkflowVersion.objects.get(
                workflow=workflow, version_number=version_number
            )
        except WorkflowVersion.DoesNotExist:
            return Response(
                {"error": "Version not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Create new version with current state before restoring
        WorkflowVersion.objects.create(
            workflow=workflow,
            version_number=workflow.version + 1,
            nodes_snapshot=workflow.nodes,
            edges_snapshot=workflow.edges,
            variables_snapshot=workflow.variables,
            settings_snapshot=workflow.settings,
            change_description=f"Restored from version {version_number}",
            created_by=request.user,
        )

        # Restore workflow state
        workflow.nodes = version.nodes_snapshot
        workflow.edges = version.edges_snapshot
        workflow.variables = version.variables_snapshot
        workflow.settings = version.settings_snapshot
        workflow.version += 1
        workflow.save()

        serializer = self.get_serializer(workflow)
        return Response(serializer.data)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        """Get version history"""
        workflow = self.get_object()
        versions = workflow.version_history.all()
        serializer = WorkflowVersionSerializer(versions, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        """Duplicate a workflow"""
        self._require_editor()
        workflow = self.get_object()

        new_workflow = VisualWorkflow.objects.create(
            name=f"{workflow.name} (Copy)",
            description=workflow.description,
            user=request.user,
            nodes=workflow.nodes,
            edges=workflow.edges,
            variables=workflow.variables,
            settings=workflow.settings,
            status="draft",
        )

        serializer = self.get_serializer(new_workflow)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def save_as_template(self, request, pk=None):
        """Save workflow as a template"""
        self._require_editor()
        workflow = self.get_object()

        template_data = {
            "name": request.data.get("name", workflow.name),
            "description": request.data.get("description", workflow.description),
            "category": request.data.get("category", "custom"),
            "is_public": request.data.get("is_public", False),
            "workflow_definition": {
                "nodes": workflow.nodes,
                "edges": workflow.edges,
                "variables": workflow.variables,
                "settings": workflow.settings,
            },
        }

        template = WorkflowTemplate.objects.create(
            **template_data, created_by=request.user
        )

        serializer = WorkflowTemplateSerializer(template)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class WorkflowExecutionViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for workflow executions (read-only)"""

    queryset = WorkflowExecution.objects.all()
    serializer_class = WorkflowExecutionSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        """Filter by user's workflows + optional query filters (server-side)."""
        qs = WorkflowExecution.objects.filter(
            workflow__user=self.request.user
        ).select_related("workflow")

        status_param = self.request.query_params.get("status")
        if status_param:
            if status_param == "failed_policy":
                qs = qs.filter(status="failed", error_category="policy")
            elif status_param == "failed_transient":
                qs = qs.filter(status="failed", error_category="transient")
            else:
                qs = qs.filter(status=status_param)

        workflow_id = self.request.query_params.get("workflow")
        if workflow_id:
            qs = qs.filter(workflow_id=workflow_id)

        initiator = self.request.query_params.get("initiator")
        if initiator:
            # Initiator is the workflow owner today; keep param for IA filters.
            qs = qs.filter(workflow__user_id=initiator)

        created_after = self.request.query_params.get("created_after")
        if created_after:
            qs = qs.filter(created_at__gte=created_after)

        created_before = self.request.query_params.get("created_before")
        if created_before:
            qs = qs.filter(created_at__lte=created_before)

        approval_required = self.request.query_params.get("approval_required")
        if approval_required in ("1", "true", "True"):
            from orchestration_contracts.models import Approval

            pending_run_ids = Approval.objects.filter(
                status="pending", effect__run__workflow__user=self.request.user
            ).values_list("effect__run_id", flat=True)
            qs = qs.filter(
                models.Q(status="awaiting_approval") | models.Q(pk__in=pending_run_ids)
            )

        risk = self.request.query_params.get("risk")
        if risk:
            qs = qs.filter(risk_level=risk)

        return qs.order_by("-created_at")

    @action(detail=True, methods=["get"])
    def inspector(self, request, pk=None):
        execution = self.get_object()
        from orchestration_contracts.models import (
            Approval,
            Artifact,
            EffectIntent,
        )

        try:
            page_size = min(
                max(int(request.query_params.get("page_size", 100)), 1), 500
            )
            after = max(int(request.query_params.get("after", 0)), 0)
            timeline_offset = max(
                int(request.query_params.get("timeline_offset", 0)), 0
            )
        except (TypeError, ValueError):
            return Response(
                {"error": "Pagination values must be integers."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        event_qs = execution.run_events.order_by("sequence")
        first_sequence = event_qs.values_list("sequence", flat=True).first()
        cursor_reset = bool(first_sequence and after and after < first_sequence - 1)
        latest_event = event_qs.last()
        observed_at = timezone.now()
        started_for_health = execution.started_at
        elapsed_ms = (
            int(
                (
                    (execution.completed_at or observed_at) - started_for_health
                ).total_seconds()
                * 1000
            )
            if started_for_health
            else None
        )
        queue_wait_ms = int(
            ((started_for_health or observed_at) - execution.created_at).total_seconds()
            * 1000
        )
        events = list(
            event_qs.filter(sequence__gt=(0 if cursor_reset else after))[:page_size]
        )
        attempts = list(
            execution.step_attempts.order_by("created_at", "node_id", "attempt_number")[
                timeline_offset : timeline_offset + page_size
            ]
        )
        approvals = (
            Approval.objects.filter(effect__run=execution)
            .select_related("effect")
            .order_by("created_at")
        )
        effects = EffectIntent.objects.filter(run=execution).order_by("created_at")
        artifacts = Artifact.objects.filter(run=execution).order_by("created_at")
        timeline = []
        node_labels = {}
        if execution.workflow_version_id:
            node_labels = {
                str(n.get("id")): (n.get("data") or {}).get("label", n.get("id"))
                for n in execution.workflow_version.nodes_snapshot
                if isinstance(n, dict)
            }
        for attempt in attempts:
            timeline.append(
                {
                    "id": str(attempt.id),
                    "node_id": attempt.node_id,
                    "step_name": node_labels.get(attempt.node_id, attempt.node_id),
                    "attempt": attempt.attempt_number,
                    "status": attempt.status,
                    "started_at": attempt.started_at,
                    "ended_at": attempt.finished_at,
                    "latency_ms": (
                        int(
                            (attempt.finished_at - attempt.started_at).total_seconds()
                            * 1000
                        )
                        if attempt.started_at and attempt.finished_at
                        else None
                    ),
                    "error_category": "unknown" if attempt.error_message else None,
                    "error": WorkflowExecutionSerializer._sanitize(
                        attempt.error_message
                    ),
                }
            )
        if not timeline:
            log = (execution.output_data or {}).get("_execution_log", [])
            for i, row in enumerate(
                log[timeline_offset : timeline_offset + page_size],
                start=timeline_offset,
            ):
                node_id = str(row.get("node_id", ""))
                timeline.append(
                    {
                        "id": f"log-{i}",
                        "node_id": node_id,
                        "step_name": node_labels.get(node_id, node_id),
                        "attempt": 1,
                        "status": row.get("status"),
                        "started_at": None,
                        "ended_at": row.get("timestamp"),
                        "latency_ms": None,
                        "provider": row.get("provider"),
                        "model": row.get("model"),
                        "token_usage": WorkflowExecutionSerializer._sanitize(
                            row.get("token_usage")
                        ),
                        "cost": WorkflowExecutionSerializer._sanitize(row.get("cost")),
                        "evidence_refs": WorkflowExecutionSerializer._sanitize(
                            row.get("evidence_refs", [])
                        ),
                        "output": WorkflowExecutionSerializer._sanitize(
                            row.get("result")
                        ),
                        "error": WorkflowExecutionSerializer._sanitize(
                            row.get("error")
                        ),
                    }
                )
        stopped = (
            execution.stop_reason
            or execution.error_message
            or (
                {
                    "queued": "Run is queued.",
                    "running": "Run is still executing.",
                    "awaiting_approval": "Run is waiting for approval.",
                    "stalled": "Run stopped making progress.",
                    "completed": "Run completed successfully.",
                    "cancelled": "Run was cancelled.",
                }.get(execution.status, "Run failed.")
            )
        )
        next_step = {
            "queued": "Wait for a worker to start the run.",
            "running": "Monitor the active step.",
            "awaiting_approval": "Review the pending approval.",
            "stalled": "Inspect the last event and recover the worker.",
            "failed": "Review the error category before retrying.",
            "cancelled": "Clone the run if you need to continue.",
            "completed": "Review the outputs and artifacts.",
        }.get(execution.status, "Review the run trace.")
        display_status = execution.status
        if execution.status == "failed":
            display_status = (
                "failed_policy"
                if execution.error_category == "policy"
                else (
                    "failed_transient"
                    if execution.error_category == "transient"
                    else "failed"
                )
            )
        run_payload = WorkflowExecutionSerializer(execution).data
        run_payload["display_status"] = display_status
        approved_actions = [
            {
                "id": str(e.id),
                "integration": e.integration_key,
                "method": e.method,
                "digest": e.payload_digest,
                "status": e.status,
            }
            for e in effects
            if e.status in ("approved", "executing", "verified")
        ]
        executed_actions = [
            {
                "id": str(e.id),
                "integration": e.integration_key,
                "method": e.method,
                "digest": e.payload_digest,
                "status": e.status,
                "receipt": WorkflowExecutionSerializer._sanitize(e.provider_receipt),
            }
            for e in effects
            if e.status in ("executing", "verified", "failed", "reconcile_needed")
        ]
        return Response(
            {
                "run": run_payload,
                "why_stopped": WorkflowExecutionSerializer._sanitize(stopped),
                "what_next": next_step,
                "timeline": timeline,
                "timeline_next_offset": timeline_offset + len(timeline),
                "timeline_has_more": len(timeline) == page_size,
                "events": [
                    {
                        "id": str(e.pk),
                        "sequence": e.sequence,
                        "type": e.event_type,
                        "payload": WorkflowExecutionSerializer._sanitize(e.payload),
                        "created_at": e.created_at,
                    }
                    for e in events
                ],
                "next_sequence": events[-1].sequence if events else after,
                "has_more": len(events) == page_size,
                "cursor_reset": cursor_reset,
                "event_snapshot_status": execution.status,
                "event_snapshot_updated_at": execution.completed_at
                or execution.started_at
                or execution.created_at,
                "health": {
                    "correlation_id": str(execution.pk),
                    "status": execution.status,
                    "duration_ms": elapsed_ms,
                    "queue_wait_ms": max(queue_wait_ms, 0),
                    "last_event_id": str(latest_event.pk) if latest_event else None,
                    "last_event_sequence": latest_event.sequence if latest_event else 0,
                    "event_freshness_ms": (
                        max(
                            int(
                                (observed_at - latest_event.created_at).total_seconds()
                                * 1000
                            ),
                            0,
                        )
                        if latest_event
                        else None
                    ),
                    "observed_at": observed_at,
                    "cost_evidence": (
                        "unavailable"
                        if not (execution.output_data or {}).get("_execution_log")
                        else "inspect step records; estimates are not charged totals"
                    ),
                },
                "approvals": [
                    {
                        "id": str(a.id),
                        "status": a.status,
                        "effect_id": str(a.effect_id),
                        "payload_digest": a.payload_digest,
                        "expires_at": a.expires_at,
                    }
                    for a in approvals
                ],
                "artifacts": [
                    {
                        "id": str(a.id),
                        "kind": a.kind,
                        "content_type": a.content_type,
                        "checksum_sha256": a.checksum_sha256,
                        "metadata": WorkflowExecutionSerializer._sanitize(a.metadata),
                    }
                    for a in artifacts
                ],
                "approved_actions": WorkflowExecutionSerializer._sanitize(
                    execution.approved_actions
                )
                or approved_actions,
                "executed_actions": WorkflowExecutionSerializer._sanitize(
                    execution.executed_actions
                )
                or executed_actions,
                "retry_available": False,
                "retry_reason": "Step retry requires an idempotency-aware worker, which this execution path does not provide.",
            }
        )

    @action(detail=True, methods=["get"])
    def manifest(self, request, pk=None):
        execution = self.get_object()
        from orchestration_contracts.models import RunEvent
        from orchestration_contracts.provenance import (
            canonical_hash,
            capture_run_manifest,
            verify_event_chain,
        )

        manifest = capture_run_manifest(execution)
        event_rows = list(RunEvent.objects.filter(run=execution).order_by("sequence"))
        events = [
            {
                "sequence": e.sequence,
                "event_type": e.event_type,
                "previous_hash": e.previous_hash,
                "integrity_hash": e.integrity_hash,
            }
            for e in event_rows
        ]
        return Response(
            {
                "manifest": manifest.manifest,
                "integrity_hash": manifest.integrity_hash,
                "hash_valid": canonical_hash(manifest.manifest)
                == manifest.integrity_hash,
                "events": events,
                "event_chain_valid": verify_event_chain(event_rows),
                "provenance_url": request.build_absolute_uri(),
            }
        )

    @action(detail=True, methods=["post"])
    def compare_effects(self, request, pk=None):
        """Compare a verified baseline manifest with a verified replay proposal manifest."""
        from rest_framework import status

        from orchestration_contracts.effect_diff import compare_manifests
        from orchestration_contracts.models import ReplayJob
        from orchestration_contracts.provenance import (
            canonical_hash,
            capture_run_manifest,
        )

        baseline_run = self.get_object()
        from orchestration_contracts.product_control import feature_enabled

        if not feature_enabled("impact_diff", baseline_run.workspace_id):
            return Response(
                {
                    "error": "Impact comparison is temporarily disabled for this workspace."
                },
                status=503,
            )
        replay = ReplayJob.objects.filter(
            pk=request.data.get("candidate_replay_id"),
            workspace_id=baseline_run.workspace_id,
            source_run=baseline_run,
            status__in=("completed", "blocked"),
        ).first()
        if not replay:
            return Response(
                {"error": "Completed candidate replay is unavailable for this run."},
                status=status.HTTP_404_NOT_FOUND,
            )
        baseline = capture_run_manifest(baseline_run)
        if (
            canonical_hash(baseline.manifest) != baseline.integrity_hash
            or canonical_hash(replay.result_manifest) != replay.result_manifest_hash
        ):
            return Response(
                {
                    "error": "A replay or baseline manifest failed integrity verification."
                },
                status=status.HTTP_409_CONFLICT,
            )
        from orchestration_contracts.product_control import record_product_event

        record_product_event(
            workspace_id=baseline_run.workspace_id,
            event_type="diff_viewed",
            event_key=f"diff_viewed:{baseline_run.pk}:{replay.pk}",
            actor=request.user,
            properties={
                "workflow_id": str(baseline_run.workflow_id),
                "run_id": str(baseline_run.pk),
            },
        )
        candidate = {
            "manifest_schema": baseline.schema_version,
            "proposed_effects": replay.result_manifest.get("proposed_effects", []),
            "replay_manifest_hash": replay.result_manifest_hash,
        }
        diff = compare_manifests(baseline.manifest, candidate)
        diff["baseline"] = {
            "run_id": str(baseline_run.pk),
            "manifest_hash": baseline.integrity_hash,
            "source": f"/workflow-builder/api/executions/{baseline_run.pk}/manifest/",
        }
        diff["candidate"] = {
            "replay_id": str(replay.pk),
            "manifest_hash": replay.result_manifest_hash,
            "source": f"/workflow-builder/api/replays/{replay.pk}/",
        }
        for item in diff.get("effects", []):
            item["step_url"] = (
                f"/workflow-builder/api/executions/{baseline_run.pk}/inspector/"
            )
            item["artifact_url"] = (
                f"/workflow-builder/api/executions/{baseline_run.pk}/evidence/"
            )
        diff["executed_effects"] = replay.result_manifest.get("executed_effects", [])
        diff["actual_external_writes_executed"] = replay.result_manifest.get(
            "external_writes_executed", False
        )
        diff["output_difference"] = {
            "baseline_hash": baseline.manifest.get("execution", {}).get("output_hash"),
            "candidate_hash": replay.result_manifest.get("candidate_output_hash"),
        }
        elapsed = lambda started, finished: (
            (finished - started).total_seconds() if started and finished else None
        )
        baseline_elapsed = elapsed(baseline_run.started_at, baseline_run.completed_at)
        candidate_elapsed = elapsed(replay.started_at, replay.completed_at)
        diff["elapsed_seconds"] = {
            "baseline": baseline_elapsed,
            "candidate": candidate_elapsed,
            "delta": (
                candidate_elapsed - baseline_elapsed
                if baseline_elapsed is not None and candidate_elapsed is not None
                else None
            ),
        }
        diff["token_cost_changes"] = {
            "status": "unknown",
            "reason": "provider tokens and spend are reported only when explicitly captured in sanitized step evidence",
        }
        diff["schema_difference"] = {
            "baseline": baseline.manifest.get("workflow", {})
            .get("snapshot", {})
            .get("schema_version"),
            "candidate": replay.workflow_version.schema_version,
        }
        diff["broken_contracts"] = {
            "status": "unknown",
            "reason": "no output contract assertions are recorded in both manifests",
        }
        return Response(diff)

    @action(detail=True, methods=["get"])
    def evidence(self, request, pk=None):
        execution = self.get_object()
        from orchestration_contracts.models import RunEvent
        from orchestration_contracts.provenance import (
            canonical_hash,
            capture_run_manifest,
            scrub,
            verify_event_chain,
        )

        manifest = capture_run_manifest(execution)
        events = [
            {
                "sequence": e.sequence,
                "type": e.event_type,
                "payload": scrub(e.payload),
                "previous_hash": e.previous_hash,
                "integrity_hash": e.integrity_hash,
            }
            for e in RunEvent.objects.filter(run=execution).order_by("sequence")
        ]
        bundle = {
            "bundle_schema": 1,
            "manifest": manifest.manifest,
            "manifest_hash": manifest.integrity_hash,
            "manifest_hash_valid": canonical_hash(manifest.manifest)
            == manifest.integrity_hash,
            "event_chain_valid": verify_event_chain(
                list(RunEvent.objects.filter(run=execution).order_by("sequence"))
            ),
            "events": events,
            "sample_data": {
                "synthetic": True,
                "note": "Bundle contains scrubbed run data; verify source artifact links under workspace authorization.",
            },
        }
        response = Response(bundle)
        response["Content-Disposition"] = (
            f'attachment; filename="run-{execution.pk}-evidence.json"'
        )
        return response

    @action(detail=True, methods=["get"])
    def replay_preflight(self, request, pk=None):
        execution = self.get_object()
        from orchestration_contracts.provenance import (
            capture_run_manifest,
            evaluate_replay_fidelity,
        )

        manifest = capture_run_manifest(execution)
        return Response(evaluate_replay_fidelity(manifest.manifest))

    @action(detail=True, methods=["get"])
    def trace(self, request, pk=None):
        execution = self.get_object()
        serializer = WorkflowExecutionSerializer(execution)
        response = Response(serializer.data)
        response["Content-Disposition"] = (
            f'attachment; filename="run-{execution.id}-trace.json"'
        )
        return response

    @action(detail=True, methods=["post"])
    def clone_workflow(self, request, pk=None):
        if getattr(request.user, "role", "") == "viewer":
            return Response(
                {"error": "Editor access is required to clone runs."},
                status=status.HTTP_403_FORBIDDEN,
            )
        execution = self.get_object()
        version = execution.workflow_version
        if not version:
            return Response(
                {"error": "This run has no immutable workflow version to clone."},
                status=status.HTTP_409_CONFLICT,
            )
        clone = VisualWorkflow.objects.create(
            name=f"{execution.workflow.name} (Run clone)",
            description=execution.workflow.description,
            user=request.user,
            nodes=version.nodes_snapshot,
            edges=version.edges_snapshot,
            variables=version.variables_snapshot,
            settings=version.settings_snapshot,
            status="draft",
        )
        return Response(
            VisualWorkflowSerializer(clone).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel a running execution"""
        if getattr(request.user, "role", "") == "viewer":
            return Response(
                {"error": "Editor access is required to cancel runs."},
                status=status.HTTP_403_FORBIDDEN,
            )
        execution = self.get_object()

        if execution.status not in ["queued", "running"]:
            return Response(
                {"error": "Execution cannot be cancelled"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        execution.status = "cancelled"
        execution.completed_at = timezone.now()
        execution.duration_ms = (
            int((execution.completed_at - execution.started_at).total_seconds() * 1000)
            if execution.started_at
            else None
        )
        execution.save()
        from orchestration_contracts.run_events import append_run_event

        append_run_event(
            execution,
            "run.cancelled",
            {"status": "cancelled", "duration_ms": execution.duration_ms},
        )

        return Response({"status": "cancelled"})
