"""Base class for third-party integration providers."""

import logging
import time
from abc import ABC, abstractmethod
from typing import Any

from ..models import APICallResult, APIIntegration


class IntegrationProvider(ABC):
    """Each provider implements real API calls for one service (Gmail, Slack, etc.)."""

    provider_key: str = ""
    display_name: str = ""
    default_endpoint: str = ""
    auth_type: str = "api_key"

    @classmethod
    @abstractmethod
    def detect(cls, integration: APIIntegration) -> bool:
        """Return True if this provider handles the given integration."""

    @classmethod
    @abstractmethod
    def tool_definitions(cls) -> list[dict[str, Any]]:
        """Tool schemas exposed to agents (name, description, parameters)."""

    @classmethod
    @abstractmethod
    def test_connection(cls, integration: APIIntegration) -> dict[str, Any]:
        """Verify credentials and API access."""

    @classmethod
    @abstractmethod
    def execute_tool(
        cls, integration: APIIntegration, tool_name: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Run a namespaced tool, e.g. gmail.read_inbox."""

    @classmethod
    def sub_agents(cls) -> list[dict[str, Any]]:
        """Sub-agent definitions created when this integration is connected."""
        return [
            {
                "name": f"{cls.display_name} Reader",
                "type": "action",
                "capabilities": [f"{cls.provider_key}.read"],
                "role": "reader",
            },
            {
                "name": f"{cls.display_name} Analyst",
                "type": "reasoning",
                "capabilities": [f"{cls.provider_key}.analyze"],
                "role": "analyst",
            },
            {
                "name": f"{cls.display_name} Writer",
                "type": "action",
                "capabilities": [f"{cls.provider_key}.write"],
                "role": "writer",
            },
        ]

    @classmethod
    def log_call(
        cls,
        integration: APIIntegration,
        status: str,
        response_time: float,
        response_data: dict | None = None,
        error_message: str = "",
        request_data: dict | None = None,
    ) -> None:
        APICallResult.objects.create(
            integration=integration,
            status=status,
            response_time=response_time,
            response_data=response_data,
            error_message=error_message,
            request_data=request_data or {},
        )
        integration.total_calls += 1
        if status == "success":
            prev = integration.avg_response_time or 0
            integration.avg_response_time = (
                prev * (integration.total_calls - 1) + response_time
            ) / integration.total_calls
            integration.success_rate = (
                integration.success_rate * (integration.total_calls - 1) + 100
            ) / integration.total_calls
        integration.save(
            update_fields=["total_calls", "avg_response_time", "success_rate"]
        )

    @classmethod
    def timed_execute(
        cls, integration: APIIntegration, tool_name: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        start = time.time()
        secrets_to_mask = _collect_secret_values(integration.get_auth_data() or {})
        try:
            from agents.services.provider_circuit import call

            result = call(
                f"{cls.provider_key}:{integration.pk}",
                lambda: cls.execute_tool(integration, tool_name, params),
            )
            result = _redact(result, secrets_to_mask)
            elapsed = (time.time() - start) * 1000
            status = "success" if result.get("status") == "success" else "error"
            cls.log_call(
                integration,
                status,
                elapsed,
                response_data=_provider_diagnostics(result),
                error_message=(
                    "Provider call returned an error." if status == "error" else ""
                ),
                request_data={"tool": tool_name, "parameter_count": len(params)},
            )
            # Bounded dimensions only; never include workspace/user/account IDs.
            logging.getLogger("api_integrations.provider").info(
                "provider_call provider=%s status=%s duration_ms=%.2f",
                cls.provider_key,
                status,
                elapsed,
            )
            return result
        except Exception as e:  # noqa: BLE001
            elapsed = (time.time() - start) * 1000
            safe_error = f"Provider request failed ({type(e).__name__})."
            cls.log_call(
                integration,
                "error",
                elapsed,
                error_message=safe_error,
                request_data={"tool": tool_name, "parameter_count": len(params)},
            )
            logging.getLogger("api_integrations.provider").warning(
                "provider_call provider=%s status=error error_type=%s duration_ms=%.2f",
                cls.provider_key,
                type(e).__name__,
                elapsed,
            )
            return {
                "status": "error",
                "message": safe_error,
                **(
                    {"retry_after": int(e.retry_after)}
                    if getattr(e, "retry_after", None) is not None
                    else {}
                ),
            }

    @classmethod
    def _auth(cls, integration: APIIntegration) -> dict[str, Any]:
        return integration.get_auth_data() or {}

    @classmethod
    def _token(cls, integration: APIIntegration) -> str:
        auth = cls._auth(integration)
        for key in ("api_key", "bearer_token", "access_token", "token"):
            if auth.get(key):
                return str(auth[key])
        return ""


def _redact(value, secrets_to_mask):
    """Remove credential values recursively from persisted and returned provider data."""
    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if _is_sensitive_name(str(key))
                else _redact(item, secrets_to_mask)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item, secrets_to_mask) for item in value]
    if isinstance(value, str):
        for secret in secrets_to_mask:
            value = value.replace(secret, "[REDACTED]")
        return value
    return value


def _is_sensitive_name(name):
    lowered = name.lower()
    return any(
        marker in lowered
        for marker in (
            "token",
            "secret",
            "password",
            "api_key",
            "authorization",
            "cookie",
            "credential",
        )
    )


def _provider_diagnostics(result):
    if not isinstance(result, dict):
        return {"result_type": type(result).__name__}
    summary = {"status": result.get("status", "unknown")}
    for field in ("status_code", "provider_code"):
        value = result.get(field)
        if isinstance(value, (str, int)) and len(str(value)) <= 64:
            summary[field] = value
    retry_after = result.get("retry_after")
    if isinstance(retry_after, (str, int, float)):
        summary["retry_after"] = min(max(float(retry_after), 0), 300)
    return summary


def _collect_secret_values(value, key=""):
    values = []
    if isinstance(value, dict):
        for child_key, child in value.items():
            values.extend(_collect_secret_values(child, str(child_key)))
    elif isinstance(value, list):
        for child in value:
            values.extend(_collect_secret_values(child, key))
    elif key and _is_sensitive_name(key) and isinstance(value, (str, int, float)):
        raw = str(value)
        if len(raw) >= 4:
            values.append(raw)
    return values
