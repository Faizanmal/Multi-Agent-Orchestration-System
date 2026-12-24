"""Staging-only, no-live-provider load profiles for the product API.

Set LOADTEST_TARGET_URL, LOADTEST_ALLOWED_HOSTS (exact hostnames only),
LOADTEST_ENV=local|staging, LOADTEST_BEARER_TOKEN and LOADTEST_WORKSPACE_ID.
Never point this harness at production or a third-party provider.
"""

from __future__ import annotations

import os
import uuid
from urllib.parse import urlparse

try:
    from locust import HttpUser, between, task
    from locust.exception import StopUser
except ImportError:  # pragma: no cover - Locust is an optional test dependency
    HttpUser = object  # type: ignore[misc, assignment]
    StopUser = RuntimeError  # type: ignore[misc, assignment]

    def between(*_args, **_kwargs):  # type: ignore[no-redef]
        return None

    def task(fn=None, **_kwargs):  # type: ignore[no-redef]
        if callable(fn):
            return fn
        return lambda callback: callback


TARGET_URL = os.getenv("LOADTEST_TARGET_URL", "http://127.0.0.1:8000").rstrip("/")
SCENARIO = os.getenv("LOADTEST_SCENARIO", "concurrent_workflows")
ALLOWED_SCENARIOS = {
    "concurrent_workflows",
    "reconnect_storm",
    "large_run_timeline",
    "provider_throttling",
    "slow_database",
    "stripe_event_spike",
}


class ProductLoadUser(HttpUser):
    """Authenticated API traffic and controlled test-proxy fault profiles."""

    host = TARGET_URL
    wait_time = between(0.1, 0.5)

    def on_start(self):
        parsed = urlparse(TARGET_URL)
        target_host = (parsed.hostname or "").lower()
        allowed_hosts = {
            host.strip().lower()
            for host in os.getenv(
                "LOADTEST_ALLOWED_HOSTS", "127.0.0.1,localhost"
            ).split(",")
            if host.strip()
        }
        environment = os.getenv("LOADTEST_ENV", "local").lower()
        if environment not in {"local", "staging"}:
            raise StopUser(
                "LOADTEST_ENV must be local or staging; production tests are disabled"
            )
        if parsed.scheme not in {"http", "https"} or target_host not in allowed_hosts:
            raise StopUser(
                "Target host is not an exact match for LOADTEST_ALLOWED_HOSTS"
            )
        if environment == "local" and target_host not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            raise StopUser("Local load profile can target loopback hosts only")
        if any(label in {"prod", "production"} for label in target_host.split(".")):
            raise StopUser("Production hostnames are denied")
        if SCENARIO not in ALLOWED_SCENARIOS:
            raise StopUser("Unknown LOADTEST_SCENARIO")

        token = os.getenv("LOADTEST_BEARER_TOKEN", "")
        workspace_id = os.getenv("LOADTEST_WORKSPACE_ID", "")
        if not token or not workspace_id:
            raise StopUser("Provide a synthetic staging token and workspace ID")
        self.client.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "X-Workspace-ID": workspace_id,
                "User-Agent": "orchestration-load-test/phase-25",
            }
        )

        for name in (
            "LOADTEST_CASE_PATH",
            "LOADTEST_TIMELINE_PATH",
            "LOADTEST_FAULT_PROXY_PATH",
        ):
            path = os.getenv(name, "")
            if path and (not path.startswith("/") or path.startswith("//")):
                raise StopUser(
                    f"{name} must be a relative path on the allowlisted host"
                )
        if SCENARIO == "large_run_timeline" and not os.getenv("LOADTEST_TIMELINE_PATH"):
            raise StopUser(
                "Set LOADTEST_TIMELINE_PATH to a seeded run inspector endpoint"
            )
        if SCENARIO in {
            "provider_throttling",
            "slow_database",
            "stripe_event_spike",
        } and not os.getenv("LOADTEST_FAULT_PROXY_PATH"):
            raise StopUser(
                "Fault profiles require a test-only fault proxy path on the allowlisted staging host"
            )

    @task(4)
    def list_documents(self):
        if SCENARIO not in {"concurrent_workflows", "reconnect_storm"}:
            return
        with self.client.get(
            "/workflow-builder/api/documents/",
            name="/workflow-builder/api/documents/ [list/snapshot]",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(
                    f"document snapshot returned HTTP {response.status_code}"
                )

    @task(2)
    def submit_synthetic_document(self):
        if SCENARIO != "concurrent_workflows":
            return
        with self.client.post(
            "/workflow-builder/api/documents/",
            json={"sample": True},
            headers={"Idempotency-Key": f"load-{uuid.uuid4()}"},
            name="/workflow-builder/api/documents/ [synthetic intake]",
            catch_response=True,
        ) as response:
            if response.status_code not in {200, 201}:
                response.failure(
                    f"synthetic intake returned HTTP {response.status_code}"
                )
            else:
                response.success()

    @task(3)
    def reconnect_snapshot(self):
        if SCENARIO != "reconnect_storm":
            return
        case_path = os.getenv("LOADTEST_CASE_PATH", "")
        target = case_path or "/workflow-builder/api/documents/"
        with self.client.get(
            target,
            name=f"{target} [resume snapshot]",
            headers={"Cache-Control": "no-cache"},
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(
                    f"resume snapshot returned HTTP {response.status_code}"
                )

    @task(3)
    def read_large_timeline(self):
        if SCENARIO != "large_run_timeline":
            return
        path = os.environ["LOADTEST_TIMELINE_PATH"]
        with self.client.get(
            path, name="[seeded] run timeline page", catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"timeline returned HTTP {response.status_code}")

    @task(1)
    def inject_dependency_fault(self):
        fault_scenarios = {"provider_throttling", "slow_database", "stripe_event_spike"}
        if SCENARIO not in fault_scenarios:
            return
        path = os.environ["LOADTEST_FAULT_PROXY_PATH"]
        # This is a locally owned staging proxy only. It must use mock providers
        # and a fake Stripe signing secret; it never calls a real vendor API.
        with self.client.post(
            path,
            json={"scenario": SCENARIO, "synthetic": True, "external_writes": False},
            name=f"[test proxy] {SCENARIO}",
            catch_response=True,
        ) as response:
            if response.status_code in {200, 202, 204}:
                response.success()
            else:
                response.failure(f"fault proxy returned HTTP {response.status_code}")


SmokePlaceholderUser = ProductLoadUser
