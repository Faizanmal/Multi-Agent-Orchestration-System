import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(
    name="orchestration_contracts.execute_replay_job",
    ignore_result=True,
    soft_time_limit=150,
    time_limit=180,
)
def execute_replay_job_task(job_id: str) -> None:
    from .models import ReplayJob
    from .replay_jobs import execute_replay_job

    try:
        execute_replay_job(job_id)
    except ReplayJob.DoesNotExist:
        logger.warning("Replay job %s disappeared before worker execution", job_id)
    except Exception:
        logger.exception("Replay job worker failed for %s", job_id)
        ReplayJob.objects.filter(pk=job_id, status__in=("queued", "running")).update(
            status="failed",
            error="Replay worker failed unexpectedly.",
        )
