"""
Placeholder Locust module for optional performance jobs.

Not collected as pytest tests — locust is an optional dependency.
Import via: python -c "import tests.load_test"
"""

from __future__ import annotations

try:
    from locust import HttpUser, between, task
except ImportError:  # pragma: no cover - optional dep
    HttpUser = object  # type: ignore[misc, assignment]

    def between(*_a, **_k):  # type: ignore[no-redef]
        return None

    def task(fn=None, **_k):  # type: ignore[no-redef]
        if fn is None:
            return lambda f: f
        return fn


class SmokePlaceholderUser(HttpUser):
    wait_time = between(1, 2)

    @task
    def health(self):
        if not hasattr(self, "client"):
            return
        self.client.get("/health/")
