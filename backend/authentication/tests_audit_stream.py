from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from api_integrations.connection_policy import (
    ConnectionDenied,
    authorize_connection_tool,
)
from authentication.audit_stream import append_event, verify_chain
from authentication.audit_views import audit_log_view
from authentication.models import AuditLog, Workspace, WorkspaceMembership
from authentication.services.audit_service import log_event


class AuditStreamTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="audit-admin", email="audit@example.test", password="not-used"
        )
        self.workspace = Workspace.objects.create(name="Audit test")
        self.membership = WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )

    def test_sequence_chain_and_actor_intent_approval_effect_reconstruction(self):
        for kind in (
            "effect.proposed",
            "approval.granted",
            "effect.execution_started",
            "effect.execution_outcome",
        ):
            append_event(
                event_type=kind,
                workspace_id=self.workspace.pk,
                user=self.user,
                target_type="effect",
                target_id="eff-1",
                correlation_id="eff-1",
                metadata={"executed": kind.endswith("outcome")},
            )
        rows = list(
            AuditLog.objects.filter(workspace=self.workspace).order_by("sequence")
        )
        self.assertEqual([r.sequence for r in rows], [1, 2, 3, 4])
        self.assertEqual({r.correlation_id for r in rows}, {"eff-1"})
        self.assertTrue(verify_chain()["valid"])

    def test_secrets_masked_and_tampering_detected(self):
        row = append_event(
            event_type="test.secret",
            workspace_id=self.workspace.pk,
            metadata={"api_key": "dont-store", "description": "Bearer abc123"},
        )
        row.refresh_from_db()
        self.assertEqual(row.metadata["api_key"], "[REDACTED]")
        self.assertIn("[REDACTED]", row.metadata["description"])
        AuditLog._base_manager.filter(pk=row.pk).update(
            metadata={"api_key": "tampered"}
        )
        self.assertFalse(verify_chain()["valid"])

    def test_missing_event_detected(self):
        append_event(event_type="test.one", workspace_id=self.workspace.pk)
        row = append_event(event_type="test.two", workspace_id=self.workspace.pk)
        AuditLog.objects.filter(pk=row.pk)._raw_delete(AuditLog.objects.db)
        self.assertFalse(verify_chain()["valid"])

    def test_application_mutation_and_delete_are_blocked(self):
        row = append_event(event_type="test.immutable", workspace_id=self.workspace.pk)
        with self.assertRaises(ValidationError):
            AuditLog.objects.filter(pk=row.pk).update(outcome="tampered")
        with self.assertRaises(ValidationError):
            AuditLog.objects.filter(pk=row.pk).delete()
        row.outcome = "tampered"
        with self.assertRaises(ValidationError):
            row.save()

    def test_cross_tenant_and_viewer_reads_rejected(self):
        other = Workspace.objects.create(name="Other")
        factory = APIRequestFactory()
        request = factory.get("/api/auth/audit-log/", {"workspace_id": str(other.pk)})
        force_authenticate(request, user=self.user)
        self.assertEqual(audit_log_view(request).status_code, 404)
        viewer = get_user_model().objects.create_user(
            username="audit-viewer", email="viewer@example.test", password="not-used"
        )
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=viewer, role="viewer"
        )
        request = factory.get(
            "/api/auth/audit-log/", {"workspace_id": str(self.workspace.pk)}
        )
        force_authenticate(request, user=viewer)
        self.assertEqual(audit_log_view(request).status_code, 404)
        self.assertTrue(
            AuditLog.objects.filter(event_type="security.cross_tenant_idor").exists()
        )

    def test_role_change_is_recorded(self):
        self.membership.role = "viewer"
        self.membership._audit_actor = self.user
        self.membership.save(update_fields=["role"])
        event = AuditLog.objects.get(event_type="workspace.role_changed")
        self.assertEqual(event.metadata["before_role"], "admin")
        self.assertEqual(event.metadata["after_role"], "viewer")

    def test_critical_role_change_rolls_back_if_audit_append_fails(self):
        self.membership.role = "viewer"
        with patch(
            "authentication.audit_stream.append_event",
            side_effect=RuntimeError("audit unavailable"),
        ), self.assertRaises(RuntimeError):
            self.membership.save(update_fields=["role"])
        self.membership.refresh_from_db()
        self.assertEqual(self.membership.role, "admin")

    def test_auth_event_write_failure_is_not_swallowed(self):
        with patch(
            "authentication.audit_stream.append_event",
            side_effect=RuntimeError("audit unavailable"),
        ), self.assertRaises(RuntimeError):
            log_event("login", user=self.user, success=True)

    def test_repeated_denials_raise_security_alert(self):
        for _ in range(5):
            with self.assertRaises(ConnectionDenied):
                authorize_connection_tool(
                    connection_id="00000000-0000-0000-0000-000000000001",
                    run_workspace_id=self.workspace.pk,
                    tool_name="crm.update",
                    action="write",
                )
        self.assertTrue(
            AuditLog.objects.filter(
                event_type="security.repeated_tool_denials", severity="high"
            ).exists()
        )
