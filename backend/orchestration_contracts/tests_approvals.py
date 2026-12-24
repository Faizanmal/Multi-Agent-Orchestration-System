import hashlib
import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api_integrations.models import APIIntegration
from api_integrations.providers.slack import SlackProvider
from api_integrations.registry import IntegrationToolRegistry
from authentication.models import AuditLog, Workspace, WorkspaceMembership
from notifications.models import Notification
from orchestration_contracts.effects import tool_is_read_only
from orchestration_contracts.models import (
    Approval,
    ApprovalAudit,
    EffectIntent,
    PolicyVersion,
    WorkspaceFeatureFlag,
)
from workflow_builder.models import VisualWorkflow, WorkflowExecution, WorkflowVersion

User = get_user_model()


class ApprovalInboxTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="approver",
            email="approver@example.org",
            password="fixture-password",
        )
        self.other = User.objects.create_user(
            username="other", email="other@example.org", password="fixture-password"
        )
        self.workspace = Workspace.objects.create(name="Approval workspace")
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.other, role="member"
        )
        PolicyVersion.objects.create(
            workspace=self.workspace,
            version=1,
            rules=[
                {
                    "id": "slack-fixture",
                    "effect": "allow",
                    "providers": ["slack"],
                    "tools": ["slack.*"],
                    "resources": ["*"],
                    "fields": ["*"],
                    "max_risk": "critical",
                    "approver_roles": ["admin", "member"],
                }
            ],
            constraints={},
            inherited_constraints={},
            status="active",
            change_reason="approval fixture",
            created_by=self.user,
        )
        self.workflow = VisualWorkflow.objects.create(
            name="Approval flow", user=self.user
        )
        self.run = WorkflowExecution.objects.create(
            workflow=self.workflow, workspace=self.workspace
        )
        self.payload = {"target": "record/42", "fields": {"status": "closed"}}
        self.digest = hashlib.sha256(
            json.dumps(
                self.payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        ).hexdigest()
        self.effect = EffectIntent.objects.create(
            workspace=self.workspace,
            run=self.run,
            integration_key="crm",
            method="PATCH",
            payload_digest=self.digest,
            canonical_payload=self.payload,
            idempotency_key="intent-1",
            requester=self.other,
            risk_level="low",
            reason="Close duplicate record",
        )
        self.approval = Approval.objects.create(
            workspace=self.workspace,
            effect=self.effect,
            actor=self.user,
            payload_digest=self.digest,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _connect_slack(self, integration, tools):
        from api_integrations.models import IntegrationConnection
        from authentication.encryption_utils import encryption_util

        return IntegrationConnection.objects.create(
            integration=integration,
            workspace=self.workspace,
            owner=self.user,
            provider="slack",
            scopes=["slack.read", "slack.write"],
            allowed_tools=tools,
            encrypted_credentials=encryption_util.encrypt(
                '{"access_token":"test-access-token"}'
            ),
            credential_key_id="django-secret-key-legacy",
        )

    def _decide(self, **extra):
        body = {
            "decision": "approve",
            "expected_revision": self.approval.revision,
            "expected_digest": self.digest,
            **extra,
        }
        return self.client.post(
            f"/workflow-builder/api/approvals/{self.approval.id}/decide/",
            body,
            format="json",
        )

    def test_policy_kill_switch_blocks_pending_approval(self):
        WorkspaceFeatureFlag.objects.create(
            key="policy_gates",
            enabled=False,
            workspace_allowlist=[],
            changed_by=self.user,
            change_reason="safety pause",
        )
        response = self._decide()
        self.assertEqual(response.status_code, 503)
        self.approval.refresh_from_db()
        self.assertEqual(self.approval.status, "pending")

    def test_only_one_optimistic_decision_is_consumed(self):
        first = self._decide()
        second = self._decide()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)
        self.approval.refresh_from_db()
        self.assertEqual(self.approval.status, "granted")
        self.assertEqual(
            ApprovalAudit.objects.filter(approval=self.approval).count(), 1
        )

    def test_expired_approval_is_rejected_server_side(self):
        self.approval.expires_at = timezone.now() - timedelta(seconds=1)
        self.approval.save(update_fields=["expires_at"])
        self.assertEqual(self._decide().status_code, 409)

    def test_changed_authoritative_payload_fails_digest_check(self):
        EffectIntent.objects.filter(pk=self.effect.pk).update(
            canonical_payload={"target": "record/changed"}
        )
        self.assertEqual(self._decide().status_code, 409)

    def test_foreign_workspace_user_cannot_read_or_decide(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(
            self.client.get(
                f"/workflow-builder/api/approvals/{self.approval.id}/"
            ).status_code,
            404,
        )
        self.assertEqual(self._decide().status_code, 404)

    def test_high_risk_approval_requires_explicit_confirmation(self):
        high = EffectIntent.objects.create(
            workspace=self.workspace,
            run=self.run,
            integration_key="crm",
            method="PATCH",
            payload_digest=self.digest,
            canonical_payload=self.payload,
            idempotency_key="intent-high",
            requester=self.other,
            risk_level="high",
            reason="High impact",
        )
        self.approval = Approval.objects.create(
            workspace=self.workspace,
            effect=high,
            actor=self.user,
            payload_digest=self.digest,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.assertEqual(self._decide().status_code, 400)
        self.assertEqual(self._decide(confirm_high_risk=True).status_code, 200)

    def test_open_review_uses_server_intent_and_sends_deep_link_notification(self):
        self.approval.delete()
        response = self.client.post(
            "/workflow-builder/api/approvals/open_for_review/",
            {
                "effect_id": str(self.effect.id),
                "canonical_payload": {"target": "attacker-controlled"},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["proposed_action"], self.payload)
        notification = Notification.objects.get(
            user=self.user, data__approval_id=response.data["id"]
        )
        self.assertIn(response.data["id"], notification.action_url)

    def test_bulk_requires_homogeneous_low_risk_single_intents(self):
        second_effect = EffectIntent.objects.create(
            workspace=self.workspace,
            run=self.run,
            integration_key="crm",
            method="PATCH",
            payload_digest=self.digest,
            canonical_payload=self.payload,
            idempotency_key="intent-2",
            risk_level="low",
        )
        second = Approval.objects.create(
            workspace=self.workspace,
            effect=second_effect,
            actor=self.user,
            payload_digest=self.digest,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        body = {
            "approval_ids": [str(self.approval.id), str(second.id)],
            "expected_revisions": {str(self.approval.id): 1, str(second.id): 1},
            "expected_digests": {
                str(self.approval.id): self.digest,
                str(second.id): self.digest,
            },
        }
        response = self.client.post(
            "/workflow-builder/api/approvals/bulk_approve/", body, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ApprovalAudit.objects.filter(action="bulk_approve").count(), 2)

    def test_effect_identity_is_immutable_through_model_save(self):
        from django.core.exceptions import ValidationError

        self.effect.canonical_payload = {"target": "changed"}
        with self.assertRaises(ValidationError):
            self.effect.save()

    def test_integration_gateway_classifies_writes_as_approval_required(self):
        self.assertTrue(tool_is_read_only("slack.list_channels"))
        self.assertTrue(tool_is_read_only("gmail.read_inbox"))
        self.assertFalse(tool_is_read_only("slack.send_message"))
        self.assertFalse(tool_is_read_only("github.create_issue"))

    def test_write_tool_waits_for_approval_then_executes_once(self):
        integration = APIIntegration.objects.create(
            name="Slack Workspace",
            type="REST",
            category="Social",
            endpoint="https://slack.example/api",
            status="active",
            created_by=self.user,
        )
        from api_integrations.models import IntegrationConnection
        from authentication.encryption_utils import encryption_util

        self.connection = IntegrationConnection.objects.create(
            integration=integration,
            workspace=self.workspace,
            owner=self.user,
            provider="slack",
            scopes=["slack.write"],
            allowed_tools=["slack.post_message"],
            encrypted_credentials=encryption_util.encrypt(
                '{"access_token":"test-access-token"}'
            ),
            credential_key_id="django-secret-key-legacy",
        )
        with patch.object(
            SlackProvider,
            "timed_execute",
            return_value={"status": "success", "data": {"ok": True}},
        ) as execute:
            pending = IntegrationToolRegistry.execute(
                "slack.post_message",
                {"channel": "C1", "text": "hello"},
                user=self.user,
                run_id=str(self.run.pk),
                node_id="node-write",
            )
            self.assertEqual(pending["status"], "awaiting_approval")
            execute.assert_not_called()
            approval = Approval.objects.get(pk=pending["approval_id"])
            self.client.force_authenticate(self.other)
            granted = self.client.post(
                f"/workflow-builder/api/approvals/{approval.pk}/decide/",
                {
                    "decision": "approve",
                    "confirm_high_risk": True,
                    "expected_revision": approval.revision,
                    "expected_digest": approval.payload_digest,
                },
                format="json",
            )
            self.assertEqual(granted.status_code, 200, granted.data)
            result = self.client.post(
                f"/workflow-builder/api/approvals/{approval.pk}/execute_approved/",
                {},
                format="json",
            )
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data["status"], "verified")
            audit = list(
                AuditLog.objects.filter(
                    workspace=self.workspace, correlation_id=str(approval.effect_id)
                ).order_by("sequence")
            )
            event_types = [row.event_type for row in audit]
            self.assertIn("effect.proposed", event_types)
            self.assertIn("approval.approve", event_types)
            self.assertIn("effect.execution_started", event_types)
            outcome = next(
                row for row in audit if row.event_type == "effect.execution_outcome"
            )
            self.assertEqual(outcome.metadata["executed"], True)
            self.assertEqual(outcome.actor_ref, str(self.other.pk))
            execute.assert_called_once_with(
                integration, "slack.post_message", {"channel": "C1", "text": "hello"}
            )
            repeated = self.client.post(
                f"/workflow-builder/api/approvals/{approval.pk}/execute_approved/",
                {},
                format="json",
            )
            self.assertEqual(repeated.status_code, 409)
            execute.assert_called_once()

    def test_direct_integration_route_blocks_write_and_keeps_read_on_selected_connection(
        self,
    ):
        integration = APIIntegration.objects.create(
            name="Slack Workspace",
            type="REST",
            category="Social",
            endpoint="https://slack.example/api",
            status="active",
            created_by=self.user,
        )
        self._connect_slack(integration, ["slack.post_message", "slack.list_channels"])
        with patch.object(
            SlackProvider,
            "timed_execute",
            return_value={"status": "success", "data": {"ok": True}},
        ) as execute:
            blocked = self.client.post(
                f"/api-integrations/api/integrations/{integration.pk}/execute/",
                {
                    "tool": "slack.post_message",
                    "params": {"channel": "C1", "text": "hello"},
                },
                format="json",
            )
            self.assertEqual(blocked.status_code, 403)
            execute.assert_not_called()
            allowed = self.client.post(
                f"/api-integrations/api/integrations/{integration.pk}/execute/",
                {"tool": "slack.list_channels", "params": {}},
                format="json",
            )
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(
                execute.call_args.args, (integration, "slack.list_channels", {})
            )

    def test_durable_workflow_run_pauses_executes_approved_action_and_resumes(self):
        integration = APIIntegration.objects.create(
            name="Slack Workspace",
            type="REST",
            category="Social",
            endpoint="https://slack.example/api",
            status="active",
            created_by=self.user,
        )
        self._connect_slack(integration, ["slack.post_message"])
        nodes = [
            {
                "id": "trigger-1",
                "data": {"nodeType": "trigger", "payload": {"message": "fixture"}},
            },
            {
                "id": "send-1",
                "data": {
                    "nodeType": "integration",
                    "tool_name": "slack.post_message",
                    "params": {"channel": "C1", "text": "approved"},
                },
            },
        ]
        edges = [{"id": "trigger-send", "source": "trigger-1", "target": "send-1"}]
        version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=1,
            nodes_snapshot=nodes,
            edges_snapshot=edges,
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        self.workflow.nodes = nodes
        self.workflow.edges = edges
        self.workflow.published_version = version
        self.workflow.status = "active"
        self.workflow.save()
        with patch.object(
            SlackProvider,
            "timed_execute",
            return_value={"status": "success", "data": {"ok": True}},
        ) as execute:
            started = self.client.post(
                f"/workflow-builder/api/workflows/{self.workflow.pk}/execute/",
                {"input_data": {"sample": True}},
                format="json",
                HTTP_IDEMPOTENCY_KEY="phase20-durable-approval-test",
            )
            self.assertEqual(started.status_code, 200, started.data)
            run = WorkflowExecution.objects.get(pk=started.data["id"])
            self.assertEqual(
                run.status, "awaiting_approval", run.error_message or started.data
            )
            self.assertEqual(run.output_data["_paused_node_id"], "send-1")
            execute.assert_not_called()
            approval = Approval.objects.get(effect__run=run)
            self.client.force_authenticate(self.other)
            decided = self.client.post(
                f"/workflow-builder/api/approvals/{approval.pk}/decide/",
                {
                    "decision": "approve",
                    "confirm_high_risk": True,
                    "expected_revision": approval.revision,
                    "expected_digest": approval.payload_digest,
                },
                format="json",
            )
            self.assertEqual(decided.status_code, 200)
            resumed = self.client.post(
                f"/workflow-builder/api/approvals/{approval.pk}/execute_approved/",
                {},
                format="json",
            )
            run.refresh_from_db()
            self.assertEqual(resumed.status_code, 200)
            self.assertEqual(run.status, "completed")
            self.assertEqual(execute.call_count, 1)
            approval.refresh_from_db()
            self.assertEqual(approval.status, "consumed")
            self.assertEqual(approval.effect.status, "verified")
            self.assertEqual(
                set(approval.audit_entries.values_list("action", flat=True)),
                {"requested", "approve", "execution_started", "executed"},
            )
            self.assertTrue(
                run.run_events.filter(
                    event_type="effect_executed", payload__approval_id=str(approval.pk)
                ).exists()
            )

    def test_replay_run_with_connected_account_never_invokes_live_provider(self):
        integration = APIIntegration.objects.create(
            name="Slack Workspace",
            type="REST",
            category="Social",
            endpoint="https://slack.example/api",
            status="active",
            created_by=self.user,
        )
        self._connect_slack(integration, ["slack.post_message"])
        self.run.execution_mode = "replay"
        self.run.save(update_fields=["execution_mode"])
        intent_count = EffectIntent.objects.filter(run=self.run).count()
        with patch.object(SlackProvider, "timed_execute") as execute:
            result = IntegrationToolRegistry.execute(
                "slack.post_message",
                {"channel": "C1", "text": "should not send"},
                user=self.user,
                run_id=str(self.run.pk),
            )
        self.assertEqual(result["status"], "replay_unavailable")
        execute.assert_not_called()
        self.assertEqual(
            EffectIntent.objects.filter(run=self.run).count(), intent_count
        )
