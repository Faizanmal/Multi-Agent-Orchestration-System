"""Stateless, write-denied public document demo using one synthetic fixture."""

from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .document_workflow import (
    SAMPLE_INVOICE,
    document_workflow_template,
    process_document,
)


class PublicDocumentDemoThrottle(AnonRateThrottle):
    scope = "public_document_demo"


@method_decorator(never_cache, name="dispatch")
class PublicDocumentDemoView(APIView):
    """Run only the bundled synthetic invoice through the real local parser.

    The endpoint accepts no body or upload, writes no DB records, has no
    connector credentials, and never creates an effect intent.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicDocumentDemoThrottle]

    def get(self, request):
        if not getattr(settings, "PUBLIC_DOCUMENT_DEMO_ENABLED", True):
            return Response(
                {
                    "available": False,
                    "message": "The sample demo is temporarily unavailable. You can still explore the product overview.",
                },
                status=503,
            )
        try:
            payload, result_status, elapsed_ms, digest = process_document(
                SAMPLE_INVOICE, "sample-invoice.txt", "text/plain"
            )
        except Exception:  # noqa: BLE001
            return Response(
                {
                    "available": False,
                    "message": "The sample workflow could not run. No successful result is available right now.",
                },
                status=503,
            )

        text_available = bool(payload.get("text"))
        return Response(
            {
                "available": True,
                "demo": True,
                "fixture": {
                    "filename": "sample-invoice.txt",
                    "synthetic": True,
                    "sha256": digest,
                },
                "run": {
                    "status": "completed" if text_available else "failed",
                    "result_status": result_status,
                    "duration_ms": elapsed_ms,
                    "schema": payload.get("schema", "invoice.v1"),
                    "fields": payload.get("fields", {}),
                    "issues": payload.get("issues", []),
                    "safety": payload.get("safety", {}),
                    "measurement": payload.get("measurement", {}),
                },
                "steps": [
                    {"id": "intake", "status": "completed"},
                    {
                        "id": "local_parse",
                        "status": "completed" if text_available else "failed",
                    },
                    {
                        "id": "field_review",
                        "status": "available" if text_available else "blocked",
                    },
                    {"id": "mock_export", "status": "preview_only"},
                ],
                "action_impact": {
                    "proposed_external_effects": 0,
                    "executed_external_effects": 0,
                    "write_denied": True,
                },
                "template": document_workflow_template(),
                "retention": "response_only_no_server_persistence",
            },
            status=200,
        )
