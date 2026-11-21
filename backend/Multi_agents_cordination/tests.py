from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from agents.models import Agent

from .models import AgentCoordinationSession
from .views import CoordinationSessionViewSet


class CoordinationOwnershipTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(
            username="owner", email="owner@example.com", password="test-password"
        )
        self.other = user_model.objects.create_user(
            username="other", email="other@example.com", password="test-password"
        )
        self.session = AgentCoordinationSession.objects.create(
            name="Private session", user=self.owner
        )
        self.agent = Agent.objects.create(
            name="Private agent", type="reasoning", owner=self.owner
        )
        self.factory = APIRequestFactory()

    def request(self, method, action, data=None, session=None):
        view = CoordinationSessionViewSet.as_view({method: action})
        request = getattr(self.factory, method)("/", data=data, format="json")
        force_authenticate(request, user=self.other)
        return view(request, pk=(session or self.session).pk)

    def test_other_user_cannot_read_or_delete_session(self):
        response = self.request("get", "retrieve")
        self.assertEqual(response.status_code, 404)

        response = self.request("delete", "destroy")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            AgentCoordinationSession.objects.filter(pk=self.session.pk).exists()
        )

    def test_other_user_cannot_read_history_or_run_with_foreign_agent(self):
        for action in ("interactions", "metrics"):
            response = self.request("get", action)
            self.assertEqual(response.status_code, 404)

        own_session = AgentCoordinationSession.objects.create(
            name="Other user's session", user=self.other
        )
        response = self.request(
            "post",
            "coordinate_agents",
            {"agent_ids": [str(self.agent.pk)], "task": "Run private agent"},
            session=own_session,
        )
        self.assertEqual(response.status_code, 404)
