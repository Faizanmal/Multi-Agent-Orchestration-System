from django.apps import apps
from django.test import SimpleTestCase, TestCase

from orchestration_contracts.domain import (
    DOMAIN_MAPPINGS,
    EXISTING_ROUTE_PREFIXES,
    ExecutionMode,
    live_writes_allowed,
)
from orchestration_contracts.policy import authorize_effect_execution


class DomainMappingTests(SimpleTestCase):
    def test_existing_mappings_resolve_to_installed_models(self):
        for mapping in DOMAIN_MAPPINGS:
            if mapping.persistence == "existing":
                model = apps.get_model(mapping.django_label)
                self.assertIsNotNone(model)

    def test_satellite_models_are_registered(self):
        for mapping in DOMAIN_MAPPINGS:
            if mapping.persistence == "satellite":
                model = apps.get_model(mapping.django_label)
                self.assertTrue(hasattr(model, "workspace"))

    def test_vertical_slice_reuses_known_route_prefixes(self):
        # Contract: do not invent greenfield public APIs for MVP wiring.
        self.assertIn("/workflow-builder/api/", EXISTING_ROUTE_PREFIXES)
        self.assertIn("/api/auth/", EXISTING_ROUTE_PREFIXES)


class PolicyGatewayTests(SimpleTestCase):
    def test_replay_blocks_live_writes(self):
        self.assertFalse(live_writes_allowed(ExecutionMode.REPLAY))
        decision = authorize_effect_execution(
            mode=ExecutionMode.REPLAY,
            is_write=True,
            approval_granted=True,
        )
        self.assertFalse(decision.allowed)
        self.assertIn("live_writes_blocked", decision.reason)

    def test_live_write_requires_approval(self):
        decision = authorize_effect_execution(
            mode=ExecutionMode.LIVE,
            is_write=True,
            approval_granted=False,
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "approval_required")

    def test_live_write_with_approval_allowed(self):
        decision = authorize_effect_execution(
            mode=ExecutionMode.LIVE,
            is_write=True,
            approval_granted=True,
        )
        self.assertTrue(decision.allowed)


class WorkflowExecutionCompatibilityTests(TestCase):
    def test_run_status_choices_cover_awaiting_approval_contract(self):
        # Existing WorkflowExecution statuses — document gap for awaiting_approval.
        from workflow_builder.models import WorkflowExecution

        statuses = {c[0] for c in WorkflowExecution.STATUS_CHOICES}
        self.assertIn("queued", statuses)
        self.assertIn("running", statuses)
        self.assertIn("failed", statuses)
        # Additive contract: awaiting_approval not yet on legacy model (Phase 03+).
        self.assertNotIn("awaiting_approval", statuses)
