import asyncio
from datetime import timedelta
from types import SimpleNamespace

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Agent, Message, Session, TaskPriority, TaskStatus
from .services.agent_coordinator import AgentCoordinator
from .services.analytics_dashboard import AnalyticsDashboard
from .services.workflow_engine import WorkflowEngine
from .services.workflow_orchestrator import (
    StepStatus,
    WorkflowExecution,
    WorkflowOrchestrator,
    WorkflowStep,
)


class WorkflowTaskPersistenceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="workflow-user",
            email="workflow@example.com",
            password="test-password",
        )
        self.agent = Agent.objects.create(
            name="Reasoning agent", type="reasoning", owner=self.user
        )
        self.orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
        self.execution = WorkflowExecution(
            workflow_id="test-workflow",
            workflow_name="Test workflow",
            user_id=str(self.user.pk),
            session_id=None,
            input_data={},
            steps={},
        )
        self.step = WorkflowStep(
            id="step-1",
            name="Analyze input",
            type="agent_task",
            agent_type="reasoning",
            config={},
        )

    def test_workflow_tasks_use_valid_schema_and_share_session(self):
        create_task = async_to_sync(self.orchestrator._create_task)
        first = create_task(self.step, self.agent, self.execution, "prompt")
        second = create_task(self.step, self.agent, self.execution, "prompt")

        self.assertEqual(first.task_type, "workflow_reasoning")
        self.assertEqual(first.status, TaskStatus.IN_PROGRESS)
        self.assertEqual(first.created_by, self.user)
        self.assertEqual(first.session_id, second.session_id)
        self.assertEqual(Session.objects.filter(user=self.user).count(), 1)

    def test_failed_workflow_task_persists_error_without_unknown_model_field(self):
        task = async_to_sync(self.orchestrator._create_task)(
            self.step, self.agent, self.execution, "prompt"
        )

        self.orchestrator._update_task_failed(task, "model unavailable")
        task.refresh_from_db()

        self.assertEqual(task.status, TaskStatus.FAILED)
        self.assertEqual(task.output_data, {"error": "model unavailable"})

    def test_chat_task_uses_task_schema_and_allowed_priority(self):
        session = Session.objects.create(name="Chat", user=self.user)
        message = Message.objects.create(
            session=session, sender=self.user, content="Analyze this"
        )
        coordinator = AgentCoordinator.__new__(AgentCoordinator)
        coordinator.session = session

        task = coordinator._create_agent_task(self.agent, message)

        self.assertEqual(task.task_type, "reasoning_message_processing")
        self.assertIn(task.priority, TaskPriority.values)
        self.assertEqual(task.created_by, self.user)


class SessionEndpointTests(TestCase):
    def test_session_routes_create_and_scope_sessions_and_agents(self):
        user_model = get_user_model()
        owner = user_model.objects.create_user(
            username="session-owner",
            email="session-owner@example.com",
            password="test-password",
        )
        other_user = user_model.objects.create_user(
            username="session-other",
            email="session-other@example.com",
            password="test-password",
        )
        agent = Agent.objects.create(name="Owned agent", type="reasoning", owner=owner)
        foreign_agent = Agent.objects.create(
            name="Foreign agent", type="reasoning", owner=other_user
        )
        client = APIClient()
        client.force_authenticate(user=owner)

        created = client.post(
            "/agents/api/sessions/", {"name": "My session"}, format="json"
        )
        self.assertEqual(created.status_code, 201)
        session_id = created.data["id"]

        added = client.post(
            f"/agents/api/sessions/{session_id}/add_agent/",
            {"agent_id": str(agent.id)},
            format="json",
        )
        self.assertEqual(added.status_code, 200)
        self.assertEqual(len(added.data["agents"]), 1)

        rejected = client.post(
            f"/agents/api/sessions/{session_id}/add_agent/",
            {"agent_id": str(foreign_agent.id)},
            format="json",
        )
        self.assertEqual(rejected.status_code, 404)

        client.force_authenticate(user=other_user)
        hidden = client.get(f"/agents/api/sessions/{session_id}/")
        self.assertEqual(hidden.status_code, 404)


class DashboardOwnershipTests(TestCase):
    def test_workspace_dashboard_only_counts_requesting_users_records(self):
        user_model = get_user_model()
        owner = user_model.objects.create_user(
            username="analytics-owner",
            email="analytics-owner@example.com",
            password="test-password",
        )
        other = user_model.objects.create_user(
            username="analytics-other",
            email="analytics-other@example.com",
            password="test-password",
        )
        Agent.objects.create(name="Owner agent", type="reasoning", owner=owner)
        Agent.objects.create(name="Other agent", type="reasoning", owner=other)

        dashboard = AnalyticsDashboard()
        user_id = str(owner.pk)
        since = timezone.now() - timedelta(days=7)
        overview = dashboard._get_system_overview(user_id, since)
        health = dashboard._get_system_health(user_id)

        self.assertEqual(overview["agents"]["total"], 1)
        self.assertEqual(health["database_health"]["total_records"]["agents"], 1)


class WorkflowExecutionReliabilityTests(TestCase):
    def test_independent_workflow_steps_run_concurrently(self):
        orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
        execution = WorkflowExecution(
            workflow_id="parallel-test",
            workflow_name="Parallel test",
            user_id="user-id",
            session_id=None,
            input_data={},
            steps={
                step_id: WorkflowStep(
                    id=step_id,
                    name=step_id,
                    type="agent_task",
                    agent_type="reasoning",
                    config={},
                )
                for step_id in ("first", "second")
            },
        )
        active = 0
        peak_active = 0

        async def execute_step(step, workflow_execution, callback=None):
            nonlocal active, peak_active
            active += 1
            peak_active = max(peak_active, active)
            await asyncio.sleep(0.01)
            active -= 1
            step.status = StepStatus.COMPLETED

        orchestrator._execute_step = execute_step
        async_to_sync(orchestrator._execute_workflow_steps)(execution)

        self.assertEqual(peak_active, 2)
        self.assertIsNone(execution.error)

    def test_missing_template_keeps_original_error_and_cleans_up(self):
        orchestrator = WorkflowOrchestrator.__new__(WorkflowOrchestrator)
        orchestrator.active_workflows = {}

        with self.assertRaisesRegex(ValueError, "not found"):
            async_to_sync(orchestrator.execute_workflow)(
                "missing-template", {}, "user-id"
            )

        self.assertEqual(orchestrator.active_workflows, {})


class WorkflowEnginePersistenceTests(TestCase):
    def test_task_record_uses_owned_session_and_persists_failure(self):
        user = get_user_model().objects.create_user(
            username="engine-user",
            email="engine-user@example.com",
            password="test-password",
        )
        session = Session.objects.create(name="Engine run", user=user)
        agent = Agent.objects.create(name="Engine agent", type="reasoning", owner=user)
        engine = WorkflowEngine.__new__(WorkflowEngine)
        step = SimpleNamespace(step_id="analyze")
        context = {"user_id": str(user.pk), "session_id": str(session.pk)}

        task = engine._create_workflow_task(
            step,
            {},
            "analysis",
            "Analyze the request",
            {},
            {"content": "hello"},
            agent,
            context,
        )
        engine._finalize_workflow_task(task.pk, {"success": False, "error": "failed"})
        task.refresh_from_db()

        self.assertEqual(task.session, session)
        self.assertEqual(task.created_by, user)
        self.assertEqual(task.status, TaskStatus.FAILED)
        self.assertEqual(task.output_data, {"error": "failed"})
