"""
Shared offline fixtures. Never use real provider keys or network side effects.
All fixture_* names are synthetic demo data (not personal/customer data).
"""

from __future__ import annotations

import hashlib
import json
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def fixture_workspace(db):
    from authentication.models import Workspace

    return Workspace.objects.create(name="Fixture Workspace A", slug="fixture-ws-a")


@pytest.fixture
def fixture_workspace_b(db):
    from authentication.models import Workspace

    return Workspace.objects.create(name="Fixture Workspace B", slug="fixture-ws-b")


@pytest.fixture
def fixture_user(db, django_user_model, fixture_workspace):
    from authentication.models import WorkspaceMembership

    user = django_user_model.objects.create_user(
        email="fixture.member.a@example.com",
        password="fixture-password-not-secret",
        username="fixture_member_a",
    )
    WorkspaceMembership.objects.create(
        workspace=fixture_workspace, user=user, role="member"
    )
    return user


@pytest.fixture
def fixture_user_b(db, django_user_model, fixture_workspace_b):
    from authentication.models import WorkspaceMembership

    user = django_user_model.objects.create_user(
        email="fixture.member.b@example.com",
        password="fixture-password-not-secret",
        username="fixture_member_b",
    )
    WorkspaceMembership.objects.create(
        workspace=fixture_workspace_b, user=user, role="member"
    )
    return user


@pytest.fixture
def fixture_admin(db, django_user_model, fixture_workspace):
    from authentication.models import WorkspaceMembership

    user = django_user_model.objects.create_user(
        email="fixture.admin.a@example.com",
        password="fixture-password-not-secret",
        username="fixture_admin_a",
    )
    WorkspaceMembership.objects.create(
        workspace=fixture_workspace, user=user, role="admin"
    )
    return user


@pytest.fixture
def mock_llm_provider(monkeypatch):
    """Deterministic offline model provider — no network."""

    class OfflineLLM:
        def generate(self, prompt: str, **kwargs):
            digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
            return {
                "text": f"fixture_response:{digest}",
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                "provider": "fixture_offline",
            }

    offline = OfflineLLM()
    return offline


@pytest.fixture
def mock_celery_task(monkeypatch):
    """Replace .delay/.apply_async with in-process call recording."""
    calls: list[dict] = []

    def _delay(*args, **kwargs):
        calls.append({"args": args, "kwargs": kwargs})
        result = MagicMock()
        result.id = "fixture-task-id"
        return result

    return calls, _delay


@pytest.fixture
def mock_stripe_webhook_event():
    """Recorded Stripe-like event fixture (not a live webhook)."""
    return {
        "id": "evt_fixture_1",
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": "sub_fixture_1",
                "status": "active",
                "customer": "cus_fixture_1",
            }
        },
    }


@pytest.fixture
def mock_storage_adapter(tmp_path):
    """Local sandbox storage — never cloud."""

    class LocalFixtureStorage:
        def __init__(self, root):
            self.root = root

        def put(self, key: str, data: bytes) -> str:
            path = self.root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return str(path)

        def get(self, key: str) -> bytes:
            return (self.root / key).read_bytes()

    return LocalFixtureStorage(tmp_path / "fixture_storage")


@pytest.fixture
def mock_tool_adapter():
    """Tool adapter that records intents; never performs live writes."""
    log: list[dict] = []

    class FixtureToolAdapter:
        def execute(self, *, method: str, payload: dict, dry_run: bool = True):
            entry = {
                "method": method,
                "payload": payload,
                "dry_run": dry_run,
                "digest": hashlib.sha256(
                    json.dumps(payload, sort_keys=True).encode()
                ).hexdigest(),
            }
            log.append(entry)
            if not dry_run:
                raise RuntimeError("fixture_adapter_refuses_live_writes")
            return {"ok": True, "mode": "dry_run", "digest": entry["digest"]}

    return log, FixtureToolAdapter()
