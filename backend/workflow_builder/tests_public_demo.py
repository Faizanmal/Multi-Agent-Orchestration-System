from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory

from .document_views import DocumentWorkflowCase
from .public_demo import PublicDocumentDemoThrottle, PublicDocumentDemoView


class PublicDocumentDemoTests(TestCase):
    @override_settings(PUBLIC_DOCUMENT_DEMO_ENABLED=True)
    @patch.object(PublicDocumentDemoThrottle, "allow_request", return_value=True)
    def test_runs_synthetic_fixture_without_database_writes_or_effects(self, _throttle):
        request = APIRequestFactory().get("/workflow-builder/public-demo/invoice/")
        response = PublicDocumentDemoView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["demo"])
        self.assertEqual(response.data["run"]["status"], "completed")
        self.assertEqual(
            response.data["run"]["fields"]["vendor"]["value"], "Cedar Peak Supplies"
        )
        self.assertEqual(response.data["run"]["fields"]["total"]["value"], "$70.50")
        self.assertEqual(
            response.data["action_impact"],
            {
                "proposed_external_effects": 0,
                "executed_external_effects": 0,
                "write_denied": True,
            },
        )
        self.assertEqual(
            response.data["retention"], "response_only_no_server_persistence"
        )
        self.assertEqual(DocumentWorkflowCase.objects.count(), 0)
        self.assertNotIn("source_base64", str(response.data))

    @override_settings(PUBLIC_DOCUMENT_DEMO_ENABLED=False)
    @patch.object(PublicDocumentDemoThrottle, "allow_request", return_value=True)
    def test_disabled_or_unavailable_demo_returns_a_truthful_fallback(self, _throttle):
        request = APIRequestFactory().get("/workflow-builder/public-demo/invoice/")
        response = PublicDocumentDemoView.as_view()(request)

        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.data["available"])
        self.assertNotIn("run", response.data)

    @patch.object(PublicDocumentDemoThrottle, "allow_request", return_value=True)
    def test_uploads_are_not_accepted_by_anonymous_demo(self, _throttle):
        request = APIRequestFactory().post(
            "/workflow-builder/public-demo/invoice/", {"file": "ignored"}
        )
        response = PublicDocumentDemoView.as_view()(request)
        self.assertEqual(response.status_code, 405)
