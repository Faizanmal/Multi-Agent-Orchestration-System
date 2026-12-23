from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from authentication.models import AuditLog, Workspace, WorkspaceMembership
from orchestration_contracts.models import ProductEvent, WorkspaceFeatureFlag
from orchestration_contracts.product_control import (
    build_adoption_dashboard,
    feature_enabled,
    record_product_event,
    sanitize_properties,
)

User = get_user_model()


class ProductControlTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="analytics-user",
            email="analytics@example.test",
            password="fake",
        )
        self.workspace = Workspace.objects.create(
            name="Analytics client", slug="analytics-client"
        )
        self.other = Workspace.objects.create(
            name="Other analytics client", slug="other-analytics"
        )
        self.membership = WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )

    def test_product_events_are_deduplicated_and_reject_content_properties(self):
        first = record_product_event(
            workspace_id=self.workspace.pk,
            event_type="run_completed",
            event_key="run_completed:run-1",
            actor=self.user,
            properties={
                "run_id": "run-1",
                "status": "completed",
                "prompt": "secret prompt",
                "document": "invoice body",
            },
        )
        duplicate = record_product_event(
            workspace_id=self.workspace.pk,
            event_type="run_completed",
            event_key="run_completed:run-1",
            actor=self.user,
            properties={"status": "failed"},
        )
        self.assertEqual(first.pk, duplicate.pk)
        self.assertEqual(ProductEvent.objects.count(), 1)
        self.assertEqual(
            first.properties,
            {"run_id": "run-1", "status": "completed", "cohort": "unmanaged"},
        )
        self.assertEqual(
            sanitize_properties({"prompt": "x", "document": "y", "status": "ok"}),
            {"status": "ok"},
        )

    def test_workspace_opt_out_and_tenant_attribution_are_enforced(self):
        self.membership.analytics_opt_out = True
        self.membership.save(update_fields=["analytics_opt_out"])
        self.assertIsNone(
            record_product_event(
                workspace_id=self.workspace.pk,
                event_type="diff_viewed",
                event_key="diff:1",
                actor=self.user,
            )
        )
        self.membership.analytics_opt_out = False
        self.membership.save(update_fields=["analytics_opt_out"])
        self.assertIsNone(
            record_product_event(
                workspace_id=self.other.pk,
                event_type="diff_viewed",
                event_key="diff:other",
                actor=self.user,
            )
        )
        self.assertEqual(ProductEvent.objects.count(), 0)

    def test_managed_flags_require_independent_workspace_allowlist_and_can_kill(self):
        self.assertTrue(feature_enabled("replay", self.workspace.pk))
        WorkspaceFeatureFlag.objects.create(
            key="replay", enabled=True, workspace_allowlist=[str(self.workspace.pk)]
        )
        self.assertTrue(feature_enabled("replay", self.workspace.pk))
        self.assertFalse(feature_enabled("replay", self.other.pk))
        WorkspaceFeatureFlag.objects.filter(key="replay").update(rollout_stage="public")
        self.assertTrue(feature_enabled("replay", self.other.pk))
        WorkspaceFeatureFlag.objects.filter(key="replay").update(enabled=False)
        self.assertFalse(feature_enabled("replay", self.workspace.pk))
        for key in (
            "durable_run_engine",
            "impact_diff",
            "policy_gates",
            "pricing",
            "product_analytics",
        ):
            WorkspaceFeatureFlag.objects.update_or_create(
                key=key,
                defaults={
                    "enabled": False,
                    "workspace_allowlist": [],
                    "change_reason": "kill",
                },
            )
            self.assertFalse(feature_enabled(key, self.workspace.pk))

    def test_product_analytics_kill_switch_stops_new_events_without_deleting(self):
        kept = record_product_event(
            workspace_id=self.workspace.pk,
            event_type="workflow_created",
            event_key="wf:1",
            actor=self.user,
            properties={"workflow_id": "wf-1"},
        )
        self.assertIsNotNone(kept)
        WorkspaceFeatureFlag.objects.create(
            key="product_analytics",
            enabled=False,
            workspace_allowlist=[],
            change_reason="privacy pause",
        )
        self.assertIsNone(
            record_product_event(
                workspace_id=self.workspace.pk,
                event_type="workflow_created",
                event_key="wf:2",
                actor=self.user,
            )
        )
        self.assertEqual(ProductEvent.objects.count(), 1)

    def test_flag_api_is_workspace_scoped_and_staff_mutations_are_audited(self):
        client = APIClient()
        client.force_authenticate(self.user)
        denied = client.get(
            "/product/api/feature-flags/", {"workspace_id": str(self.other.pk)}
        )
        self.assertEqual(denied.status_code, 403)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        allowed = client.put(
            "/product/api/feature-flags/",
            {
                "key": "replay",
                "enabled": True,
                "rollout_stage": "internal",
                "workspace_allowlist": [str(self.workspace.pk)],
                "reason": "Internal controlled rollout",
            },
            format="json",
        )
        self.assertEqual(allowed.status_code, 200, allowed.data)
        self.assertTrue(feature_enabled("replay", self.workspace.pk))
        self.assertTrue(
            AuditLog.objects.filter(event_type="feature_flag.changed").exists()
        )

    def test_members_can_manage_their_own_workspace_analytics_opt_out(self):
        client = APIClient()
        client.force_authenticate(self.user)
        url = "/product/api/analytics-preference/"
        response = client.put(
            url,
            {"analytics_opt_out": True},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.workspace.pk),
        )
        self.assertEqual(response.status_code, 200)
        self.membership.refresh_from_db()
        self.assertTrue(self.membership.analytics_opt_out)
        denied = client.put(
            url,
            {"analytics_opt_out": False},
            format="json",
            HTTP_X_WORKSPACE_ID=str(self.other.pk),
        )
        self.assertEqual(denied.status_code, 403)

    def test_dashboard_measures_recover_and_cases_and_keeps_unlabeled_false_blocks_unknown(
        self,
    ):
        now = timezone.now()
        ProductEvent.objects.create(
            workspace=self.workspace,
            actor=self.user,
            event_type="run_completed",
            event_key="fail-1",
            properties={
                "workflow_id": "wf-a",
                "status": "failed",
                "cohort": "internal",
                "duration_ms": 100,
            },
            occurred_at=now - timedelta(minutes=10),
        )
        ProductEvent.objects.create(
            workspace=self.workspace,
            actor=self.user,
            event_type="run_completed",
            event_key="ok-1",
            properties={
                "workflow_id": "wf-a",
                "status": "completed",
                "category": "first_run",
                "cohort": "internal",
                "duration_ms": 200,
            },
            occurred_at=now - timedelta(minutes=5),
        )
        ProductEvent.objects.create(
            workspace=self.workspace,
            actor=self.user,
            event_type="published_safe_version",
            event_key="pub-1",
            properties={"workflow_id": "wf-a", "cohort": "internal"},
            occurred_at=now - timedelta(minutes=4),
        )
        ProductEvent.objects.create(
            workspace=self.workspace,
            actor=self.user,
            event_type="regression_saved",
            event_key="reg-1",
            properties={"workflow_id": "wf-a", "cohort": "internal"},
            occurred_at=now - timedelta(minutes=3),
        )
        ProductEvent.objects.create(
            workspace=self.workspace,
            actor=self.user,
            event_type="regression_saved",
            event_key="reg-2",
            properties={"workflow_id": "wf-a", "cohort": "internal"},
            occurred_at=now - timedelta(minutes=2),
        )
        ProductEvent.objects.create(
            workspace=self.workspace,
            actor=self.user,
            event_type="approval_resolved",
            event_key="deny-1",
            properties={"run_id": "run-x", "status": "deny", "cohort": "control"},
            occurred_at=now - timedelta(minutes=1),
        )

        payload = build_adoption_dashboard(window_days=30)
        self.assertEqual(payload["time_to_recover_ms"], 300000.0)
        self.assertEqual(payload["test_cases_per_published_workflow"], 2.0)
        self.assertIsNone(payload["false_block_rate"])
        self.assertIn("false_block_rate", payload["unknown_metrics"])
        self.assertNotIn("time_to_recover_ms", payload["unknown_metrics"])
        self.assertFalse(
            payload["canary_comparison"]["stages"][0]["sample_size_ok"]
        )
        self.assertIn(
            "tenant_isolation_leak", payload["canary_comparison"]["stop_conditions"]
        )

        client = APIClient()
        client.force_authenticate(self.user)
        url = "/product/api/product-analytics/dashboard/"
        self.assertEqual(client.get(url).status_code, 403)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        response = client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["time_to_recover_ms"], 300000.0)
        self.assertEqual(response.data["test_cases_per_published_workflow"], 2.0)
        self.assertIsNone(response.data["false_block_rate"])
