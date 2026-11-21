from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from authentication.models import Workspace, WorkspaceMembership

User = get_user_model()


class WorkspaceAuthorizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user_a = User.objects.create_user(
            email="ws_a@example.com",
            password="fixture-password-not-secret",
            username="ws_a",
        )
        self.user_b = User.objects.create_user(
            email="ws_b@example.com",
            password="fixture-password-not-secret",
            username="ws_b",
        )
        self.ws_a = Workspace.objects.create(name="Workspace A", slug="ws-a")
        self.ws_b = Workspace.objects.create(name="Workspace B", slug="ws-b")
        WorkspaceMembership.objects.create(
            workspace=self.ws_a, user=self.user_a, role="admin"
        )
        WorkspaceMembership.objects.create(
            workspace=self.ws_b, user=self.user_b, role="member"
        )
        WorkspaceMembership.objects.create(
            workspace=self.ws_a, user=self.user_b, role="viewer"
        )

    def test_list_only_returns_memberships(self):
        self.client.force_authenticate(self.user_a)
        res = self.client.get("/api/auth/workspaces/")
        self.assertEqual(res.status_code, 200)
        ids = {w["id"] for w in res.data["workspaces"]}
        self.assertIn(str(self.ws_a.id), ids)
        self.assertNotIn(str(self.ws_b.id), ids)

    def test_cannot_select_foreign_workspace(self):
        self.client.force_authenticate(self.user_a)
        res = self.client.post(
            "/api/auth/workspaces/select/",
            {"workspace_id": str(self.ws_b.id)},
            format="json",
        )
        self.assertEqual(res.status_code, 404)

    def test_viewer_denied_admin_gate(self):
        self.client.force_authenticate(self.user_b)
        res = self.client.get(
            "/api/auth/workspaces/admin-gate/",
            {"workspace_id": str(self.ws_a.id)},
        )
        self.assertEqual(res.status_code, 403)

    def test_admin_passes_admin_gate(self):
        self.client.force_authenticate(self.user_a)
        res = self.client.get(
            "/api/auth/workspaces/admin-gate/",
            {"workspace_id": str(self.ws_a.id)},
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["ok"])
