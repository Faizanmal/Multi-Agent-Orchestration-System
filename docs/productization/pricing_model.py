"""Transparent pricing scenario calculator; supplied rates are assumptions, never vendor facts."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ENTITLEMENTS_SOURCE = ROOT / "backend" / "billing" / "usage.py"
PRICE_HYPOTHESES_USD = {"free": 0.0, "pro": 49.0, "premium": 199.0}
RATE_KEYS = (
    "model_usd_per_million_tokens",
    "tool_usd_per_call",
    "replay_compute_usd_per_minute",
    "storage_usd_per_gib_month",
    "seat_usd_per_month",
    "support_usd_per_hour",
)


def current_entitlements() -> dict[str, dict[str, int]]:
    """Read the actual literal backend policy, avoiding a duplicated quota table."""
    module = ast.parse(ENTITLEMENTS_SOURCE.read_text(encoding="utf-8"))
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "PLAN_ENTITLEMENTS"
            for target in node.targets
        ):
            result = ast.literal_eval(node.value)
            if not isinstance(result, dict):
                break
            return result
    raise RuntimeError(f"Could not read PLAN_ENTITLEMENTS from {ENTITLEMENTS_SOURCE}")


def estimate_monthly_cost(plan: str, usage: dict, rates: dict) -> dict:
    """Calculate modeled direct cost and contribution using explicit caller-supplied rates."""
    entitlements = current_entitlements()
    if plan not in entitlements:
        raise ValueError(f"Unknown plan: {plan}")
    missing = [key for key in RATE_KEYS if key not in rates]
    if missing:
        raise ValueError(f"Missing explicit rate inputs: {', '.join(missing)}")
    normalized_rates = {key: float(rates[key]) for key in RATE_KEYS}
    if any(value < 0 for value in normalized_rates.values()):
        raise ValueError("Rates must be nonnegative")
    cost_only_metrics = {"replay_compute_minutes", "storage_gib_month", "support_hours"}
    if float(usage.get("storage_gib_month", 0)) > 0 and "storage_bytes" not in usage:
        raise ValueError("storage_bytes is required to check the enforced stored-bytes cap")
    for metric, quantity in usage.items():
        if metric not in entitlements[plan] and metric not in cost_only_metrics:
            raise ValueError(f"Unknown usage metric: {metric}")
        if quantity < 0:
            raise ValueError(f"{metric} must be nonnegative")
        if metric in entitlements[plan] and quantity > entitlements[plan][metric]:
            raise ValueError(f"{metric}={quantity} exceeds {plan} entitlement {entitlements[plan][metric]}")
    stored_bytes = float(usage.get("storage_bytes", 0))
    if stored_bytes > entitlements[plan]["storage_bytes"]:
        raise ValueError(f"storage_bytes={stored_bytes} exceeds {plan} entitlement {entitlements[plan]['storage_bytes']}")

    tokens = float(usage.get("ai_tokens", 0))
    components = {
        "model": tokens / 1_000_000 * normalized_rates["model_usd_per_million_tokens"],
        "tools": float(usage.get("tool_invocations", 0)) * normalized_rates["tool_usd_per_call"],
        "replay_compute": float(usage.get("replay_compute_minutes", 0)) * normalized_rates["replay_compute_usd_per_minute"],
        "storage": float(usage.get("storage_gib_month", 0)) * normalized_rates["storage_usd_per_gib_month"],
        "seats": float(usage.get("seats", 0)) * normalized_rates["seat_usd_per_month"],
        "support": float(usage.get("support_hours", 0)) * normalized_rates["support_usd_per_hour"],
    }
    direct_cost = sum(components.values())
    price = PRICE_HYPOTHESES_USD[plan]
    return {
        "plan": plan,
        "price_hypothesis_usd_month": price,
        "modeled_direct_cost_usd_month": round(direct_cost, 6),
        "modeled_contribution_usd_month": round(price - direct_cost, 6),
        "components_usd": {key: round(value, 6) for key, value in components.items()},
        "rates_are_operator_supplied_assumptions": True,
        "not_a_quote_or_reconciled_cost": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", choices=sorted(PRICE_HYPOTHESES_USD), default="pro")
    parser.add_argument("--usage-json", required=True, help="Usage quantities JSON object")
    parser.add_argument("--rates-json", required=True, help="Explicit unit-rate JSON object")
    args = parser.parse_args()
    print(json.dumps(estimate_monthly_cost(args.plan, json.loads(args.usage_json), json.loads(args.rates_json)), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
