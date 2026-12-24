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
            workflow=self.wf, status="awaiting_approval"
        )
        WorkflowExecution.objects.create(workflow=self.other_wf, status="running")

    def test_status_and_approval_filters(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(
            "/workflow-builder/api/executions/", {"status": "running"}
        )
        self.assertEqual(res.status_code, 200)
        payload = res.data
        results = (
            payload["results"]
            if isinstance(payload, dict) and "results" in payload
            else payload
        )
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
        results = (
            payload["results"]
            if isinstance(payload, dict) and "results" in payload
            else payload
        )
        for row in results:
            self.assertNotEqual(str(row.get("workflow")), str(self.other_wf.id))

    def test_preview_requires_an_authorized_workspace_before_feature_gate(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            f"/workflow-builder/api/workflows/{self.wf.pk}/preview/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("authorized workspace", response.data["error"])

    def test_foreign_run_inspector_and_trace_are_hidden(self):
        foreign = WorkflowExecution.objects.create(
            workflow=self.other_wf, status="failed"
        )
        self.client.force_authenticate(self.user)
        detail = self.client.get(
            f"/workflow-builder/api/executions/{foreign.id}/inspector/"
        )
        trace = self.client.get(f"/workflow-builder/api/executions/{foreign.id}/trace/")
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(trace.status_code, 404)

    def test_trace_redacts_secret_fields_and_email_addresses(self):
        run = WorkflowExecution.objects.create(
            workflow=self.wf,
            status="failed",
            input_data={
                "api_token": "top-secret",
                "message": "contact alice@example.com",
            },
        )
        self.client.force_authenticate(self.user)
        response = self.client.get(f"/workflow-builder/api/executions/{run.id}/trace/")
        self.assertEqual(response.status_code, 200)
        serialized = str(response.data)
        self.assertNotIn("top-secret", serialized)
        self.assertNotIn("alice@example.com", serialized)
