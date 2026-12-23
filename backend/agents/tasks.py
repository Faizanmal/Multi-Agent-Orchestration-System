import logging

from celery import shared_task
from django.utils import timezone

from .models import Task, TaskStatus

logger = logging.getLogger(__name__)


@shared_task(name="agents.dispatch_pending_tasks", ignore_result=True)
def dispatch_pending_agent_tasks() -> int:
    """Periodic durable round-robin scheduler for workspace task queues."""
    from .task_scheduling import dispatch_pending_tasks

    return dispatch_pending_tasks()


@shared_task(name="agents.execute_task", ignore_result=True)
def execute_agent_task(task_id: str) -> None:
    """Execute a queued task outside the request/response cycle."""
    try:
        task = Task.objects.select_related("session", "assigned_agent").get(pk=task_id)
    except Task.DoesNotExist:
        return

    # A user may cancel a job while it is waiting in the queue.
    if task.status != TaskStatus.IN_PROGRESS:
        return

    if not task.assigned_agent_id:
        task.status = TaskStatus.FAILED
        task.output_data = {"error": "Assign an agent before executing this task."}
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "output_data", "completed_at"])
        return

    try:
        # Keep Django URL imports and the durable dispatcher independent of
        # optional media dependencies; only execution workers need this stack.
        from .services.agent_coordinator import AgentCoordinator

        AgentCoordinator(task.session).execute_task(task)
    except Exception as exc:
        logger.exception("Background execution failed for task %s", task_id)
        Task.objects.filter(pk=task_id, status=TaskStatus.IN_PROGRESS).update(
            status=TaskStatus.FAILED,
            output_data={"error": str(exc)},
            completed_at=timezone.now(),
        )
