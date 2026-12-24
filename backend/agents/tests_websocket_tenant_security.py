"""Static regression guards for websocket tenant predicates (no external services)."""

import ast
import unittest
from pathlib import Path

CONSUMER_SOURCE = Path(__file__).with_name("consumers.py").read_text(encoding="utf-8")
ROUTING_SOURCE = Path(__file__).with_name("routing.py").read_text(encoding="utf-8")
TREE = ast.parse(CONSUMER_SOURCE)


def method_source(class_name, method_name):
    cls = next(
        node
        for node in TREE.body
        if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    method = next(
        node
        for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == method_name
    )
    return ast.get_source_segment(CONSUMER_SOURCE, method)


class WebsocketTenantAuthorizationTests(unittest.TestCase):
    def test_all_registered_groups_have_authorization_regression_targets(self):
        for route in ("ws/session/", "agents/user/", "agents/agent/", "run/"):
            with self.subTest(route=route):
                self.assertIn(route, ROUTING_SOURCE)

    def test_session_group_binds_principal_and_selected_workspace(self):
        connect = method_source("SessionConsumer", "connect")
        lookup = method_source("SessionConsumer", "get_owned_session")
        self.assertIn(
            "get_billing_workspace(self.user.pk, selected_workspace_id)", connect
        )
        self.assertIn(
            "self.get_owned_session(self.session_id, self.user.pk, self.workspace_id)",
            connect,
        )
        self.assertIn("user_id=user_id", lookup)
        self.assertIn("workspace_id=workspace_id", lookup)
        self.assertIn("is_active=True", lookup)

    def test_user_and_agent_groups_bind_to_authenticated_owner(self):
        user_connect = method_source("UserConsumer", "connect")
        agent_lookup = method_source("AgentConsumer", "get_agent_info")
        self.assertIn("str(self.user.pk) != self.user_id", user_connect)
        self.assertIn("owner_id=self.user.pk", agent_lookup)

    def test_run_wakeup_channel_is_workspace_and_owner_scoped(self):
        connect = method_source("RunConsumer", "connect")
        lookup = method_source("RunConsumer", "get_owned_run")
        self.assertIn(
            "self.get_owned_run(self.run_id, self.user.pk, workspace_id)", connect
        )
        self.assertIn("workflow__user_id=user_id", lookup)
        self.assertIn("workspace_id__in=memberships.values_list", lookup)


if __name__ == "__main__":
    unittest.main()
