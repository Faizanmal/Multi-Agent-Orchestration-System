import json

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from authentication.models import Workspace, WorkspaceMembership
from orchestration_contracts.models import Artifact, RunEvent
from orchestration_contracts.provenance import (
    canonical_hash,
    capture_run_manifest,
    evaluate_replay_fidelity,
    scrub,
    verify_event_chain,
)
from workflow_builder.models import VisualWorkflow, WorkflowExecution


class RunProvenanceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username="prov", email="prov@example.org", password="fixture-pass"
        )
        self.other = User.objects.create_user(
            username="other-prov",
            email="other-prov@example.org",
            password="fixture-pass",
        )
        self.workspace = Workspace.objects.create(name="Provenance workspace")
        self.other_workspace = Workspace.objects.create(name="Other workspace")
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )
        WorkspaceMembership.objects.create(
            workspace=self.other_workspace, user=self.other, role="admin"
        )
        self.workflow = VisualWorkflow.objects.create(
            name="Fixture workflow", user=self.user
        )
        self.run = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            status="completed",
            input_data={"request": "synthetic", "api_key": "should-not-persist"},
            output_data={
                "_execution_log": [
                    {
                        "provider": "live-provider",
                        "model": "model-v1",
                        "result": {"email": "customer@example.org"},
                    }
                ]
            },
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_capture_hash_stability_redaction_and_dependency_fidelity(self):
        manifest = capture_run_manifest(self.run)
        self.assertEqual(manifest.integrity_hash, canonical_hash(manifest.manifest))
        self.assertEqual(manifest.manifest["input"]["value"]["api_key"], "[REDACTED]")
        self.assertEqual(
            manifest.manifest["dependencies"][0]["availability"],
            "unsupported_live_dependency",
        )
        self.assertNotIn("customer@example.org", json.dumps(manifest.manifest))
        self.assertEqual(capture_run_manifest(self.run).pk, manifest.pk)
        with self.assertRaises(ValidationError):
            manifest.delete()

    def test_event_chain_hash_and_immutable_event(self):
        event = RunEvent.objects.create(
            workspace=self.workspace,
            run=self.run,
            sequence=1,
            event_type="step",
            payload={"api_key": "not-stored"},
        )
        self.assertEqual(event.payload["api_key"], "[REDACTED]")
        self.assertEqual(event.previous_hash, "")
        self.assertEqual(len(event.integrity_hash), 64)
        self.assertTrue(verify_event_chain([event]))
        with self.assertRaises(ValidationError):
            event.delete()

    def test_inspector_resumes_with_typed_event_ids_and_authoritative_health(self):
        from orchestration_contracts.run_events import append_run_event

        events = [
            append_run_event(self.run, "step.completed", {"node_id": f"node-{i}"})
            for i in range(3)
        ]
        response = self.client.get(
            f"/workflow-builder/api/executions/{self.run.pk}/inspector/?after=1&page_size=1"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["events"][0]["id"], str(events[1].pk))
        self.assertEqual(response.data["events"][0]["sequence"], 2)
        self.assertEqual(response.data["next_sequence"], 2)
        self.assertTrue(response.data["has_more"])
        self.assertEqual(response.data["health"]["correlation_id"], str(self.run.pk))
        self.assertEqual(response.data["health"]["last_event_sequence"], 3)

    def test_manifest_and_evidence_are_workspace_scoped_and_scrubbed(self):
        Artifact.objects.create(
            workspace=self.workspace,
            run=self.run,
            kind="source",
            checksum_sha256="a" * 64,
        )
        manifest_response = self.client.get(
            f"/workflow-builder/api/executions/{self.run.pk}/manifest/"
        )
        self.assertEqual(manifest_response.status_code, 200)
        self.assertTrue(manifest_response.data["hash_valid"])
        self.assertTrue(
            manifest_response.data["manifest"]["artifacts"][0][
                "provenance_url"
            ].endswith("/inspector/")
        )
        evidence = self.client.get(
            f"/workflow-builder/api/executions/{self.run.pk}/evidence/"
        )
        self.assertEqual(evidence.status_code, 200)
        self.assertNotIn("should-not-persist", json.dumps(evidence.data))
        foreign_workflow = VisualWorkflow.objects.create(
            name="Foreign", user=self.other
        )
        foreign_run = WorkflowExecution.objects.create(
            workflow=foreign_workflow, workspace=self.other_workspace
        )
        self.assertEqual(
            self.client.get(
                f"/workflow-builder/api/executions/{foreign_run.pk}/manifest/"
            ).status_code,
            404,
        )

    def test_scrubber_handles_pii_and_credentials(self):
        clean = scrub(
            {
                "authorization": "Bearer abc",
                "name": "A",
                "note": "contact me at a@example.org",
            }
        )
        self.assertEqual(clean["authorization"], "[REDACTED]")
        self.assertNotIn("a@example.org", json.dumps(clean))

    def test_replay_preflight_marks_missing_expired_and_incompatible_inputs(self):
        manifest = {
            "manifest_schema": 1,
            "dependencies": [
                {"id": "live", "availability": "unsupported_live_dependency"},
                {"id": "fixture", "availability": "fixture"},
            ],
        }
        result = evaluate_replay_fidelity(
            manifest,
            {
                "fixture": {
                    "allowlisted": True,
                    "consented": True,
                    "expires_at": "2000-01-01T00:00:00+00:00",
                }
            },
        )
        self.assertEqual(
            result["dependencies"][0]["status"], "unsupported_live_dependency"
        )
        self.assertEqual(result["dependencies"][1]["status"], "expired_fixture")
        self.assertFalse(result["writes"])
        self.assertEqual(
            evaluate_replay_fidelity(manifest, current_schema=2)["status"],
            "incompatible_schema",
        )
