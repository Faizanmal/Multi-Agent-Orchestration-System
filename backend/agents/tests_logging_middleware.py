import logging
from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from agents.logging_middleware import ErrorTrackingMiddleware, RequestLoggingMiddleware
from authentication.security_middleware import AuditLoggingMiddleware
from backend.monitoring import _model_bucket, _route_label


class SensitiveRequestLoggingTests(SimpleTestCase):
    def test_request_logger_never_emits_headers_query_or_body(self):
        request = RequestFactory().post(
            "/api/private/customer@example.org/?token=topsecret",
            {"email": "customer@example.org"},
        )
        request.META["HTTP_AUTHORIZATION"] = "Bearer topsecret"
        middleware = RequestLoggingMiddleware(lambda req: HttpResponse())
        with self.assertLogs(
            "agents.logging_middleware", level=logging.INFO
        ) as captured:
            middleware.process_request(request)
            middleware.process_response(request, HttpResponse())
        rendered = " ".join(captured.output)
        self.assertNotIn("topsecret", rendered)
        self.assertNotIn("customer@example.org", rendered)
        self.assertNotIn("Authorization", rendered)

    def test_exception_logger_records_type_without_error_contents(self):
        request = RequestFactory().get("/api/private/?email=customer@example.org")
        middleware = ErrorTrackingMiddleware(lambda req: HttpResponse())
        with self.assertLogs(
            "agents.logging_middleware", level=logging.ERROR
        ) as captured:
            middleware.process_exception(
                request, RuntimeError("customer@example.org secret=topsecret")
            )
        rendered = " ".join(captured.output)
        self.assertNotIn("customer@example.org", rendered)
        self.assertNotIn("topsecret", rendered)
        self.assertIn("RuntimeError", rendered)

    @override_settings(DEBUG=False)
    def test_audit_request_diagnostic_log_omits_identity_and_request_values(self):
        request = RequestFactory().get(
            "/api/private/customer@example.org/?token=topsecret"
        )
        request.user = AnonymousUser()
        request.META["REMOTE_ADDR"] = "203.0.113.8"
        request.META["HTTP_USER_AGENT"] = "customer-browser"
        middleware = AuditLoggingMiddleware(lambda req: HttpResponse())
        with self.assertLogs(
            "authentication.security_middleware", level=logging.INFO
        ) as captured:
            middleware(request)
        rendered = " ".join(captured.output)
        self.assertNotIn("topsecret", rendered)
        self.assertNotIn("customer@example.org", rendered)
        self.assertNotIn("203.0.113.8", rendered)
        self.assertNotIn("customer-browser", rendered)

    def test_metric_labels_use_route_templates_and_bounded_model_buckets(self):
        request = RequestFactory().get("/runs/8a2e15e0-08c4-44f2-80bc-5fce18651fac/")
        request.resolver_match = SimpleNamespace(route="runs/<uuid:pk>/")
        self.assertEqual(_route_label(request), "runs/<uuid:pk>/")
        with override_settings(GROQ_CONFIG={"MODEL": "approved-model"}):
            self.assertEqual(_model_bucket("approved-model"), "configured")
            self.assertEqual(_model_bucket("customer-supplied-model"), "other")
