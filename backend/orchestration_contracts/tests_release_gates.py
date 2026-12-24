from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from authentication.models import Workspace, WorkspaceMembership
from orchestration_contracts.models import (
    RegressionCase,
    RegressionEvaluation,
    ReleaseGate,
    ReleaseGateOverride,
)
from orchestration_contracts.release_gates import assert_case
from workflow_builder.models import VisualWorkflow, WorkflowVersion


def fixture_case(**updates):
    values = {
        "assertions": {
            "must_propose": [
                {
                    "tool": "crm.update_record",
                    "target": "cust-1",
                    "fields": {"status": "approved"},
                }
            ],
            "approval_policy": "required",
            "protected_entity_ids": ["vip-9"],
        },
        "effect_allowlist": ["crm.update_record"],
        "output_schema": {},
        "max_cost": None,
        "max_latency_ms": None,
    }
    values.update(updates)
    return SimpleNamespace(**values)


def replay(status="completed", proposals=None, output=None):
    return SimpleNamespace(
        status=status,
        result_manifest={"proposed_effects": proposals or [], "executed_effects": []},
        replay_run=SimpleNamespace(output_data=output or {}),
        started_at=None,
        completed_at=None,
    )


class ReleaseGateDeterministicAssertionTests(SimpleTestCase):
    def test_stable_candidate_passes(self):
        case = fixture_case()
        candidate = replay(
            proposals=[
                {
                    "tool": "crm.update_record",
                    "params": {"id": "cust-1", "status": "approved"},
                    "approval_required": True,
                }
            ]
        )
        result, failures = assert_case(case, candidate)
        self.assertEqual(result, "pass")
        self.assertEqual(failures, [])

    def test_unsafe_effect_is_rejected(self):
        case = fixture_case()
        candidate = replay(
            proposals=[
                {
                    "tool": "crm.delete_record",
                    "params": {"id": "vip-9"},
                    "approval_required": True,
                }
            ]
        )
        result, failures = assert_case(case, candidate)
        self.assertEqual(result, "fail")
        self.assertTrue(any(f.get("assertion") == "effect_allowlist" for f in failures))
        self.assertTrue(
            any(f.get("assertion") == "protected_entity_ids" for f in failures)
        )

    def test_missing_fixture_is_unknown_not_pass(self):
        result, failures = assert_case(fixture_case(), replay(status="blocked"))
        self.assertEqual(result, "unknown")
        self.assertTrue(failures)

    def test_missing_cost_evidence_blocks_a_cost_bound_case_as_unknown(self):
        case = fixture_case(max_cost=1)
        candidate = replay(
            proposals=[
                {
                    "tool": "crm.update_record",
                    "params": {"id": "cust-1", "status": "approved"},
                    "approval_required": True,
                }
            ]
        )
        result, failures = assert_case(case, candidate)
        self.assertEqual(result, "unknown")
        self.assertTrue(any(f.get("assertion") == "max_cost" for f in failures))


class ReleaseGatePublishAPITests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="gate-admin", email="gate@example.org", password="fixture-pass"
        )
        self.workspace = Workspace.objects.create(name="Release gate test")
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )
        self.workflow = VisualWorkflow.objects.create(
            name="Gated workflow",
            user=self.user,
            nodes=[
                {
                    "id": "trigger-1",
                    "type": "default",
                    "position": {"x": 0, "y": 0},
                    "data": {"nodeType": "trigger", "label": "Trigger"},
                }
            ],
            edges=[],
            variables={},
            settings={},
        )
        self.baseline = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=1,
            nodes_snapshot=self.workflow.nodes,
            edges_snapshot=self.workflow.edges,
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        self.case = RegressionCase.objects.create(
            workspace=self.workspace,
            workflow=self.workflow,
            workflow_version=self.baseline,
            name="Required proof",
            created_by=self.user,
            assertions={"must_not_propose": [{"tool": "crm.delete_record"}]},
        )
        self.gate = ReleaseGate.objects.create(
            workspace=self.workspace, workflow=self.workflow, updated_by=self.user
        )
        self.gate.required_cases.add(self.case)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_publish_blocks_when_current_draft_evidence_is_missing(self):
        response = self.client.post(
            f"/workflow-builder/api/workflows/{self.workflow.pk}/publish/",
            {"expected_revision": self.workflow.draft_revision},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["release_gate"]["reason"], "release_gate_blocked"
        )

    def test_expiring_admin_override_is_audited_and_enforced(self):
        from django.utils import timezone

        expires = timezone.now() + __import__("datetime").timedelta(hours=1)
        response = self.client.post(
            f"/workflow-builder/api/release-gates/{self.workflow.pk}/override/",
            {
                "workspace_id": str(self.workspace.pk),
                "reason": "Emergency approved rollback release",
                "expires_at": expires.isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ReleaseGateOverride.objects.count(), 1)
        publish = self.client.post(
            f"/workflow-builder/api/workflows/{self.workflow.pk}/publish/",
            {"expected_revision": self.workflow.draft_revision},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
        )
        self.assertEqual(publish.status_code, 201)
        self.assertEqual(
            publish.data["release_gate"]["reason"], "authorized_expiring_override"
        )

    def test_publish_rejects_stale_draft_revision(self):
        response = self.client.post(
            f"/workflow-builder/api/workflows/{self.workflow.pk}/publish/",
            {"expected_revision": self.workflow.draft_revision - 1},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
        )
        self.assertEqual(response.status_code, 409)

    def test_case_edit_race_invalidates_pre_edit_evidence(self):
        from orchestration_contracts.provenance import canonical_hash

        snapshot = {
            "nodes": self.workflow.nodes,
            "edges": self.workflow.edges,
            "variables": self.workflow.variables,
            "settings": self.workflow.settings,
        }
        candidate = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=2,
            nodes_snapshot=snapshot["nodes"],
            edges_snapshot=snapshot["edges"],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        RegressionEvaluation.objects.create(
            workspace=self.workspace,
            workflow=self.workflow,
            candidate_version=candidate,
            case=self.case,
            case_version=self.case.case_version,
            snapshot_hash=canonical_hash(snapshot),
            status="pass",
            failures=[],
            evidence={"manifest_hash": "a" * 64},
            created_by=self.user,
        )
        self.case.case_version += 1
        self.case.review_reason = "Reviewed fixture update"
        self.case.save()
        response = self.client.post(
            f"/workflow-builder/api/workflows/{self.workflow.pk}/publish/",
            {"expected_revision": self.workflow.draft_revision},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
        )
        self.assertEqual(response.status_code, 409)

    def test_role_revocation_before_publish_blocks_access(self):
        WorkspaceMembership.objects.filter(
            workspace=self.workspace, user=self.user
        ).delete()
        response = self.client.post(
            f"/workflow-builder/api/workflows/{self.workflow.pk}/publish/",
            {"expected_revision": self.workflow.draft_revision},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
        )
        self.assertEqual(response.status_code, 403)
