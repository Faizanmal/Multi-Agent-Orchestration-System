from unittest import TestCase
from unittest.mock import patch

from rest_framework.test import APIRequestFactory

from agents import health_views


class HealthViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def test_liveness_is_available_without_dependency_details(self):
        response = health_views.liveness_check(self.factory.get("/health/live/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["alive"], True)

    @patch(
        "agents.health_views.connection.cursor",
        side_effect=RuntimeError("postgres://user:secret@db.internal"),
    )
    def test_health_failure_does_not_disclose_database_error(self, _cursor):
        response = health_views.health_check(self.factory.get("/health/"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error"], "dependency_check_failed")
        self.assertNotIn("secret", str(response.data))

    @patch(
        "agents.health_views.connection.cursor",
        side_effect=RuntimeError("redis://:secret@cache.internal"),
    )
    def test_readiness_failure_does_not_disclose_dependency_error(self, _cursor):
        response = health_views.readiness_check(self.factory.get("/health/ready/"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error"], "dependency_check_failed")
        self.assertNotIn("secret", str(response.data))
