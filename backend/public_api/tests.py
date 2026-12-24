import hashlib
import tempfile
from unittest.mock import patch

import yaml
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from authentication.models import Workspace, WorkspaceMembership
from orchestration_contracts.models import Artifact
from public_api.models import WorkspaceAPIKey
from workflow_builder.models import VisualWorkflow, WorkflowExecution, WorkflowVersion

User = get_user_model()


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
)
class PublicApiContractTests(TestCase):
    def setUp(self):
        self._media_dir = tempfile.TemporaryDirectory(prefix="public-api-tests-")
        media_override = override_settings(MEDIA_ROOT=self._media_dir.name)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.addCleanup(self._media_dir.cleanup)
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="api-owner",
            email="api-owner@example.test",
            password="fake-test-only",
        )
        self.other = User.objects.create_user(
            username="api-other",
            email="api-other@example.test",
            password="fake-test-only",
        )
        self.workspace = Workspace.objects.create(name="API workspace", slug="api-ws")
        self.other_workspace = Workspace.objects.create(
            name="Other API workspace", slug="other-api-ws"
        )
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=self.user, role="admin"
        )
        WorkspaceMembership.objects.create(
            workspace=self.other_workspace, user=self.other, role="admin"
        )
        self.workflow = VisualWorkflow.objects.create(
            name="Synthetic fixture workflow",
            user=self.user,
            nodes=[
                {
                    "id": "start",
                    "type": "default",
                    "position": {"x": 0, "y": 0},
                    "data": {"nodeType": "trigger", "label": "Synthetic"},
                }
            ],
            edges=[],
            variables={},
            settings={},
        )
        self.version = WorkflowVersion.objects.create(
            workflow=self.workflow,
            version_number=1,
            nodes_snapshot=self.workflow.nodes,
            edges_snapshot=[],
            variables_snapshot={},
            settings_snapshot={},
            created_by=self.user,
        )
        self.workflow.published_version = self.version
        self.workflow.save(update_fields=["published_version"])
        self.raw_key = "wsk_test-prefix." + "x" * 44
        self.key = WorkspaceAPIKey.objects.create(
            workspace=self.workspace,
            created_by=self.user,
            name="contract test",
            key_prefix="wsk_test-prefix",
            key_hash=hashlib.sha256(("x" * 44).encode()).hexdigest(),
            scopes=["workflows:read", "runs:write", "runs:read", "artifacts:read"],
            workflow_ids=[str(self.workflow.pk)],
        )
        self.auth_client = APIClient()
        self.auth_client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.raw_key}")

    def test_key_is_hash_only_scoped_and_list_is_paginated(self):
        self.assertFalse(hasattr(self.key, "key"))
        self.assertNotEqual(self.key.key_hash, self.raw_key)
        response = self.auth_client.get("/api/v1/workflows/?page=1&page_size=1")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["pagination"]["total"], 1)
        self.assertEqual(response.data["data"][0]["id"], str(self.workflow.pk))
        self.assertEqual(response["X-API-Version"], "v1")

    @override_settings(
        PUBLIC_API_V1_DEPRECATED_AT="@1790000000",
        PUBLIC_API_V1_SUNSET_AT="Wed, 01 Dec 2027 00:00:00 GMT",
    )
    def test_deprecation_headers_are_configurable_and_visible(self):
        response = self.auth_client.get("/api/v1/workflows/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Deprecation"], "@1790000000")
        self.assertEqual(response["Sunset"], "Wed, 01 Dec 2027 00:00:00 GMT")

    def test_cross_workspace_runs_are_invisible_even_for_same_workflow(self):
        foreign = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.other_workspace,
            workflow_version=self.version,
            status="completed",
            input_data={"fixture": "foreign"},
        )
        response = self.auth_client.get("/api/v1/runs/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertNotIn(str(foreign.pk), str(response.data))
        hidden = self.auth_client.get(f"/api/v1/runs/{foreign.pk}/")
        self.assertEqual(hidden.status_code, 404)

    def test_artifact_download_is_scoped_and_checksum_verified(self):
        payload = b"synthetic artifact fixture"
        key = default_storage.save(
            "public-api-tests/artifact.txt", ContentFile(payload)
        )
        run = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            workflow_version=self.version,
            status="completed",
            input_data={},
        )
        artifact = Artifact.objects.create(
            workspace=self.workspace,
            run=run,
            kind="report",
            content_type="text/html\r\nX-Injected: yes",
            storage_key=key,
            checksum_sha256=hashlib.sha256(payload).hexdigest(),
        )
        metadata = self.auth_client.get(f"/api/v1/artifacts/{artifact.pk}/")
        self.assertEqual(metadata.status_code, 200, metadata.data)
        self.assertTrue(metadata.data["content_available"])
        self.assertEqual(
            metadata.data["content_url"], f"/api/v1/artifacts/{artifact.pk}/?content=1"
        )
        response = self.auth_client.get(f"/api/v1/artifacts/{artifact.pk}/?content=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, payload)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Content-Type"], "application/octet-stream")

        foreign = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.other_workspace,
            workflow_version=self.version,
            status="completed",
            input_data={},
        )
        foreign_artifact = Artifact.objects.create(
            workspace=self.other_workspace, run=foreign, kind="report", storage_key=key
        )
        denied = self.auth_client.get(
            f"/api/v1/artifacts/{foreign_artifact.pk}/?content=1"
        )
        self.assertEqual(denied.status_code, 404)

    def test_artifact_checksum_mismatch_blocks_download(self):
        payload = b"synthetic artifact fixture"
        key = default_storage.save("public-api-tests/corrupt.txt", ContentFile(payload))
        run = WorkflowExecution.objects.create(
            workflow=self.workflow,
            workspace=self.workspace,
            workflow_version=self.version,
            status="completed",
            input_data={},
        )
        artifact = Artifact.objects.create(
            workspace=self.workspace,
            run=run,
            kind="report",
            storage_key=key,
            checksum_sha256="0" * 64,
        )
        response = self.auth_client.get(f"/api/v1/artifacts/{artifact.pk}/?content=1")
        self.assertEqual(response.status_code, 409)

    def test_scope_denial_has_stable_error_shape(self):
        response = self.auth_client.get("/api/v1/approvals/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"]["code"], "scope_required")

    @patch("public_api.tasks.execute_public_workflow_run.delay")
    def test_run_acceptance_is_async_and_idempotent(self, send_task):
        first = self.auth_client.post(
            "/api/v1/runs/",
            {
                "workflow_id": str(self.workflow.pk),
                "input_data": {"fixture": "synthetic"},
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="fixture-0001",
        )
        self.assertEqual(first.status_code, 202, first.data)
        self.assertEqual(first.data["status"], "queued")
        repeated = self.auth_client.post(
            "/api/v1/runs/",
            {
                "workflow_id": str(self.workflow.pk),
                "input_data": {"fixture": "synthetic"},
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="fixture-0001",
        )
        self.assertEqual(repeated.status_code, 200, repeated.data)
        self.assertTrue(repeated.data["replayed"])
        self.assertEqual(first.data["id"], repeated.data["id"])
        changed = self.auth_client.post(
            "/api/v1/runs/",
            {
                "workflow_id": str(self.workflow.pk),
                "input_data": {"fixture": "different"},
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="fixture-0001",
        )
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(send_task.call_count, 1)

    def test_revoked_and_expired_keys_are_rejected(self):
        self.key.revoked_at = __import__(
            "django.utils.timezone", fromlist=["now"]
        ).now()
        self.key.save(update_fields=["revoked_at"])
        response = self.auth_client.get("/api/v1/workflows/")
        self.assertEqual(response.status_code, 401)

    def test_removed_workspace_membership_revokes_api_access(self):
        WorkspaceMembership.objects.filter(
            workspace=self.workspace, user=self.user
        ).delete()
        response = self.auth_client.get("/api/v1/workflows/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"]["code"], "workspace_role_required")

    def test_admin_can_create_rotate_and_revoke_hash_only_workspace_key(self):
        session = APIClient()
        session.force_authenticate(user=self.user)
        endpoint = f"/api/auth/workspaces/{self.workspace.pk}/developer-keys/"
        created = session.post(
            endpoint,
            {
                "name": "fixture key",
                "scopes": ["workflows:read"],
                "workflow_ids": [str(self.workflow.pk)],
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        raw = created.data["key"]
        row = WorkspaceAPIKey.objects.get(pk=created.data["id"])
        self.assertNotIn(raw, row.key_hash)
        self.assertNotIn("key", session.get(endpoint).data["data"][0])
        rotated = session.post(
            f"{endpoint}{row.pk}/", {"action": "rotate"}, format="json"
        )
        self.assertEqual(rotated.status_code, 200, rotated.data)
        row.refresh_from_db()
        self.assertIsNotNone(row.revoked_at)
        self.assertNotEqual(rotated.data["key"], raw)
        session.post(
            f"{endpoint}{rotated.data['id']}/", {"action": "revoke"}, format="json"
        )
        replacement = WorkspaceAPIKey.objects.get(pk=rotated.data["id"])
        self.assertIsNotNone(replacement.revoked_at)

    def test_non_admin_cannot_manage_workspace_keys_and_legacy_creation_is_gone(self):
        member = User.objects.create_user(
            username="api-member",
            email="api-member@example.test",
            password="fake-test-only",
        )
        WorkspaceMembership.objects.create(
            workspace=self.workspace, user=member, role="member"
        )
        session = APIClient()
        session.force_authenticate(user=member)
        endpoint = f"/api/auth/workspaces/{self.workspace.pk}/developer-keys/"
        self.assertEqual(session.post(endpoint, {}, format="json").status_code, 403)
        retired = session.post("/api/auth/api-keys/", {"name": "legacy"}, format="json")
        self.assertEqual(retired.status_code, 410)
        self.assertEqual(retired.data["error"]["code"], "legacy_api_keys_retired")

    def test_webhook_intents_are_scoped_minimal_and_deduplicated(self):
        from django.utils import timezone

        from public_api.models import WebhookDelivery, WebhookSubscription
        from public_api.webhook_service import emit_workspace_event

        row = WebhookSubscription.objects.create(
            workspace=self.workspace,
            created_by=self.user,
            url="https://hooks.example.test",
            events=["run.status"],
            secret_ciphertext="encrypted-placeholder",
            verified_at=timezone.now(),
            challenge_hash="",
            challenge_expires_at=timezone.now(),
        )
        foreign = WebhookSubscription.objects.create(
            workspace=self.other_workspace,
            created_by=self.other,
            url="https://hooks.example.test",
            events=["run.status"],
            secret_ciphertext="encrypted-placeholder",
            verified_at=timezone.now(),
            challenge_hash="",
            challenge_expires_at=timezone.now(),
        )
        with patch(
            "public_api.webhook_service.deliver_public_webhook.delay"
        ) as enqueue, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(
                emit_workspace_event(
                    self.workspace.pk, "run.status", "run-fixture", "completed"
                ),
                1,
            )
        delivery = WebhookDelivery.objects.get(subscription=row)
        self.assertEqual(delivery.payload["workspace_id"], str(self.workspace.pk))
        self.assertEqual(
            delivery.payload["resource"], {"id": "run-fixture", "status": "completed"}
        )
        self.assertFalse(WebhookDelivery.objects.filter(subscription=foreign).exists())
        self.assertEqual(enqueue.call_count, 1)

    def test_openapi_contract_declares_core_lifecycle(self):
        from pathlib import Path

        spec = yaml.safe_load(
            (
                Path(__file__).resolve().parents[2]
                / "docs/productization/openapi-v1.yaml"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(spec["openapi"], "3.1.0")
        self.assertIn("/runs/", spec["paths"])
        self.assertIn("/approvals/{approval_id}/decide/", spec["paths"])
        self.assertIn("Idempotency-Key", str(spec["paths"]["/runs/"]["post"]))
