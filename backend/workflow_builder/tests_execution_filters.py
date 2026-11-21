from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from workflow_builder.models import VisualWorkflow, WorkflowExecution

User = get_user_model()


class WorkflowExecutionFilterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="runs@example.com",
            password="fixture-password-not-secret",
            username="runs_user",
        )
        self.other = User.objects.create_user(
            email="other-runs@example.com",
            password="fixture-password-not-secret",
            username="other_runs",
        )
        self.wf = VisualWorkflow.objects.create(
            name="Filter WF",
            user=self.user,
            nodes=[],
            edges=[],
        )
        self.other_wf = VisualWorkflow.objects.create(
            name="Other WF",
            user=self.other,
            nodes=[],
            edges=[],
        )
        self.running = WorkflowExecution.objects.create(
            workflow=self.wf, status="running"
        )
        self.queued = WorkflowExecution.objects.create(
            workflow=self.wf, status="queued"
        )
        WorkflowExecution.objects.create(workflow=self.other_wf, status="running")

    def test_status_and_approval_filters(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(
            "/workflow-builder/api/executions/", {"status": "running"}
        )
        self.assertEqual(res.status_code, 200)
        payload = res.data
        results = payload["results"] if isinstance(payload, dict) and "results" in payload else payload
        ids = {str(row["id"]) for row in results}
        self.assertIn(str(self.running.id), ids)
        self.assertNotIn(str(self.queued.id), ids)

        approval = self.client.get(
            "/workflow-builder/api/executions/", {"approval_required": "true"}
        )
        self.assertEqual(approval.status_code, 200)
        approval_payload = approval.data
        approval_results = (
            approval_payload["results"]
            if isinstance(approval_payload, dict) and "results" in approval_payload
            else approval_payload
        )
        approval_ids = {str(row["id"]) for row in approval_results}
        self.assertIn(str(self.queued.id), approval_ids)
        self.assertNotIn(str(self.running.id), approval_ids)

    def test_cannot_list_foreign_executions(self):
        self.client.force_authenticate(self.user)
        res = self.client.get("/workflow-builder/api/executions/")
        self.assertEqual(res.status_code, 200)
        payload = res.data
        results = payload["results"] if isinstance(payload, dict) and "results" in payload else payload
        for row in results:
            self.assertNotEqual(str(row.get("workflow")), str(self.other_wf.id))
