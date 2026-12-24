"""Durable run event sequencing and workspace scoped notifications.

The database is the event source of truth. Channel layer delivery is only a
best-effort wakeup; clients resume from the REST cursor after every reconnect.
"""

from __future__ import annotations

import logging

from django.db import transaction

logger = logging.getLogger(__name__)


def append_run_event(run, event_type: str, payload: dict | None = None):
    """Append a sanitized, monotonically sequenced event under the run lock."""
    from workflow_builder.models import WorkflowExecution

    from .models import RunEvent

    with transaction.atomic():
        locked = WorkflowExecution.objects.select_for_update().get(pk=run.pk)
        sequence = (
            RunEvent.objects.filter(run=locked)
            .order_by("-sequence")
            .values_list("sequence", flat=True)
            .first()
            or 0
        ) + 1
        event = RunEvent.objects.create(
            workspace_id=locked.workspace_id,
            run=locked,
            sequence=sequence,
            event_type=event_type[:64],
            payload=payload or {},
        )
        event_id = str(event.pk)
        workspace_id, run_id = str(locked.workspace_id), str(locked.pk)

        def wake_subscribers():
            try:
                from asgiref.sync import async_to_sync
                from channels.layers import get_channel_layer

                layer = get_channel_layer()
                if layer:
                    async_to_sync(layer.group_send)(
                        f"run_{workspace_id}_{run_id}",
                        {
                            "type": "run.event",
                            "event_id": event_id,
                            "sequence": sequence,
                        },
                    )
            except Exception as exc:  # notification loss must not lose durable event
                logger.warning(
                    "run_event_wakeup_failed run=%s error=%s",
                    run_id,
                    type(exc).__name__,
                )

            if event_type in {
                "run.started",
                "run.awaiting_approval",
                "run.completed",
                "run.failed",
                "run.cancelled",
            }:
                try:
                    from public_api.webhook_service import emit_workspace_event

                    emit_workspace_event(
                        workspace_id,
                        "run.status",
                        run_id,
                        event_type.removeprefix("run."),
                    )
                except (
                    Exception
                ) as exc:  # webhook enqueue is isolated from durable run history
                    logger.warning(
                        "run_webhook_enqueue_failed run=%s error=%s",
                        run_id,
                        type(exc).__name__,
                    )

        transaction.on_commit(wake_subscribers)
        return event
