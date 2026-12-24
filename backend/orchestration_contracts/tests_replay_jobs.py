import uuid
from datetime import timedelta
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from agents.services.workflow_executor import VisualWorkflowExecutor
from api_integrations.registry import IntegrationToolRegistry
from authentication.models import Workspace, WorkspaceMembership
from orchestration_contracts.domain import ExecutionMode
from orchestration_contracts.models import (
    PolicyVersion,
    ReplayJob,
    WorkspaceFeatureFlag,
)
from orchestration_contracts.policy import authorize_effect_execution
from orchestration_contracts.provenance import canonical_hash
from orchestration_contracts.replay_jobs import create_replay_job, execute_replay_job
from workflow_builder.models import VisualWorkflow, WorkflowExecution, WorkflowVersion


@override_settings(
    DOCUMENT_WORKFLOW_FERNET_KEYS=Fernet.generate_key().decode(),
    REPLAY_FIXTURE_TOOL_ALLOWLIST=["slack.read_inbox", "model.agent"],
)
class ReplayJobTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username="replay-owner", email="replay@example.org", password="fixture-pass"
        )
        self.workspace = Workspace.objects.create(name="Replay workspace")
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )
        PolicyVersion.objects.create(
            workspace=self.workspace,
            version=1,
            rules=[
                {
                    "id": "replay-fixture-tools",
                    "effect": "allow",
                    "providers": ["slack"],
                    "tools": ["slack.read_inbox", "slack.post_message"],
                    "resources": ["*"],
                    "fields": ["*"],
                    "max_risk": "critical",
                    "approver_roles": ["admin"],
                }
            ],
            constraints={},
            inherited_constraints={},
            status="active",
            change_reason="replay test policy",
            created_by=self.user,
        )
        self.workflow = VisualWorkflow.objects.create(
            name="Replay fixture workflow", user=self.user
        )
        self.baseline_version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=1,
            nodes_snapshot=[
                {"id": "trigger", "data": {"nodeType": "trigger"}},
                {
                    "id": "send",
                    "data": {
                        "nodeType": "integration",
                        "tool_name": "slack.post_message",
                        "params": {"channel": "C1", "text": "sample"},
                    },
                },
            ],
            edges_snapshot=[{"source": "trigger", "target": "send"}],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        self.candidate_version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=2,
            nodes_snapshot=self.baseline_version.nodes_snapshot,
            edges_snapshot=self.baseline_version.edges_snapshot,
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        self.source = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            workflow_version=self.baseline_version,
            input_data={"record": "synthetic"},
            status="completed",
        )

    def _run(self, **kwargs):
        return create_replay_job(
            user=self.user,
            workspace=self.workspace,
            source_run=self.source,
            candidate_version=self.candidate_version,
            idempotency_key=kwargs.pop("idempotency_key", str(uuid.uuid4())),
            **kwargs,
        )

    def test_write_tool_is_proposed_and_zero_adapter_calls(self):
        with patch.object(
            IntegrationToolRegistry,
            "execute",
            side_effect=AssertionError("live registry must not execute"),
        ) as adapter:
            job, created = self._run()
        self.assertTrue(created)
        self.assertEqual(job.status, "completed")
        self.assertEqual(
            job.result_manifest["proposed_effects"][0]["tool"], "slack.post_message"
        )
        self.assertEqual(job.result_manifest["executed_effects"], [])
        self.assertFalse(job.result_manifest["external_writes_executed"])
        self.assertEqual(job.result_manifest_hash, canonical_hash(job.result_manifest))
        adapter.assert_not_called()
        self.assertEqual(job.replay_run.execution_mode, "replay")
        self.assertNotEqual(job.replay_run.pk, self.source.pk)

    def test_replay_kill_switch_cancels_inflight_job_safely(self):
        job, _ = self._run(execute=False)
        WorkspaceFeatureFlag.objects.create(
            key="replay",
            enabled=False,
            workspace_allowlist=[],
            changed_by=self.user,
            change_reason="safety pause",
        )
        completed = execute_replay_job(job.pk)
        self.assertEqual(completed.status, "cancelled")
        self.assertFalse(completed.result_manifest["external_writes_executed"])

    def test_missing_read_fixture_blocks_and_never_uses_live_adapter(self):
        version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=3,
            nodes_snapshot=[
                {"id": "trigger", "data": {"nodeType": "trigger"}},
                {
                    "id": "read",
                    "data": {
                        "nodeType": "integration",
                        "tool_name": "slack.read_inbox",
                        "params": {},
                    },
                },
            ],
            edges_snapshot=[{"source": "trigger", "target": "read"}],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        with patch.object(
            IntegrationToolRegistry,
            "execute",
            side_effect=AssertionError("live registry must not execute"),
        ) as adapter:
            job, _ = create_replay_job(
                user=self.user,
                workspace=self.workspace,
                source_run=self.source,
                candidate_version=version,
                idempotency_key="missing-fixture",
            )
        self.assertEqual(job.status, "blocked")
        self.assertFalse(job.result_manifest["external_writes_executed"])
        adapter.assert_not_called()

    def test_authorized_read_fixture_is_encrypted_and_input_hashes_match(self):
        version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=4,
            nodes_snapshot=[
                {"id": "trigger", "data": {"nodeType": "trigger"}},
                {
                    "id": "read",
                    "data": {
                        "nodeType": "integration",
                        "tool_name": "slack.read_inbox",
                        "params": {},
                    },
                },
            ],
            edges_snapshot=[{"source": "trigger", "target": "read"}],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        fixtures = {
            "read": {
                "tool_name": "slack.read_inbox",
                "response": {"messages": []},
                "allowlisted": True,
                "consented": True,
                "fidelity": "synthetic_fixture",
            }
        }
        job, _ = create_replay_job(
            user=self.user,
            workspace=self.workspace,
            source_run=self.source,
            candidate_version=version,
            idempotency_key="with-fixture",
            fixtures=fixtures,
        )
        job.refresh_from_db()
        self.assertNotIn(b"messages", bytes(job.encrypted_fixtures))
        self.assertTrue(job.result_manifest["input_hashes_match"])
        self.assertEqual(job.status, "completed")
        ReplayJob.objects.filter(pk=job.pk).update(
            fixture_expires_at=timezone.now() - timedelta(seconds=1)
        )
        job.refresh_from_db()
        from orchestration_contracts.replay_gateway import replay_tool_result

        expired = replay_tool_result(job, "slack.read_inbox", {}, "read")
        self.assertEqual(expired["status"], "error")

    def test_client_cannot_self_allowlist_fixture_tool(self):
        version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=7,
            nodes_snapshot=[{"id": "trigger", "data": {"nodeType": "trigger"}}],
            edges_snapshot=[],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        fixtures = {
            "x": {
                "tool_name": "unapproved.read",
                "response": {},
                "allowlisted": True,
                "consented": True,
                "fidelity": "exact_fixture",
            }
        }
        with self.assertRaises(ValueError):
            create_replay_job(
                user=self.user,
                workspace=self.workspace,
                source_run=self.source,
                candidate_version=version,
                idempotency_key="unapproved-fixture",
                fixtures=fixtures,
            )

    def test_idempotent_retry_returns_same_job_and_mismatch_is_denied(self):
        key = "stable-key"
        first, created = self._run(idempotency_key=key)
        second, created_again = self._run(idempotency_key=key)
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        with self.assertRaises(ValueError):
            create_replay_job(
                user=self.user,
                workspace=self.workspace,
                source_run=self.source,
                candidate_version=self.candidate_version,
                idempotency_key=key,
                settings={"max_parallel": 3},
            )

    def test_agent_node_without_fixture_fails_closed_without_agent_call(self):
        version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=5,
            nodes_snapshot=[
                {"id": "agent", "data": {"nodeType": "agent", "prompt": "do work"}}
            ],
            edges_snapshot=[],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        with patch.object(
            VisualWorkflowExecutor,
            "_execute_agent",
            side_effect=AssertionError("model call prohibited"),
        ) as model:
            job, _ = create_replay_job(
                user=self.user,
                workspace=self.workspace,
                source_run=self.source,
                candidate_version=version,
                idempotency_key="agent-missing",
            )
        self.assertEqual(job.status, "blocked")
        model.assert_not_called()

    def test_timeout_and_crash_paths_do_not_call_live_gateway(self):
        with patch.object(
            IntegrationToolRegistry,
            "execute",
            side_effect=AssertionError("live gateway call prohibited"),
        ) as gateway:
            with patch(
                "orchestration_contracts.replay_jobs.time.monotonic",
                side_effect=[0, 2, 2],
            ):
                timed_out, _ = self._run(timeout_seconds=1)
            with patch(
                "agents.services.workflow_executor.VisualWorkflowExecutor.execute",
                side_effect=RuntimeError("simulated crash"),
            ):
                crashed, _ = self._run()
            gateway.assert_not_called()
        self.assertEqual(timed_out.status, "timed_out")
        self.assertEqual(crashed.status, "failed")
        self.assertFalse(timed_out.result_manifest["external_writes_executed"])
        self.assertFalse(crashed.result_manifest["external_writes_executed"])

    def test_mcp_and_plugin_write_attempts_are_proposals_only(self):
        version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=6,
            nodes_snapshot=[
                {
                    "id": "mcp",
                    "data": {
                        "nodeType": "integration",
                        "tool_name": "mcp.write_record",
                        "params": {"id": "x"},
                    },
                },
                {
                    "id": "plugin",
                    "data": {
                        "nodeType": "integration",
                        "tool_name": "plugin.execute",
                        "params": {"id": "y"},
                    },
                },
            ],
            edges_snapshot=[{"source": "mcp", "target": "plugin"}],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        with patch(
            "Mcp_Integration.services.MCPService.execute_tool",
            side_effect=AssertionError("MCP live call prohibited"),
        ) as mcp, patch.object(
            IntegrationToolRegistry,
            "execute",
            side_effect=AssertionError("integration/plugin live call prohibited"),
        ) as plugin:
            job, _ = create_replay_job(
                user=self.user,
                workspace=self.workspace,
                source_run=self.source,
                candidate_version=version,
                idempotency_key="mcp-plugin",
            )
        self.assertEqual(
            {p["tool"] for p in job.result_manifest["proposed_effects"]},
            {"mcp.write_record", "plugin.execute"},
        )
        self.assertEqual(job.result_manifest["executed_effects"], [])
        mcp.assert_not_called()
        plugin.assert_not_called()

    def test_approval_does_not_enable_replay_writes(self):
        decision = authorize_effect_execution(
            mode=ExecutionMode.REPLAY, is_write=True, approval_granted=True
        )
        self.assertFalse(decision.allowed)
        self.assertIn("live_writes_blocked", decision.reason)

    def test_api_deduplicates_and_authorizes_cancel(self):
        client = APIClient()
        client.force_authenticate(self.user)
        body = {
            "source_run_id": str(self.source.pk),
            "candidate_version_id": str(self.candidate_version.pk),
            "settings": {},
            "fixtures": {},
        }
        with patch(
            "orchestration_contracts.tasks.execute_replay_job_task.delay"
        ) as dispatch:
            response = client.post(
                "/workflow-builder/api/replays/",
                body,
                format="json",
                HTTP_IDEMPOTENCY_KEY="api-replay-1",
                HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
            )
            self.assertEqual(response.status_code, 202)
            again = client.post(
                "/workflow-builder/api/replays/",
                body,
                format="json",
                HTTP_IDEMPOTENCY_KEY="api-replay-1",
                HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
            )
        self.assertEqual(again.status_code, 200)
        self.assertEqual(dispatch.call_count, 1)
        job_id = response.data["id"]
        cancelled = client.post(f"/workflow-builder/api/replays/{job_id}/cancel/")
        self.assertEqual(cancelled.status_code, 200)
        self.assertTrue(cancelled.data["cancel_requested"])
        from orchestration_contracts.replay_jobs import execute_replay_job

        finalized = execute_replay_job(job_id)
        self.assertEqual(finalized.status, "cancelled")
        self.assertEqual(
            finalized.result_manifest_hash, canonical_hash(finalized.result_manifest)
        )
        other = get_user_model().objects.create_user(
            username="replay-other",
            email="other-replay@example.org",
            password="fixture-pass",
        )
        client.force_authenticate(other)
        self.assertEqual(
            client.get(f"/workflow-builder/api/replays/{job_id}/").status_code, 404
        )

    def test_effect_compare_rejects_tampered_candidate_manifest(self):
        job, _ = self._run(idempotency_key="tampered-compare")
        ReplayJob.objects.filter(pk=job.pk).update(result_manifest={"status": "forged"})
        client = APIClient()
        client.force_authenticate(self.user)
        response = client.post(
            f"/workflow-builder/api/executions/{self.source.pk}/compare_effects/",
            {"candidate_replay_id": str(job.pk)},
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_effect_compare_rejects_cross_workspace_candidate(self):
        job, _ = self._run(idempotency_key="cross-tenant-compare")
        foreign_workspace = Workspace.objects.create(name="Foreign comparison tenant")
        ReplayJob.objects.filter(pk=job.pk).update(workspace=foreign_workspace)
        client = APIClient()
        client.force_authenticate(self.user)
        response = client.post(
            f"/workflow-builder/api/executions/{self.source.pk}/compare_effects/",
            {"candidate_replay_id": str(job.pk)},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
