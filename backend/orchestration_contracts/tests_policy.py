import hashlib
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api_integrations.models import APIIntegration, IntegrationConnection
from authentication.models import Workspace, WorkspaceMembership
from orchestration_contracts.effects import execute_approved_effect
from orchestration_contracts.models import (
    Approval,
    EffectIntent,
    PolicyEvaluation,
    PolicyVersion,
)
from orchestration_contracts.policy import evaluate_policy
from workflow_builder.models import VisualWorkflow, WorkflowExecution, WorkflowVersion

User = get_user_model()


def allow_rule(tool="crm.update_record", provider="crm", **extra):
    return {
        "id": "allow-specific-action",
        "effect": "allow",
        "providers": [provider],
        "tools": [tool],
        "resources": ["customer-*"],
        "fields": ["status"],
        "max_risk": "critical",
        "approver_roles": ["admin", "member"],
        **extra,
    }


class PolicyEngineTests(SimpleTestCase):
    def test_policy_decisions_are_reproducible_and_default_deny(self):
        action = {
            "tool": "crm.update_record",
            "provider": "crm",
            "resource": "customer-7",
            "fields": ["status"],
            "risk_level": "low",
            "region": "us-east-1",
            "spend": "1.25",
            "action": "write",
        }
        policy = {
            "version": "workspace:2",
            "rules": [allow_rule()],
            "constraints": {
                "allowed_providers": ["crm"],
                "allowed_regions": ["us-*"],
                "max_spend": "5",
                "deny_destructive": True,
            },
        }
        self.assertEqual(
            evaluate_policy(policy, action), evaluate_policy(policy, action)
        )
        self.assertTrue(evaluate_policy(policy, action).allowed)
        self.assertEqual(
            evaluate_policy(None, action).reason, "no_active_policy_default_deny"
        )
        self.assertEqual(
            evaluate_policy(policy, {**action, "spend": "6"}).reason,
            "workspace_spend_limit_exceeded",
        )

    def test_destructive_action_requires_an_explicit_grant(self):
        action = {
            "tool": "crm.delete_record",
            "provider": "crm",
            "resource": "customer-7",
            "fields": [],
            "risk_level": "high",
            "region": "us-east-1",
            "spend": 0,
            "action": "write",
        }
        policy = {
            "version": "workspace:1",
            "rules": [allow_rule("crm.delete_record", allow_destructive=False)],
            "constraints": {"deny_destructive": True},
        }
        self.assertEqual(
            evaluate_policy(policy, action).reason, "destructive_action_denied"
        )
        policy["rules"][0]["allow_destructive"] = True
        self.assertTrue(evaluate_policy(policy, action).allowed)


class PolicyApiAndGatewayTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="policy-admin", email="policy-admin@example.test", password="fake"
        )
        self.reviewer = User.objects.create_user(
            username="policy-reviewer",
            email="policy-reviewer@example.test",
            password="fake",
        )
        self.outsider = User.objects.create_user(
            username="policy-outsider",
            email="policy-outsider@example.test",
            password="fake",
        )
        self.workspace = Workspace.objects.create(
            name="Policy client", slug="policy-client"
        )
        self.other_workspace = Workspace.objects.create(
            name="Other policy client", slug="policy-client-other"
        )
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.admin, role="admin"
        )
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.reviewer, role="admin"
        )
        WorkspaceMembership.objects.create(
            workspace=self.other_workspace, user=self.outsider, role="admin"
        )
        self.workflow = VisualWorkflow.objects.create(
            name="Client workflow",
            user=self.admin,
            nodes=[],
            edges=[],
            variables={},
            settings={},
        )
        self.version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=1,
            nodes_snapshot=[],
            edges_snapshot=[],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.admin,
        )
        self.workflow.published_version = self.version
        self.workflow.save(update_fields=["published_version"])
        self.run = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            workflow_version=self.version,
            input_data={"fixture": "synthetic"},
            status="completed",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        self.url = f"/policy/api/workspaces/{self.workspace.pk}/"

    def make_active_policy(self, rules=None, constraints=None, version=1):
        return PolicyVersion.objects.create(
            workspace=self.workspace,
            version=version,
            rules=rules if rules is not None else [allow_rule()],
            constraints=constraints or {},
            inherited_constraints={},
            status="active",
            change_reason="fixture",
            created_by=self.admin,
        )

    def test_policy_must_be_tested_independently_reviewed_before_activation(self):
        created = self.client.post(
            self.url + "versions/",
            {
                "rules": [allow_rule()],
                "constraints": {"deny_destructive": True},
                "change_reason": "Limit this client to CRM status updates",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        policy_id = created.data["id"]
        tested = self.client.post(
            self.url + f"versions/{policy_id}/test/", {}, format="json"
        )
        self.assertEqual(tested.status_code, 200, tested.data)
        self.assertEqual(tested.data["test_report"]["status"], "pass")
        self.assertEqual(
            self.client.post(
                self.url + f"versions/{policy_id}/review/", {}, format="json"
            ).status_code,
            403,
        )
        second_admin = APIClient()
        second_admin.force_authenticate(self.reviewer)
        reviewed = second_admin.post(
            self.url + f"versions/{policy_id}/review/", {}, format="json"
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        activated = self.client.post(
            self.url + f"versions/{policy_id}/activate/", {}, format="json"
        )
        self.assertEqual(activated.status_code, 200, activated.data)
        self.assertEqual(activated.data["status"], "active")
        row = PolicyVersion.objects.get(pk=policy_id)
        row.rules[0]["tools"] = ["*"]
        with self.assertRaises(Exception):
            row.save()

    def test_policy_dry_run_is_authorized_version_bound_and_generates_reviewable_case(
        self,
    ):
        self.make_active_policy(
            constraints={
                "allowed_providers": ["crm"],
                "allowed_regions": ["us-east-1"],
                "max_spend": "5",
                "denied_tools": ["crm.delete_record"],
                "deny_destructive": True,
            }
        )
        integration = APIIntegration.objects.create(
            name="CRM fixture",
            type="REST",
            category="Other",
            endpoint="https://crm.example.test",
            status="active",
            created_by=self.admin,
        )
        IntegrationConnection.objects.create(
            workspace=self.workspace,
            integration=integration,
            owner=self.admin,
            provider="crm",
            region="us-east-1",
            scopes=["crm.write"],
            allowed_tools=["crm.update_record", "crm.delete_record"],
        )
        response = self.client.post(
            self.url + "preflight/",
            {
                "workflow_id": str(self.workflow.pk),
                "workflow_revision": 3,
                "workflow_version_id": str(self.version.pk),
                "actions": [
                    {
                        "tool": "crm.update_record",
                        "params": {
                            "target": "customer-7",
                            "status": "reviewed",
                            "estimated_cost": "1.5",
                        },
                    },
                    {"tool": "crm.delete_record", "params": {"target": "customer-7"}},
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["counts"],
            {
                "total": 2,
                "blocked": 1,
                "needs_approval": 1,
                "allowed_without_approval": 0,
            },
        )
        self.assertEqual(
            PolicyEvaluation.objects.filter(workspace=self.workspace).count(), 2
        )
        generated = self.client.post(
            self.url
            + f"evaluations/{response.data['decisions'][0]['evaluation_id']}/regression-case/",
            {},
            format="json",
        )
        self.assertEqual(generated.status_code, 201, generated.data)
        self.assertTrue(generated.data["review_required"])
        outsider = APIClient()
        outsider.force_authenticate(self.outsider)
        denied = outsider.post(
            self.url + "preflight/",
            {"actions": [{"tool": "crm.update_record", "params": {}}]},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_policy_change_revokes_granted_inflight_effect_before_provider_call(self):
        old = self.make_active_policy()
        integration = APIIntegration.objects.create(
            name="Slack fixture",
            type="REST",
            category="Social",
            endpoint="https://slack.example.test",
            status="active",
            created_by=self.admin,
        )
        IntegrationConnection.objects.create(
            workspace=self.workspace,
            integration=integration,
            owner=self.admin,
            provider="slack",
            scopes=["slack.write"],
            allowed_tools=["slack.post_message"],
        )
        params = {"channel": "C-fixture", "text": "synthetic"}
        payload = {
            "tool": "slack.post_message",
            "workflow_node_id": "send",
            "target": "C-fixture",
            "params": params,
        }
        digest = hashlib.sha256(
            json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        ).hexdigest()
        decision = {
            "allowed": True,
            "reason": "allow_rule_matched",
            "policy_version": old.policy_version,
            "rule_id": "allow-specific-action",
            "requires_approval": True,
            "approver_roles": ["admin", "member"],
        }
        effect = EffectIntent.objects.create(
            workspace=self.workspace,
            run=self.run,
            integration_key="slack",
            method="slack.post_message",
            payload_digest=digest,
            canonical_payload=payload,
            idempotency_key="inflight-policy-test",
            status="approved",
            requester=self.admin,
            risk_level="low",
            connection_ref=str(integration.pk),
            policy_version=old.policy_version,
            policy_decision=decision,
        )
        approval = Approval.objects.create(
            workspace=self.workspace,
            effect=effect,
            actor=self.admin,
            status="granted",
            payload_digest=digest,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        old.status = "retired"
        old.save(update_fields=["status"])
        PolicyVersion.objects.create(
            workspace=self.workspace,
            version=2,
            rules=[
                {
                    "id": "deny-slack-send",
                    "effect": "deny",
                    "providers": ["slack"],
                    "tools": ["slack.post_message"],
                }
            ],
            constraints={"deny_destructive": True},
            inherited_constraints={},
            status="active",
            change_reason="Revoke in-flight sends",
            created_by=self.reviewer,
        )
        with patch(
            "api_integrations.providers.slack.SlackProvider.timed_execute"
        ) as execute:
            result = execute_approved_effect(approval.pk, self.reviewer)
        self.assertEqual(result["status"], "policy_denied")
        execute.assert_not_called()
        effect.refresh_from_db()
        approval.refresh_from_db()
        self.assertEqual(effect.status, "failed")
        self.assertEqual(approval.status, "revoked")

    def test_replay_marks_destructive_action_blocked_without_live_execution(self):
        self.make_active_policy(
            rules=[allow_rule("slack.delete_message", "slack", allow_destructive=False)]
        )
        fake_job = SimpleNamespace(
            workspace_id=self.workspace.pk,
            replay_run_id=None,
            created_by=self.admin,
            fixture_expires_at=timezone.now() + timedelta(minutes=2),
            fixtures={},
        )
        from orchestration_contracts.replay_gateway import replay_tool_result

        result = replay_tool_result(
            fake_job,
            "slack.delete_message",
            {"target": "customer-7", "status": "closed"},
            "delete-node",
        )
        proposal = result["result"]
        self.assertFalse(proposal["policy_decision"]["allowed"])
        self.assertEqual(proposal["policy_status"], "blocked")
        self.assertFalse(proposal["external_write_executed"])
