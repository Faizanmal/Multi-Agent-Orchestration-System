from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from agents.models import Agent, AgentType, Session, Task, TaskStatus
from agents.serializers import TaskSerializer
from authentication.models import Workspace


class StaleTaskReconciliationTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="stale-task-owner",
            email="stale-task@example.test",
            password="test-password",
        )
        workspace = Workspace.objects.create(name="stale-task-workspace")
        agent = Agent.objects.create(
            name="safe-agent", type=AgentType.REASONING, owner=user
        )
        session = Session.objects.create(
            name="stale-task-session", user=user, workspace=workspace
        )
        self.task = Task.objects.create(
            title="Interrupted task",
            description="Synthetic",
            task_type="test",
            assigned_agent=agent,
            created_by=user,
            session=session,
            status=TaskStatus.IN_PROGRESS,
            started_at=timezone.now() - timedelta(hours=2),
            output_data={"previous": "retained"},
        )
        self.user = user

    def test_command_dry_run_does_not_change_task(self):
        output = StringIO()
        call_command("reconcile_stale_tasks", "--older-than-minutes=30", stdout=output)
        self.task.refresh_from_db()
        self.assertIn("dry-run matches=1", output.getvalue())
        self.assertEqual(self.task.status, TaskStatus.IN_PROGRESS)
        self.assertFalse(self.task.effect_reconciliation_required)

    def test_apply_quarantines_without_automatic_retry(self):
        call_command(
            "reconcile_stale_tasks",
            "--older-than-minutes=30",
            "--apply",
            f"--task-id={self.task.pk}",
            stdout=StringIO(),
        )
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.FAILED)
        self.assertTrue(self.task.effect_reconciliation_required)
        self.assertTrue(self.task.output_data["reconciliation_required"])
        self.assertEqual(self.task.output_data["previous"], "retained")

    def test_apply_requires_explicit_single_task(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("reconcile_stale_tasks", "--apply", stdout=StringIO())
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.IN_PROGRESS)

    def test_admin_can_resolve_with_audited_evidence(self):
        from authentication.models import WorkspaceMembership

        WorkspaceMembership.objects.create(
            workspace=self.task.session.workspace, user=self.user, role="admin"
        )
        call_command(
            "reconcile_stale_tasks",
            "--apply",
            f"--task-id={self.task.pk}",
            stdout=StringIO(),
        )
        call_command(
            "resolve_stale_task",
            str(self.task.pk),
            "--operator-email=stale-task@example.test",
            "--evidence-ref=incident-123",
            "--resolution=no_effect",
            stdout=StringIO(),
        )
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, TaskStatus.FAILED)
        self.assertFalse(self.task.effect_reconciliation_required)
        self.assertEqual(
            self.task.output_data["effect_reconciliation"]["evidence_ref"],
            "incident-123",
        )

    def test_task_api_serializer_cannot_retry_or_clear_quarantine_flag(self):
        self.task.effect_reconciliation_required = True
        self.task.status = TaskStatus.FAILED
        self.task.save(update_fields=["effect_reconciliation_required", "status"])
        serializer = TaskSerializer(
            self.task,
            data={"status": "pending", "effect_reconciliation_required": False},
            partial=True,
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)
        clear_only = TaskSerializer(
            self.task,
            data={"effect_reconciliation_required": False},
            partial=True,
        )
        self.assertTrue(clear_only.is_valid(), clear_only.errors)
        self.assertNotIn("effect_reconciliation_required", serializer.validated_data)
        self.assertNotIn("effect_reconciliation_required", clear_only.validated_data)
