"""
Cross-tenant API / WebSocket regression helpers.

Later phases add cases; this module defines the contract for fail-closed checks.
"""

from __future__ import annotations

from dataclasses import dataclass

from rest_framework.test import APIClient


@dataclass(frozen=True)
class TenantPair:
    user_a: object
    user_b: object
    workspace_a: object
    workspace_b: object


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def assert_foreign_object_hidden(response, *, allowed_statuses=(404, 403)):
    """IDOR responses must not leak foreign payloads via 200."""
    assert response.status_code in allowed_statuses, (
        f"expected {allowed_statuses}, got {response.status_code}: {getattr(response, 'data', None)}"
    )


# Placeholder registry — append path builders in later phases.
CROSS_TENANT_API_CASES: list[dict] = [
    # Example shape (not executed until wired):
    # {"name": "coordination_retrieve", "method": "get", "path_a": "...", "path_b": "..."},
]

CROSS_TENANT_WS_CASES: list[dict] = [
    # {"name": "session_subscribe", "path_template": "ws/session/{id}/"},
]
