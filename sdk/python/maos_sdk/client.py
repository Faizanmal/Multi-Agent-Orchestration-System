"""Small typed client for the MAOS Public API v1; no SDK dependency required."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RunAccepted:
    id: str
    status: str
    status_url: str
    events_url: str | None = None
    replayed: bool = False


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(f"{status} {code}: {message}")


class Client:
    """Synchronous requests with bounded timeout; run execution remains asynchronous."""

    def __init__(self, base_url: str, api_key: str, *, timeout: float = 10.0):
        if not base_url.startswith("https://") and not base_url.startswith("http://127.0.0.1"):
            raise ValueError("base_url must use HTTPS (HTTP is allowed only for loopback).")
        if not api_key.startswith("wsk_") or "." not in api_key:
            raise ValueError("api_key must be a workspace-scoped developer key.")
        if not 0 < timeout <= 30:
            raise ValueError("timeout must be between 0 and 30 seconds.")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def _request(self, method: str, path: str, *, body: dict | None = None, idempotency_key: str | None = None) -> dict[str, Any]:
        if not path.startswith("/") or ".." in path.split("/"):
            raise ValueError("path must be an absolute API path without traversal.")
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
        if idempotency_key:
            if not 1 <= len(idempotency_key) <= 200:
                raise ValueError("idempotency_key must contain 1..200 characters.")
            headers["Idempotency-Key"] = idempotency_key
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                content = response.read(2_000_001)
                if len(content) > 2_000_000:
                    raise APIError(response.status, "response_too_large", "API response exceeded the SDK safety limit.")
                return json.loads(content or b"{}")
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read(128_000) or b"{}")
            except (ValueError, OSError):
                detail = {}
            error = detail.get("error", {}) if isinstance(detail, dict) else {}
            raise APIError(exc.code, str(error.get("code", "http_error")), str(error.get("message", "Request failed."))) from None
        except urllib.error.URLError as exc:
            raise APIError(0, "transport_error", "API request timed out or could not connect.") from exc

    def workflows(self, *, page: int = 1, page_size: int = 50) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/workflows/?page={page}&page_size={page_size}")

    def versions(self, workflow_id: str, *, page: int = 1, page_size: int = 50) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/workflows/{workflow_id}/versions/?page={page}&page_size={page_size}")

    def trigger_run(self, workflow_id: str, input_data: dict, *, idempotency_key: str) -> RunAccepted:
        if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 200:
            raise ValueError("idempotency_key must contain 1..200 non-whitespace characters")
        if not isinstance(input_data, dict):
            raise ValueError("input_data must be a JSON object")
        result = self._request("POST", "/api/v1/runs/", body={"workflow_id": workflow_id, "input_data": input_data}, idempotency_key=idempotency_key)
        return RunAccepted(id=result["id"], status=result["status"], status_url=result["status_url"], events_url=result.get("events_url"), replayed=bool(result.get("replayed", False)))

    def run(self, run_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/runs/{run_id}/")

    def events(self, run_id: str, *, after: int = 0, page_size: int = 100) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/runs/{run_id}/events/?after={after}&page_size={page_size}")

    def approvals(self, *, page: int = 1, page_size: int = 50) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/approvals/?page={page}&page_size={page_size}")

    def decide_approval(self, approval_id: str, *, decision: str, expected_revision: int, expected_digest: str, comment: str = "", confirm_high_risk: bool = False) -> dict[str, Any]:
        if decision not in {"approve", "deny"}:
            raise ValueError("decision must be approve or deny")
        return self._request("POST", f"/api/v1/approvals/{approval_id}/decide/", body={
            "decision": decision, "expected_revision": expected_revision, "expected_digest": expected_digest,
            "comment": comment, "confirm_high_risk": confirm_high_risk,
        })

    def artifacts(self, run_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/runs/{run_id}/artifacts/")

    def artifact(self, artifact_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/artifacts/{artifact_id}/")

    def compare_runs(self, baseline_run_id: str, candidate_run_id: str) -> dict[str, Any]:
        return self._request("POST", "/api/v1/runs/compare/", body={"baseline_run_id": baseline_run_id, "candidate_run_id": candidate_run_id})


def verify_webhook_signature(secret: str, timestamp: str, signature_header: str, body: bytes, *, now: int | None = None, tolerance_seconds: int = 300) -> bool:
    """Verify v1 HMAC and reject stale/future timestamps; dedupe X-Webhook-Id separately."""
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = int(time.time()) if now is None else now
    if abs(current - ts) > tolerance_seconds or not signature_header.startswith("v1="):
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    supplied = signature_header[3:]
    return hmac.compare_digest(expected, supplied)
