from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from authentication.models import Workspace

from .models import Agent, AgentType, Session, Task, TaskStatus
from .task_scheduling import dispatch_pending_tasks


class DurableFairDispatchTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="dispatch-fixture")
        self.workspaces = [
            Workspace.objects.create(name=f"dispatch-{i}") for i in range(2)
        ]
        self.tasks_by_workspace = {}
        for workspace in self.workspaces:
            agent = Agent.objects.create(
                name="fixture-agent", type=AgentType.REASONING, owner=user
            )
            session = Session.objects.create(
                name="fixture-session", user=user, workspace=workspace
            )
            session.agents.add(agent)
            self.tasks_by_workspace[workspace.pk] = [
                Task.objects.create(
                    title=f"fixture-{index}",
                    description="synthetic",
                    task_type="test",
                    assigned_agent=agent,
                    created_by=user,
                    session=session,
                )
                for index in range(2)
            ]

    @patch("agents.tasks.execute_agent_task.apply_async")
    def test_dispatch_interleaves_workspaces_and_persists_claims(self, publish):
        sent = dispatch_pending_tasks(limit=4)
        self.assertEqual(sent, 4)
        published_ids = [call.kwargs["args"][0] for call in publish.call_args_list]
        ordered_workspace_ids = [
            str(Task.objects.get(pk=task_id).session.workspace_id)
            for task_id in published_ids
        ]
        self.assertEqual(len(set(ordered_workspace_ids)), 2)
        self.assertNotEqual(ordered_workspace_ids[0], ordered_workspace_ids[1])
        self.assertEqual(ordered_workspace_ids[0], ordered_workspace_ids[2])
        self.assertEqual(ordered_workspace_ids[1], ordered_workspace_ids[3])
        self.assertEqual(Task.objects.filter(status=TaskStatus.IN_PROGRESS).count(), 4)

    @patch(
        "agents.tasks.execute_agent_task.apply_async",
        side_effect=RuntimeError("broker down"),
    )
    def test_broker_failure_leaves_task_durable_and_pending(self, _publish):
        self.assertEqual(dispatch_pending_tasks(limit=1), 0)
        self.assertEqual(Task.objects.filter(status=TaskStatus.PENDING).count(), 4)
        self.assertEqual(Task.objects.filter(status=TaskStatus.IN_PROGRESS).count(), 0)
