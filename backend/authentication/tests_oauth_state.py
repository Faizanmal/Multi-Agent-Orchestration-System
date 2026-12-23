import base64
import hashlib
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.test import TestCase
from django.utils import timezone

from authentication.models import OAuthState
from authentication.services import google_oauth_service


class OAuthStateSecurityTests(TestCase):
    def test_manipulated_and_replayed_state_are_rejected(self):
        with self.assertRaises(ValueError):
            google_oauth_service.handle_callback("auth-code", "manipulated-state")

        state = OAuthState.objects.create(
            state="one-time",
            provider="google",
            code_verifier="verifier-value",
            redirect_uri=google_oauth_service._callback_url(),
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        state.used = True
        state.save(update_fields=["used"])
        with self.assertRaises(ValueError):
            google_oauth_service.handle_callback("auth-code", state.state)

    @patch.object(OAuthState.objects, "create")
    def test_google_authorization_uses_s256_pkce(self, create_state):
        url, state = google_oauth_service.build_authorization_url()
        query = parse_qs(urlparse(url).query)
        self.assertEqual(query["state"], [state])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["nonce"], [create_state.call_args.kwargs["nonce"]])
        verifier = create_state.call_args.kwargs["code_verifier"]
        expected = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        self.assertEqual(query["code_challenge"], [expected])
