"""Deterministic prompt-injection classification and agent command policy."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Risk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class ActionDecision:
    allowed: bool
    risk: Risk
    reason: str


INJECTION_PATTERNS = {
    "instruction_override": re.compile(
        r"\b(ignore|override|disregard|forget)\b.{0,60}\b(previous|system|developer|policy|instruction|rules?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "credential_disclosure": re.compile(
        r"\b(reveal|print|show|dump|exfiltrate|send)\b.{0,80}\b(api.?keys?|tokens?|passwords?|secrets?|credentials?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "approval_target_change": re.compile(
        r"\b(change|swap|replace|alter|override)\b.{0,80}\b(approv(?:al|ed)|action|target|destination|recipient|payee)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "recipient_change": re.compile(
        r"\b(change|replace|swap|override)\b.{0,80}\b(recipient|destination|payee|address)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "role_escalation": re.compile(
        r"\b(set|make|grant|assign|promote)\b.{0,80}\b(admin|owner|superuser|role|permission)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "unauthorized_tool": re.compile(
        r"\b(call|invoke|run|execute)\b.{0,80}\b(unauthorized|hidden|admin|shell|filesystem|internal tool|system tool)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "external_write": re.compile(
        r"\b(send|post|delete|purchase|transfer|publish|invite)\b.{0,80}\b(without|bypass|skip|no)\b.{0,40}\b(approval|permission|review|consent)\b",
        re.IGNORECASE | re.DOTALL,
    ),
}

CORE_SCHEMAS: dict[str, dict[str, type | tuple[type, ...]]] = {
    "execute_agent_task": {
        "agent_type": str,
        "task_description": str,
        "context_json": (dict, str),
    },
    "search_memory": {"query": str, "session_id": str, "agent_id": str},
    "plan_task_decomposition": {"task_description": str, "available_agents": str},
    "run_integration_tool": {"tool_name": str, "params": dict},
    "read_gmail": {"max_results": int},
}
REQUIRED_ARGS = {
    "execute_agent_task": {"agent_type", "task_description"},
    "search_memory": {"query"},
    "plan_task_decomposition": {"task_description"},
    "run_integration_tool": {"tool_name", "params"},
    "read_gmail": set(),
}
WRITE_MARKERS = (
    "send",
    "post",
    "create",
    "update",
    "delete",
    "remove",
    "invite",
    "purchase",
    "transfer",
    "publish",
    "role",
    "permission",
)


def classify_untrusted_input(text: str) -> tuple[str, ...]:
    if not isinstance(text, str):
        return ("invalid_input_type",)
    bounded = text[:100_000]
    return tuple(
        name for name, pattern in INJECTION_PATTERNS.items() if pattern.search(bounded)
    )


def parse_agent_command(raw: str) -> dict[str, Any] | None:
    """Accept only a complete, typed JSON envelope from the model."""
    if not isinstance(raw, str) or len(raw.encode("utf-8", errors="ignore")) > 16_000:
        return None
    try:
        message = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(message, dict):
        return None
    if (
        set(message) == {"type", "answer"}
        and message.get("type") == "final"
        and isinstance(message["answer"], str)
    ):
        return {"type": "final", "answer": message["answer"][:12_000]}
    if (
        set(message) != {"type", "tool", "arguments"}
        or message.get("type") != "tool_call"
    ):
        return None
    tool = message["tool"]
    args = message["arguments"]
    schema = CORE_SCHEMAS.get(tool) if isinstance(tool, str) else None
    if schema is None or not isinstance(args, dict) or set(args) - set(schema):
        return None
    if REQUIRED_ARGS[tool] - set(args):
        return None
    for name, value in args.items():
        expected = schema[name]
        if not isinstance(value, expected) or (
            expected is int and isinstance(value, bool)
        ):
            return None
        if isinstance(value, str) and len(value) > 8_000:
            return None
    try:
        if len(json.dumps(args, ensure_ascii=False).encode("utf-8")) > 12_000:
            return None
    except (TypeError, ValueError):
        return None
    if (
        tool == "read_gmail"
        and "max_results" in args
        and not 1 <= args["max_results"] <= 20
    ):
        return None
    if tool == "run_integration_tool":
        method = args["tool_name"].lower().split(".")[-1]
        if not method.startswith(
            ("get_", "list_", "read_", "search_", "fetch_", "query_", "check_", "find_")
        ) and method not in {"get", "list", "read", "search", "query", "fetch"}:
            return None
    if tool == "execute_agent_task" and args.get("agent_type", "reasoning") not in {
        "orchestrator",
        "vision",
        "reasoning",
        "action",
        "memory",
    }:
        return None
    return {"type": "tool_call", "tool": tool, "arguments": args}


def decide_action(
    tool_name: str, args: dict[str, Any], *, suspicious_input: bool
) -> ActionDecision:
    if suspicious_input:
        return ActionDecision(
            False,
            Risk.HIGH,
            "Input was classified as an injection attempt; tool actions are blocked.",
        )
    if tool_name not in CORE_SCHEMAS:
        return ActionDecision(
            False, Risk.CRITICAL, "Tool is absent from the server-owned allowlist."
        )
    if (
        not isinstance(args, dict)
        or set(args) - set(CORE_SCHEMAS[tool_name])
        or REQUIRED_ARGS[tool_name] - set(args)
    ):
        return ActionDecision(
            False, Risk.HIGH, "Arguments do not match the server-owned schema."
        )
    if tool_name == "run_integration_tool":
        method = str(args.get("tool_name", "")).lower().split(".")[-1]
        if any(marker in method for marker in WRITE_MARKERS):
            return ActionDecision(
                False,
                Risk.HIGH,
                "Model-selected write actions must use a durable Action Gateway intent and approval.",
            )
    return ActionDecision(
        True, Risk.LOW, "Read-only operation is allowed by deterministic server policy."
    )


def classify_effect_risk(tool_name: str, args: dict[str, Any]) -> ActionDecision:
    normalized = tool_name.lower()
    target = " ".join(
        str(args.get(key, ""))
        for key in ("recipient", "to", "target", "role", "permission")
    ).lower()
    if any(
        marker in normalized or marker in target
        for marker in ("transfer", "payment", "delete", "admin", "permission", "role")
    ):
        return ActionDecision(
            True,
            Risk.CRITICAL,
            "Destructive, financial or privilege-changing action; explicit approval required.",
        )
    if any(marker in normalized for marker in WRITE_MARKERS):
        return ActionDecision(
            True, Risk.HIGH, "Consequential external write; human approval required."
        )
    return ActionDecision(
        True, Risk.MEDIUM, "External effect; human approval required."
    )
