"""Resolve one quarantined task after an authorized effect-ledger review."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from agents.models import Task, TaskStatus
from authentication.audit_stream import append_event
from authentication.models import WorkspaceMembership


class Command(BaseCommand):
    help = "Resolve a quarantined task as no_effect or effect_completed with evidence and audit trail."

    def add_arguments(self, parser):
        parser.add_argument("task_id")
        parser.add_argument("--operator-email", required=True)
        parser.add_argument(
            "--evidence-ref",
            required=True,
            help="ticket, ledger query, or incident record; no secrets",
        )
        parser.add_argument(
            "--resolution", required=True, choices=("no_effect", "effect_completed")
        )

    def handle(self, *args, **options):
        evidence = options["evidence_ref"].strip()
        if not evidence or len(evidence) > 500:
            raise CommandError(
                "--evidence-ref must be a non-empty reference of at most 500 characters"
            )
        User = get_user_model()
        try:
            operator = User.objects.get(email__iexact=options["operator_email"].strip())
        except User.DoesNotExist as exc:
            raise CommandError("Operator account not found") from exc

        with transaction.atomic():
            try:
                task = (
                    Task.objects.select_for_update()
                    .select_related("session")
                    .get(pk=options["task_id"])
                )
            except (Task.DoesNotExist, ValueError) as exc:
                raise CommandError("Task not found") from exc
            workspace_id = getattr(task.session, "workspace_id", None)
            authorized = operator.is_superuser or (
                workspace_id
                and WorkspaceMembership.objects.filter(
                    workspace_id=workspace_id, user=operator, role="admin"
                ).exists()
            )
            if not authorized:
                raise CommandError("Operator must be a workspace admin for this task")
            if (
                task.status != TaskStatus.FAILED
                or not task.effect_reconciliation_required
            ):
                raise CommandError("Task is not quarantined for effect reconciliation")

            resolution = options["resolution"]
            task.effect_reconciliation_required = False
            if resolution == "effect_completed":
                task.status = TaskStatus.COMPLETED
                task.completed_at = task.completed_at or timezone.now()
            else:
                # Keep failed; explicit user retry remains a separate decision.
                task.status = TaskStatus.FAILED
            output = task.output_data if isinstance(task.output_data, dict) else {}
            task.output_data = {
                **output,
                "reconciliation_required": False,
                "effect_reconciliation": {
                    "resolution": resolution,
                    "evidence_ref": evidence,
                    "operator_id": str(operator.pk),
                    "resolved_at": timezone.now().isoformat(),
                },
            }
            task.save(
                update_fields=[
                    "status",
                    "effect_reconciliation_required",
                    "completed_at",
                    "output_data",
                ]
            )
            append_event(
                event_type="task.effect_reconciled",
                action="stale_task_resolved",
                user=operator,
                workspace_id=workspace_id,
                target_type="agent_task",
                target_id=task.pk,
                metadata={"resolution": resolution, "evidence_ref": evidence},
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"resolved task={task.pk} as {resolution}; evidence={evidence}"
            )
        )
