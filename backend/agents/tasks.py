import logging

from celery import shared_task
from django.utils import timezone

from .models import Task, TaskStatus
from .services.agent_coordinator import AgentCoordinator

logger = logging.getLogger(__name__)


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
        AgentCoordinator(task.session).execute_task(task)
    except Exception as exc:
        logger.exception("Background execution failed for task %s", task_id)
        Task.objects.filter(pk=task_id, status=TaskStatus.IN_PROGRESS).update(
            status=TaskStatus.FAILED,
            output_data={"error": str(exc)},
            completed_at=timezone.now(),
        )
