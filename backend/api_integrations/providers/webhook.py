"""Generic outbound webhook integration provider."""

import json
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from ..models import APIIntegration
from .base import IntegrationProvider


class WebhookProvider(IntegrationProvider):
    provider_key = "webhook"
    display_name = "Webhook"
    default_endpoint = "https://example.com/webhook"
    auth_type = "none"

    @classmethod
    def detect(cls, integration: APIIntegration) -> bool:
        text = (
            f"{integration.name} {integration.description} {integration.type}".lower()
        )
        return "webhook" in text or integration.type == "Webhook"

    @classmethod
    def tool_definitions(cls) -> list[dict[str, Any]]:
        return [
            {
                "name": "webhook.post",
                "description": "POST JSON payload to the webhook URL",
                "parameters": {"payload": "object", "path": "string"},
            },
            {
                "name": "webhook.get",
                "description": "GET from the webhook/base URL",
                "parameters": {"path": "string"},
            },
        ]

    @classmethod
    def _url(cls, integration: APIIntegration, path: str = "") -> str:
        parsed = urlsplit(integration.endpoint or cls.default_endpoint)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Webhook endpoint must be credential-free HTTPS without query parameters."
            )
        normalized = path.strip("/")
        if any(
            part in {".", ".."} for part in normalized.replace("\\", "/").split("/")
        ):
            raise ValueError("Webhook path is invalid.")
        if any(ord(char) < 32 for char in normalized):
            raise ValueError("Webhook path is invalid.")
        quoted = quote(normalized, safe="/")
        return urlunsplit(
            (
                "https",
                parsed.netloc,
                parsed.path.rstrip("/") + ("/" + quoted if quoted else ""),
                "",
                "",
            )
        )

    @classmethod
    def _headers(cls, integration: APIIntegration) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **(integration.headers or {})}
        token = cls._token(integration)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        auth = cls._auth(integration)
        if auth.get("header_name") and auth.get("header_value"):
            headers[str(auth["header_name"])] = str(auth["header_value"])
        return headers

    @classmethod
    def test_connection(cls, integration: APIIntegration) -> dict[str, Any]:
        try:
            url = cls._url(integration)
            # Prefer HEAD/GET; many webhooks only accept POST — treat 405 as reachable
            from security.egress import safe_fetch

            status_code, _, _, _ = safe_fetch(
                url, headers=cls._headers(integration), timeout=5, max_bytes=64_000
            )
            if status_code in (200, 201, 202, 204, 401, 403, 405):
                return {
                    "status": "success",
                    "message": f"Endpoint reachable ({status_code})",
                    "data": {"status_code": status_code},
                }
            return {
                "status": "error",
                "message": "Endpoint returned an unsuccessful response.",
            }
        except Exception:  # noqa: BLE001
            return {
                "status": "error",
                "message": "Endpoint denied or unavailable by egress policy.",
            }

    @classmethod
    def execute_tool(
        cls, integration: APIIntegration, tool_name: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            path = params.get("path", "")
            url = cls._url(integration, path)
            headers = cls._headers(integration)
            from security.egress import safe_fetch

            if tool_name == "webhook.get":
                status_code, _, response_body, _ = safe_fetch(
                    url, headers=headers, timeout=5, max_bytes=256_000
                )
                try:
                    body = json.loads(response_body)
                except Exception:  # noqa: BLE001
                    body = {
                        "raw": response_body.decode("utf-8", errors="replace")[:2000]
                    }
                return {
                    "status": "success" if 200 <= status_code < 300 else "error",
                    "status_code": status_code,
                    "body": body,
                }

            if tool_name == "webhook.post":
                payload = params.get("payload")
                if payload is None:
                    payload = {k: v for k, v in params.items() if k != "path"}
                encoded = json.dumps(payload).encode("utf-8")
                status_code, _, response_body, _ = safe_fetch(
                    url,
                    headers=headers,
                    body=encoded,
                    method="POST",
                    timeout=5,
                    max_bytes=256_000,
                )
                try:
                    body = json.loads(response_body)
                except Exception:  # noqa: BLE001
                    body = {
                        "raw": response_body.decode("utf-8", errors="replace")[:2000]
                    }
                return {
                    "status": "success" if 200 <= status_code < 300 else "error",
                    "status_code": status_code,
                    "body": body,
                }

            return {"status": "error", "message": f"Unknown Webhook tool: {tool_name}"}
        except Exception:  # noqa: BLE001
            return {
                "status": "error",
                "message": "Webhook denied or failed by egress policy.",
            }
