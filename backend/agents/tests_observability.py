from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from authentication.models import Workspace
from orchestration_contracts.run_events import append_run_event
from workflow_builder.models import VisualWorkflow, WorkflowExecution


class RunObservabilityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            username="ops-admin", email="ops@example.org", password="synthetic-pass"
        )
        self.member = User.objects.create_user(
            username="ops-member", email="member@example.org", password="synthetic-pass"
        )
        self.workspace = Workspace.objects.create(name="Synthetic ops workspace")
        self.workflow = VisualWorkflow.objects.create(
            name="Ops fixture", user=self.member
        )
        self.run = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            status="completed",
            input_data={"fixture": True},
            output_data={"result": "synthetic"},
            started_at=None,
            completed_at=None,
            duration_ms=3,
        )
        append_run_event(self.run, "run.completed", {"status": "completed"})

    def test_ops_endpoint_is_admin_only(self):
        client = APIClient()
        self.assertEqual(client.get("/health/operations/runs/").status_code, 401)
        client.force_authenticate(self.member)
        self.assertEqual(client.get("/health/operations/runs/").status_code, 403)

    def test_ops_metrics_are_measured_and_low_cardinality(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        response = client.get("/health/operations/runs/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["run_count"], 1)
        self.assertEqual(response.data["completion_integrity"]["observed_ratio"], 1.0)
        self.assertIsNone(response.data["targets"])
        self.assertNotIn("member@example.org", str(response.data))

    @override_settings(RUN_STUCK_AFTER_SECONDS=30)
    def test_configured_stuck_run_threshold_produces_actionable_alert(self):
        stale = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            status="running",
            started_at=timezone.now() - timedelta(minutes=2),
        )
        client = APIClient()
        client.force_authenticate(self.admin)
        response = client.get("/health/operations/runs/")
        self.assertEqual(response.status_code, 200)
        alert = response.data["stuck_run_alert"]
        self.assertTrue(alert["enabled"])
        self.assertEqual(alert["count"], 1)
        self.assertEqual(alert["runs"][0]["run_id"], str(stale.pk))
        self.assertGreaterEqual(alert["runs"][0]["last_update_age_ms"], 30_000)
