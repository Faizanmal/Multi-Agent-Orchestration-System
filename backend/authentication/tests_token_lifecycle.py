import uuid
from datetime import timedelta

import jwt
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed

from authentication.models import RefreshToken
from authentication.services.jwt_service import (
    decode_access_token,
    generate_raw_refresh_token,
    hash_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)


@override_settings(
    JWT_SECRET="phase21-test-only-secret-key-at-least-32-bytes",
    JWT_REFRESH_SECRET="phase21-refresh-test-only-secret-key-at-least-32-bytes",
)
class TokenLifecycleRegressionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="token-test",
            email="token-test@example.test",
            password="fake-test-only",
        )

    def _refresh(self, raw, *, family=None, expires_at=None):
        values = {
            "user": self.user,
            "hashed_token": hash_refresh_token(raw),
            "expires_at": expires_at or timezone.now() + timedelta(days=1),
        }
        if family is not None:
            values["family"] = family
        return RefreshToken.objects.create(**values)

    def test_expired_access_and_refresh_tokens_are_rejected(self):
        from authentication.services.jwt_service import generate_access_token

        payload = jwt.decode(
            generate_access_token(self.user), options={"verify_signature": False}
        )
        payload["exp"] = int((timezone.now() - timedelta(seconds=5)).timestamp())
        expired_access = jwt.encode(
            payload, "phase21-test-only-secret-key-at-least-32-bytes", algorithm="HS256"
        )
        with self.assertRaises(AuthenticationFailed):
            decode_access_token(expired_access)

        raw = generate_raw_refresh_token()
        record = self._refresh(raw, expires_at=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(AuthenticationFailed):
            rotate_refresh_token(raw)
        record.refresh_from_db()
        self.assertFalse(record.is_active)
        self.assertEqual(record.revoke_reason, "expired")

    def test_revoked_refresh_reuse_revokes_the_entire_family(self):
        family = uuid.uuid4()
        raw = generate_raw_refresh_token()
        record = self._refresh(raw, family=family)
        sibling = self._refresh(generate_raw_refresh_token(), family=record.family)
        self.assertTrue(revoke_refresh_token(raw))
        with self.assertRaises(AuthenticationFailed):
            rotate_refresh_token(raw)
        sibling.refresh_from_db()
        self.assertFalse(sibling.is_active)
        self.assertEqual(sibling.revoke_reason, "theft_detected")
