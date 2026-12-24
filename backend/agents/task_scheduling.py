"""Deterministic bounded workspace queue selection for background agent tasks."""

import hashlib

from django.db import transaction
from django.utils import timezone


def workspace_agent_queue(workspace_id: str) -> str:
    from django.conf import settings

    count = max(1, int(settings.AGENT_TASK_QUEUE_SHARDS))
    shard = (
        int.from_bytes(hashlib.sha256(str(workspace_id).encode()).digest()[:4], "big")
        % count
    )
    return f"agents_ws_{shard}"


def dispatch_pending_tasks(limit=16):
    """Claim at most one oldest pending task per workspace in round-robin order.

    The database cursor is authoritative. Celery beat calls this repeatedly, so
    broker downtime leaves tasks pending and eligible for a later dispatch.
    In-progress tasks are deliberately not reset automatically: a worker may
    have completed an external effect before dying.
    """
    from .models import AgentDispatchState, Task, TaskStatus, WorkspaceDispatchState
    from .tasks import execute_agent_task

    dispatched = 0
    for _ in range(max(1, int(limit))):
        task_id = workspace_id = None
        with transaction.atomic():
            cursor, _ = AgentDispatchState.objects.select_for_update().get_or_create(
                pk=1
            )
            pending_workspaces = list(
                Task.objects.filter(
                    status=TaskStatus.PENDING,
                    assigned_agent_id__isnull=False,
                    session__workspace_id__isnull=False,
                )
                .values_list("session__workspace_id", flat=True)
                .distinct()
            )
            if not pending_workspaces:
                break
            known = set(
                WorkspaceDispatchState.objects.filter(
                    workspace_id__in=pending_workspaces
                ).values_list("workspace_id", flat=True)
            )
            WorkspaceDispatchState.objects.bulk_create(
                [
                    WorkspaceDispatchState(workspace_id=wid)
                    for wid in pending_workspaces
                    if wid not in known
                ],
                ignore_conflicts=True,
            )
            state = (
                WorkspaceDispatchState.objects.select_for_update()
                .filter(workspace_id__in=pending_workspaces)
                .order_by("last_turn", "workspace_id")
                .first()
            )
            if state is None:
                break
            task = (
                Task.objects.select_for_update()
                .filter(
                    status=TaskStatus.PENDING,
                    assigned_agent_id__isnull=False,
                    session__workspace_id=state.workspace_id,
                )
                .order_by("created_at", "id")
                .first()
            )
            if task is None:
                continue
            task.status = TaskStatus.IN_PROGRESS
            task.started_at = timezone.now()
            task.completed_at = None
            task.actual_duration = None
            task.save(
                update_fields=[
                    "status",
                    "started_at",
                    "completed_at",
                    "actual_duration",
                ]
            )
            cursor.turn += 1
            cursor.save(update_fields=["turn", "updated_at"])
            state.last_turn = cursor.turn
            state.save(update_fields=["last_turn", "updated_at"])
            task_id, workspace_id = str(task.pk), str(state.workspace_id)
        try:
            execute_agent_task.apply_async(
                args=[task_id], queue=workspace_agent_queue(workspace_id)
            )
            dispatched += 1
        except Exception:
            # Keep it durable and eligible for the next beat tick.
            Task.objects.filter(pk=task_id, status=TaskStatus.IN_PROGRESS).update(
                status=TaskStatus.PENDING, started_at=None
            )
            break
    return dispatched
