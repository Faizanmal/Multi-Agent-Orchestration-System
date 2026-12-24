"""Safely quarantine tasks that may have been interrupted after an effect."""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from agents.models import Task, TaskStatus


class Command(BaseCommand):
    help = (
        "Find stale in-progress tasks. Defaults to dry-run; --apply marks them "
        "failed and blocks retries pending effect-ledger reconciliation."
    )

    def add_arguments(self, parser):
        parser.add_argument("--older-than-minutes", type=int, default=30)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument(
            "--task-id", help="single task UUID to quarantine after manual inspection"
        )

    def handle(self, *args, **options):
        age = options["older_than_minutes"]
        if age < 1:
            raise CommandError("--older-than-minutes must be at least 1")
        cutoff = timezone.now() - timedelta(minutes=age)
        queryset = Task.objects.filter(
            status=TaskStatus.IN_PROGRESS,
            started_at__lt=cutoff,
            effect_reconciliation_required=False,
        ).order_by("started_at", "pk")

        if not options["apply"]:
            for task in queryset.only("pk", "started_at"):
                self.stdout.write(
                    f"would quarantine task={task.pk} started_at={task.started_at.isoformat()}"
                )
            self.stdout.write(f"dry-run matches={queryset.count()}; no records changed")
            return

        if not options["task_id"]:
            raise CommandError(
                "--apply requires --task-id after an operator has inspected the task and effect ledger"
            )
        queryset = queryset.filter(pk=options["task_id"])

        count = 0
        with transaction.atomic():
            # Re-evaluate under row locks so a task that completed during the
            # scan is not incorrectly transitioned into reconciliation.
            stale = queryset.select_for_update()
            for task in stale:
                task.status = TaskStatus.FAILED
                task.effect_reconciliation_required = True
                task.completed_at = timezone.now()
                task.output_data = {
                    **(task.output_data if isinstance(task.output_data, dict) else {}),
                    "error": "Worker stopped while task was in progress; external effect outcome is unknown.",
                    "reconciliation_required": True,
                }
                task.save(
                    update_fields=[
                        "status",
                        "effect_reconciliation_required",
                        "completed_at",
                        "output_data",
                    ]
                )
                count += 1
        if count != 1:
            raise CommandError(
                "The selected task is not currently stale and in progress; nothing was changed"
            )
        self.stdout.write(
            self.style.WARNING(
                f"quarantined={count}; no retries are permitted until an authorized operator resolves the effect outcome"
            )
        )
