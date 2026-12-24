from unittest.mock import Mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from agents.services.provider_circuit import ProviderCircuitOpen, call
from agents.task_scheduling import workspace_agent_queue


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "provider-circuit-tests",
        }
    },
    PROVIDER_CIRCUIT_FAILURE_THRESHOLD=2,
    PROVIDER_CIRCUIT_FAILURE_WINDOW_SECONDS=60,
    PROVIDER_CIRCUIT_COOLDOWN_SECONDS=5,
)
class ProviderCircuitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_opens_after_transient_failures_and_blocks_calls(self):
        operation = Mock(side_effect=TimeoutError())
        for _ in range(2):
            with self.assertRaises(TimeoutError):
                call("mock-provider", operation)
        with self.assertRaises(ProviderCircuitOpen):
            call("mock-provider", operation)
        self.assertEqual(operation.call_count, 2)

    def test_rate_limit_honors_retry_after_without_sleeping(self):
        result = call(
            "mock-429",
            lambda: {"status": "error", "status_code": 429, "retry_after": 17},
        )
        self.assertEqual(result["retry_after"], 17)
        with self.assertRaises(ProviderCircuitOpen):
            call("mock-429", Mock())

    def test_successful_half_open_probe_closes_circuit(self):
        operation = Mock(side_effect=ConnectionError())
        for _ in range(2):
            with self.assertRaises(ConnectionError):
                call("mock-recovery", operation)
        cache.set("provider-circuit:mock-recovery:open_until", 0, timeout=10)
        self.assertEqual(call("mock-recovery", lambda: "recovered"), "recovered")
        self.assertEqual(call("mock-recovery", lambda: "healthy"), "healthy")

    def test_workspace_queue_sharding_is_stable_and_bounded(self):
        first = workspace_agent_queue("workspace-a")
        self.assertEqual(workspace_agent_queue("workspace-a"), first)
        queues = {workspace_agent_queue(f"workspace-{index}") for index in range(20)}
        self.assertTrue(all(queue.startswith("agents_ws_") for queue in queues))
        self.assertGreater(len(queues), 1)
