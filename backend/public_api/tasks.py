import logging

from celery import shared_task
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from workflow_builder.models import WorkflowExecution

logger = logging.getLogger(__name__)


def dispatch_run_now(run_id: str) -> bool:
    from .models import RunDispatchOutbox

    outbox = RunDispatchOutbox.objects.filter(
        run_id=run_id, completed_at__isnull=True
    ).first()
    if not outbox:
        return False
    outbox.attempts += 1
    outbox.last_dispatched_at = timezone.now()
    outbox.save(update_fields=["attempts", "last_dispatched_at"])
    try:
        execute_public_workflow_run.delay(str(run_id))
        return True
    except Exception as exc:
        outbox.last_error_code = type(exc).__name__[:64]
        outbox.save(update_fields=["last_error_code"])
        logger.warning(
            "public_api_run_dispatch_failed run_id=%s error_type=%s",
            run_id,
            type(exc).__name__,
        )
        return False


@shared_task(name="public_api.dispatch_pending_runs", ignore_result=True)
def dispatch_pending_public_runs() -> int:
    """Resend unacknowledged queued run intents after broker/process interruption."""
    from datetime import timedelta

    from .models import RunDispatchOutbox

    cutoff = timezone.now() - timedelta(seconds=20)
    rows = (
        RunDispatchOutbox.objects.filter(
            completed_at__isnull=True, run__status="queued"
        )
        .filter(Q(last_dispatched_at__isnull=True) | Q(last_dispatched_at__lt=cutoff))
        .order_by("created_at")
        .values_list("run_id", flat=True)[:100]
    )
    sent = 0
    for run_id in rows:
        sent += int(dispatch_run_now(str(run_id)))
    return sent


@shared_task(name="public_api.execute_workflow_run", ignore_result=True)
def execute_public_workflow_run(run_id: str) -> None:
    """Execute a durable queued run from its immutable published snapshot."""
    with transaction.atomic():
        run = (
            WorkflowExecution.objects.select_for_update()
            .select_related("workflow_version", "workflow")
            .filter(pk=run_id, status="queued")
            .first()
        )
        if not run:
            return
        if (
            not run.workflow_version_id
            or run.workflow_version.workflow_id != run.workflow_id
        ):
            run.status = "failed"
            run.error_category = "policy"
            run.error_message = "Immutable workflow version is unavailable."
            run.completed_at = timezone.now()
            run.save(
                update_fields=[
                    "status",
                    "error_category",
                    "error_message",
                    "completed_at",
                ]
            )
            from billing.usage import release_run

            release_run(run.workspace_id, run.pk)
            from orchestration_contracts.run_events import append_run_event

            append_run_event(
                run, "run.failed", {"status": "failed", "error_category": "policy"}
            )
            from .models import RunDispatchOutbox

            RunDispatchOutbox.objects.filter(run_id=run.pk).update(
                completed_at=timezone.now(), last_error_code="immutable_version_missing"
            )
            return
        run.status = "running"
        run.started_at = timezone.now()
        run.save(update_fields=["status", "started_at"])

    from orchestration_contracts.run_events import append_run_event

    append_run_event(run, "run.started", {"status": "running", "source": "public_api"})
    try:
        from agents.services.workflow_executor import VisualWorkflowExecutor
        from orchestration_contracts.models import StepAttempt
        from orchestration_contracts.provenance import scrub
        from workflow_builder.serializers import WorkflowExecutionSerializer

        def persist_step(entry):
            safe = WorkflowExecutionSerializer._sanitize(entry)
            append_run_event(run, "step." + str(entry.get("status", "unknown")), safe)
            StepAttempt.objects.create(
                workspace_id=run.workspace_id,
                run=run,
                node_id=str(entry.get("node_id", "unknown")),
                attempt_number=1,
                status={
                    "success": "completed",
                    "failed": "failed",
                    "skipped": "failed",
                }.get(entry.get("status"), str(entry.get("status", "unknown"))),
                error_message=(
                    str(safe.get("error", "")) if isinstance(safe, dict) else ""
                ),
                started_at=None,
                finished_at=timezone.now(),
            )

        executor = VisualWorkflowExecutor(
            {
                "nodes": run.workflow_version.nodes_snapshot,
                "edges": run.workflow_version.edges_snapshot,
            },
            context={"input_data": run.input_data or {}, "run_id": str(run.pk)},
            user=run.workflow.user,
            cancel_check=lambda: WorkflowExecution.objects.filter(
                pk=run.pk, status="cancelled"
            ).exists(),
            event_callback=persist_step,
        )
        from billing.context import billing_scope

        with billing_scope(run.workspace_id, run.pk):
            result = executor.execute()

        run.refresh_from_db()
        if run.status == "cancelled":
            return
        run.status = (
            result.get("status")
            if result.get("status") in ("completed", "cancelled", "awaiting_approval")
            else "failed"
        )
        run.completed_at = None if run.status == "awaiting_approval" else timezone.now()
        run.duration_ms = (
            int((run.completed_at - run.started_at).total_seconds() * 1000)
            if run.completed_at and run.started_at
            else None
        )
        run.output_data = scrub(
            {
                **(result.get("context") or {}),
                "_execution_log": result.get("log", []),
                "_paused_node_id": result.get("paused_node_id"),
                "_skipped_nodes": result.get("skipped_nodes", []),
            }
        )
        failures = [
            item for item in result.get("log", []) if item.get("status") == "failed"
        ]
        run.error_message = (
            scrub(
                "; ".join(
                    f"{item.get('node_id', 'Step')}: {item.get('error', 'failed')}"
                    for item in failures[:3]
                )
            )
            if run.status == "failed"
            else ""
        )
        if run.status == "failed":
            text = run.error_message.lower()
            run.error_category = (
                "policy"
                if any(
                    word in text
                    for word in ("permission", "unauthorized", "policy", "forbidden")
                )
                else (
                    "transient"
                    if any(
                        word in text for word in ("timeout", "connection", "rate limit")
                    )
                    else "unknown"
                )
            )
        run.save()
        append_run_event(
            run,
            "run." + run.status,
            {
                "status": run.status,
                "duration_ms": run.duration_ms,
                "error_category": run.error_category or None,
            },
        )
        if run.status in ("completed", "failed", "cancelled"):
            from orchestration_contracts.provenance import capture_run_manifest

            capture_run_manifest(run)
    except Exception as exc:  # don't expose raw provider exceptions in API status
        logger.exception(
            "public_api_run_failed run_id=%s exception_type=%s",
            run_id,
            type(exc).__name__,
        )
        run.status = "failed"
        run.completed_at = timezone.now()
        run.error_category = "unknown"
        run.error_message = (
            "Workflow execution failed. Inspect authorized run evidence."
        )
        run.save(
            update_fields=["status", "completed_at", "error_category", "error_message"]
        )
        append_run_event(
            run, "run.failed", {"status": "failed", "error_category": "unknown"}
        )
    finally:
        from billing.usage import release_run

        release_run(run.workspace_id, run.pk)
        from .models import RunDispatchOutbox

        RunDispatchOutbox.objects.filter(run_id=run.pk).update(
            completed_at=timezone.now()
        )
