"""Deterministic, fail-closed workspace policy evaluation."""

from __future__ import annotations

import fnmatch
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .domain import ExecutionMode, live_writes_allowed

RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
DESTRUCTIVE_PARTS = ("delete", "destroy", "purge", "remove", "drop", "revoke", "cancel")
META_FIELDS = {"target", "resource", "id", "record_id", "estimated_cost", "region"}


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    reason: str
    policy_version: str = "none"
    rule_id: str | None = None
    requires_approval: bool = False
    approver_roles: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["approver_roles"] = list(self.approver_roles)
        result["evidence"] = list(self.evidence)
        return result


def is_destructive(tool: str, action: str = "") -> bool:
    value = f"{tool}.{action}".lower()
    return any(part in value for part in DESTRUCTIVE_PARTS)


def action_context(
    *,
    tool: str,
    params: dict[str, Any],
    provider: str | None = None,
    region: str | None = None,
    risk_level: str = "medium",
    action: str = "write",
) -> dict[str, Any]:
    resource = params.get(
        "target",
        params.get(
            "resource", params.get("id", params.get("record_id", params.get("url")))
        ),
    )
    fields = sorted(str(key) for key in params if key not in META_FIELDS)
    return {
        "tool": tool,
        "provider": provider or (tool.split(".", 1)[0] if "." in tool else ""),
        "resource": str(resource or "unknown"),
        "fields": fields,
        "region": str(region or params.get("region") or "unknown"),
        "risk_level": risk_level,
        "spend": params.get("estimated_cost", 0),
        "action": action,
        "method": str(params.get("method", "")),
    }


def validate_policy_rules(rules: Any, constraints: Any) -> None:
    if not isinstance(rules, list) or not rules:
        raise ValueError(
            "At least one explicit allow or deny rule is required; default is deny."
        )
    if not isinstance(constraints, dict):
        raise ValueError("constraints must be an object.")
    allowed_constraints = {
        "allowed_providers",
        "allowed_regions",
        "max_spend",
        "denied_tools",
        "deny_destructive",
    }
    if set(constraints) - allowed_constraints:
        raise ValueError("Unknown policy constraint key.")
    for key in ("allowed_providers", "allowed_regions", "denied_tools"):
        if key in constraints and (
            not isinstance(constraints[key], list)
            or any(not isinstance(v, str) or not v for v in constraints[key])
        ):
            raise ValueError(f"{key} must be a list of non-empty strings.")
    if "max_spend" in constraints:
        _decimal(constraints["max_spend"])
    if "deny_destructive" in constraints and not isinstance(
        constraints["deny_destructive"], bool
    ):
        raise ValueError("deny_destructive must be a boolean.")
    ids: set[str] = set()
    allowed_rule_keys = {
        "id",
        "effect",
        "providers",
        "tools",
        "resources",
        "fields",
        "regions",
        "max_spend",
        "max_risk",
        "allow_destructive",
        "approver_roles",
    }
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) - allowed_rule_keys:
            raise ValueError(
                "Each rule must be an object using only supported typed fields."
            )
        rule_id, effect = rule.get("id"), rule.get("effect")
        if not isinstance(rule_id, str) or not rule_id.strip() or rule_id in ids:
            raise ValueError("Rule IDs must be unique non-empty strings.")
        ids.add(rule_id)
        if effect not in {"allow", "deny"}:
            raise ValueError("Rule effect must be allow or deny.")
        if effect == "allow" and any(
            not rule.get(key)
            for key in (
                "providers",
                "tools",
                "resources",
                "fields",
                "max_risk",
                "approver_roles",
            )
        ):
            raise ValueError(
                "Allow rules must explicitly name providers, tools, resources, fields, a max_risk, and approver_roles."
            )
        for key in (
            "providers",
            "tools",
            "resources",
            "fields",
            "regions",
            "approver_roles",
        ):
            if key in rule and (
                not isinstance(rule[key], list)
                or any(not isinstance(v, str) or not v for v in rule[key])
            ):
                raise ValueError(f"{key} must be a list of non-empty strings.")
        if "max_spend" in rule:
            _decimal(rule["max_spend"])
        if rule.get("max_risk", "critical") not in RISK_ORDER:
            raise ValueError("max_risk must be low, medium, high, or critical.")
        if "allow_destructive" in rule and not isinstance(
            rule["allow_destructive"], bool
        ):
            raise ValueError("allow_destructive must be a boolean.")
        if any(
            role not in {"admin", "member"} for role in rule.get("approver_roles", [])
        ):
            raise ValueError("approver_roles may contain admin and member only.")


def _decimal(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Spend limit must be a finite non-negative decimal.") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError("Spend limit must be a finite non-negative decimal.")
    return amount


def _matches(values: list[str], candidate: str) -> bool:
    return not values or any(
        fnmatch.fnmatchcase(candidate.casefold(), pattern.casefold())
        for pattern in values
    )


def _matches_rule(rule: dict[str, Any], action: dict[str, Any]) -> tuple[bool, str]:
    for key, candidate in (
        ("providers", action["provider"]),
        ("tools", action["tool"]),
        ("resources", action["resource"]),
        ("regions", action["region"]),
    ):
        if key in rule and not _matches(rule[key], candidate):
            return False, f"{key}_outside_rule"
    if "fields" in rule and not all(
        _matches(rule["fields"], field) for field in action["fields"]
    ):
        return False, "fields_outside_rule"
    if RISK_ORDER[action["risk_level"]] > RISK_ORDER[rule.get("max_risk", "critical")]:
        return False, "risk_above_rule_limit"
    if "max_spend" in rule and action["spend"] > _decimal(rule["max_spend"]):
        return False, "spend_above_rule_limit"
    return True, "matched"


def evaluate_policy(
    policy: dict[str, Any] | None, action: dict[str, Any]
) -> PolicyDecision:
    """Evaluate one action against an immutable ruleset. Absent policy denies."""
    version = str((policy or {}).get("version", "none"))
    if not policy or not isinstance(policy.get("rules"), list):
        return PolicyDecision(
            False,
            "no_active_policy_default_deny",
            version,
            evidence=("no_active_policy",),
        )
    try:
        tool = str(action.get("tool", ""))
        provider = str(
            action.get("provider", tool.split(".", 1)[0] if "." in tool else "")
        )
        resource = str(action.get("resource") or "unknown")
        region = str(action.get("region") or "unknown")
        fields = action.get("fields", [])
        risk_level = str(action.get("risk_level", "unknown"))
        if risk_level not in RISK_ORDER:
            return PolicyDecision(
                False,
                "unknown_risk_default_deny",
                version,
                evidence=("risk_level_missing_or_unknown",),
            )
        spend = _decimal(action.get("spend", 0))
        if (
            not tool
            or not provider
            or not isinstance(fields, list)
            or any(not isinstance(v, str) for v in fields)
        ):
            return PolicyDecision(
                False,
                "incomplete_action_context_default_deny",
                version,
                evidence=("action_context_incomplete",),
            )
        normalized = {
            "tool": tool,
            "provider": provider,
            "resource": resource,
            "region": region,
            "fields": fields,
            "risk_level": risk_level,
            "spend": spend,
        }
    except (ValueError, TypeError):
        return PolicyDecision(
            False,
            "invalid_action_context_default_deny",
            version,
            evidence=("action_context_invalid",),
        )

    constraints = (
        policy.get("constraints") if isinstance(policy.get("constraints"), dict) else {}
    )
    if constraints.get("allowed_providers") and not _matches(
        constraints["allowed_providers"], provider
    ):
        return PolicyDecision(
            False,
            "provider_restricted",
            version,
            evidence=("workspace_provider_allowlist",),
        )
    if constraints.get("allowed_regions") and not _matches(
        constraints["allowed_regions"], region
    ):
        return PolicyDecision(
            False,
            "region_restricted",
            version,
            evidence=("workspace_region_allowlist",),
        )
    if tool in constraints.get("denied_tools", []):
        return PolicyDecision(
            False,
            "tool_explicitly_denied",
            version,
            evidence=("workspace_denied_tools",),
        )
    if "max_spend" in constraints and spend > _decimal(constraints["max_spend"]):
        return PolicyDecision(
            False,
            "workspace_spend_limit_exceeded",
            version,
            evidence=("workspace_spend_ceiling",),
        )

    rules = policy["rules"]
    for rule in rules:
        if rule.get("effect") != "deny":
            continue
        matches, reason = _matches_rule(rule, normalized)
        if matches:
            return PolicyDecision(
                False, "explicit_deny_rule", version, rule.get("id"), evidence=(reason,)
            )

    matched_allow = None
    for rule in rules:
        if rule.get("effect") != "allow":
            continue
        matches, _ = _matches_rule(rule, normalized)
        if matches:
            matched_allow = rule
            break
    if not matched_allow:
        return PolicyDecision(
            False,
            "no_matching_allow_rule_default_deny",
            version,
            evidence=("no_allow_rule_matched",),
        )
    destructive = is_destructive(tool, str(action.get("method", "")))
    if (
        destructive
        and constraints.get("deny_destructive", True)
        and not matched_allow.get("allow_destructive", False)
    ):
        return PolicyDecision(
            False,
            "destructive_action_denied",
            version,
            matched_allow["id"],
            evidence=("destructive_grant_required",),
        )
    roles = tuple(matched_allow.get("approver_roles", ["admin", "member"]))
    is_write = action.get("action", "write") == "write"
    return PolicyDecision(
        True,
        "allow_rule_matched",
        version,
        matched_allow["id"],
        requires_approval=is_write,
        approver_roles=roles,
        evidence=("matching_allow_rule", "workspace_constraints_satisfied"),
    )


def merge_constraints(
    inherited: dict[str, Any] | None, local: dict[str, Any] | None
) -> dict[str, Any]:
    """Apply child constraints without letting a workspace relax template limits."""
    inherited, local = inherited or {}, local or {}
    result: dict[str, Any] = {}
    for key in ("allowed_providers", "allowed_regions"):
        parent, child = inherited.get(key), local.get(key)
        if parent and child:
            result[key] = sorted(set(parent) & set(child))
        elif parent or child:
            result[key] = list(parent or child)
    result["denied_tools"] = sorted(
        set(inherited.get("denied_tools", [])) | set(local.get("denied_tools", []))
    )
    limits = [
        _decimal(v)
        for v in (inherited.get("max_spend"), local.get("max_spend"))
        if v is not None
    ]
    if limits:
        result["max_spend"] = str(min(limits))
    result["deny_destructive"] = inherited.get("deny_destructive", True) or local.get(
        "deny_destructive", True
    )
    return result


def evaluate_workspace_action(
    workspace_id, action: dict[str, Any], *, version_id=None
) -> PolicyDecision:
    from .product_control import feature_enabled

    if not feature_enabled("policy_gates", workspace_id):
        return PolicyDecision(
            False,
            "Policy gates are paused for this workspace; effects fail closed.",
            "disabled",
            evidence=("feature_flag_disabled",),
        )
    from .models import PolicyVersion

    query = PolicyVersion.objects.filter(workspace_id=workspace_id)
    version = (
        query.filter(pk=version_id).first()
        if version_id
        else query.filter(status="active").first()
    )
    if not version or (version_id and version.status not in {"active", "draft"}):
        return PolicyDecision(
            False,
            "no_active_policy_default_deny",
            "none",
            evidence=("no_active_policy",),
        )
    policy = {
        "version": version.policy_version,
        "rules": version.rules,
        "constraints": merge_constraints(
            version.inherited_constraints, version.constraints
        ),
    }
    decision = evaluate_policy(policy, action)
    if version.status == "draft" and decision.allowed:
        return PolicyDecision(
            False,
            "draft_policy_not_enforced",
            version.policy_version,
            decision.rule_id,
            decision.requires_approval,
            decision.approver_roles,
            decision.evidence + ("draft_preview_only",),
        )
    return decision


def record_policy_evaluation(
    *,
    workspace_id,
    action,
    decision,
    run=None,
    run_id=None,
    actor=None,
    workflow=None,
    workflow_version=None,
    workflow_revision=None,
):
    from .models import PolicyEvaluation

    values = {
        "workspace_id": workspace_id,
        "actor": actor,
        "workflow_revision": workflow_revision,
        "policy_version": decision.policy_version[:160],
        "tool": str(action.get("tool", "unknown"))[:160],
        "provider": str(action.get("provider", "unknown"))[:100],
        "resource": str(action.get("resource", "unknown"))[:512],
        "fields": action.get("fields", [])[:100],
        "action": str(action.get("action", "unknown"))[:16],
        "risk_level": str(action.get("risk_level", "unknown"))[:16],
        "decision": decision.as_dict(),
    }
    if run is not None:
        values["run"] = run
        if workflow is None:
            values["workflow"] = run.workflow
        if workflow_version is None:
            values["workflow_version"] = run.workflow_version
    elif run_id is not None:
        values["run_id"] = run_id
    if workflow_version is not None:
        values["workflow_version"] = workflow_version
    if workflow is not None:
        values["workflow"] = workflow
    return PolicyEvaluation.objects.create(**values)


def authorize_effect_execution(
    *, mode: ExecutionMode, is_write: bool, approval_granted: bool
) -> PolicyDecision:
    if is_write and not live_writes_allowed(mode):
        return PolicyDecision(False, f"live_writes_blocked_for_mode:{mode}")
    if is_write and not approval_granted:
        return PolicyDecision(False, "approval_required")
    return PolicyDecision(True, "ok")
