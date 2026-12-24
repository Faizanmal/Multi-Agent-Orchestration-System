"""Regression coverage for browser refresh-cookie authentication."""

import hashlib

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from authentication.models import RefreshToken
from authentication.services.jwt_service import issue_token_pair


@override_settings(
    JWT_SECRET="cookie-test-access-secret-at-least-32-bytes-long",
    JWT_REFRESH_SECRET="cookie-test-refresh-secret-at-least-32-bytes-long",
    CORS_ALLOWED_ORIGINS=["https://app.example.test"],
    DEBUG=False,
)
class BrowserRefreshCookieTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cookie-test",
            email="cookie-test@example.test",
            password="fake-test-only",
        )
        self.tokens = issue_token_pair(self.user, provider="password")
        self.client = APIClient()
        self.client.cookies["maos_refresh"] = self.tokens["refresh_token"]

    def test_refresh_rotates_http_only_cookie_without_json_refresh_token(self):
        response = self.client.post(
            "/api/auth/refresh/",
            {},
            format="json",
            HTTP_ORIGIN="https://app.example.test",
            HTTP_X_AUTH_TRANSPORT="cookie",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("access_token", response.data)
        self.assertNotIn("refresh_token", response.data)
        cookie = response.cookies["maos_refresh"]
        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertNotEqual(cookie.value, self.tokens["refresh_token"])

    def test_unapproved_origin_cannot_rotate_refresh_cookie(self):
        response = self.client.post(
            "/api/auth/refresh/",
            {},
            format="json",
            HTTP_ORIGIN="https://attacker.example",
            HTTP_X_AUTH_TRANSPORT="cookie",
        )
        self.assertEqual(response.status_code, 403)
        old = RefreshToken.objects.get(hashed_token__isnull=False)
        self.assertTrue(old.is_active)

    def test_websocket_ticket_is_short_lived_and_stored_by_hash(self):
        response = self.client.post(
            "/api/auth/websocket-ticket/",
            {},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.tokens['access_token']}",
        )
        self.assertEqual(response.status_code, 201, response.data)
        ticket = response.data["ticket"]
        self.assertEqual(response.data["expires_in"], 30)
        key = hashlib.sha256(ticket.encode("ascii")).hexdigest()
        self.assertEqual(cache.get(f"ws-ticket:{key}"), str(self.user.pk))
        self.assertIsNone(cache.get(f"ws-ticket:{ticket}"))


@override_settings(JWT_SECRET="cookie-test-access-secret-at-least-32-bytes-long")
class WebSocketTicketMiddlewareTests(TransactionTestCase):
    def test_ticket_is_one_use_and_jwt_query_parameter_is_rejected(self):
        from authentication.jwt_auth import WebSocketJWTAuthMiddleware
        from authentication.services.jwt_service import generate_access_token

        user = get_user_model().objects.create_user(
            username="ws-ticket-user",
            email="ws-ticket@example.test",
            password="fake-test-only",
        )
        ticket = "test-only-one-time-ticket"
        digest = hashlib.sha256(ticket.encode("ascii")).hexdigest()
        cache.set(f"ws-ticket:{digest}", str(user.pk), timeout=30)
        observed = []

        async def capture(scope, receive, send):
            observed.append(scope["user"])

        async def receive():
            return {}

        async def send(message):
            return None

        middleware = WebSocketJWTAuthMiddleware(capture)
        scope = {"type": "websocket", "query_string": f"ticket={ticket}".encode()}
        async_to_sync(middleware)(scope, receive, send)
        self.assertEqual(observed[-1].pk, user.pk)
        async_to_sync(middleware)(scope, receive, send)
        self.assertFalse(observed[-1].is_authenticated)

        legacy_scope = {
            "type": "websocket",
            "query_string": f"token={generate_access_token(user)}".encode(),
        }
        async_to_sync(middleware)(legacy_scope, receive, send)
        self.assertFalse(observed[-1].is_authenticated)
