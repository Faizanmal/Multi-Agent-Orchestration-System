"""Deterministic, evidence-labelled comparison of recorded effect intents."""

from __future__ import annotations

from .provenance import canonical_hash

SCHEMA_VERSION = 1
MASKED = {
    "[REDACTED]",
    "[REDACTED_EMAIL]",
    "[REDACTED_NUMBER]",
    "***",
    "[MASKED]",
    None,
}
WRITE_ACTIONS = (
    "create",
    "update",
    "delete",
    "send",
    "post",
    "write",
    "insert",
    "remove",
)
SUPPORTED_PROVIDERS = {
    "crm",
    "salesforce",
    "hubspot",
    "slack",
    "gmail",
    "mcp",
    "plugin",
    "webhook",
    "notion",
}


def _canonical(value):
    if isinstance(value, dict):
        return {
            str(k): _canonical(v)
            for k, v in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, list):
        items = [_canonical(v) for v in value]
        return sorted(items, key=lambda item: repr(item))
    return value


def _flatten(value, prefix=""):
    out = {}
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            out.update(_flatten(child, path))
    else:
        out[prefix or "value"] = value
    return out


def _masked(value):
    return not isinstance(value, (dict, list)) and value in MASKED


def _intent(row, source):
    if not isinstance(row, dict):
        return None
    payload = row.get("canonical_payload") or row.get("payload") or {}
    if not payload and isinstance(row.get("params"), dict):
        payload = {"params": row["params"], "target": row.get("target")}
    tool = str(row.get("method") or row.get("tool") or row.get("integration") or "")
    provider = str(
        row.get("provider")
        or row.get("integration_key")
        or tool.split(".", 1)[0]
        or "unknown"
    )
    action = str(
        row.get("action") or (tool.split(".", 1)[-1] if tool else "unknown")
    ).lower()
    params = payload.get("params", payload) if isinstance(payload, dict) else {}
    target = payload.get("target") if isinstance(payload, dict) else None
    target = target or row.get("target") or params.get("id") or params.get("record_id")
    account = row.get("account") or row.get("connection_ref") or "unknown"
    if provider.lower() not in SUPPORTED_PROVIDERS or not any(
        word in action for word in WRITE_ACTIONS
    ):
        return {
            "unknown": True,
            "provider": provider,
            "action": action,
            "target": str(target or "unknown"),
            "source": source,
        }
    if (
        target is None
        or account in (None, "", "unknown")
        or not isinstance(params, dict)
    ):
        return {
            "unknown": True,
            "provider": provider,
            "action": action,
            "target": str(target or "unknown"),
            "source": source,
        }
    return {
        "key": (provider, str(account), str(target), action),
        "provider": provider,
        "account": str(account),
        "target": str(target),
        "action": action,
        "fields": _canonical(params),
        "source": source,
        "step": row.get("workflow_node_id") or row.get("step_id"),
        "artifact": row.get("source_artifact") or row.get("artifact_id"),
        "risk": row.get("risk_level", "unknown"),
        "approval": row.get("approval_required", True),
    }


def _rows(manifest):
    rows = manifest.get("effect_intents") or manifest.get("proposed_effects") or []
    return [
        _intent(
            row,
            (
                "confirmed_from_recorded_effect_intents"
                if "effect_intents" in manifest
                else "inferred_from_text"
            ),
        )
        for row in rows
    ]


def compare_manifests(baseline, candidate):
    """Compare immutable manifests only; all ambiguous/unmatched identities remain UNKNOWN."""
    if baseline.get("manifest_schema") != candidate.get("manifest_schema"):
        return {
            "schema_version": SCHEMA_VERSION,
            "status": "unknown",
            "reason": "incompatible_manifest_schema",
            "effects": [],
        }
    left, right = _rows(baseline), _rows(candidate)
    left_by = {row["key"]: row for row in left if row and not row.get("unknown")}
    right_by = {row["key"]: row for row in right if row and not row.get("unknown")}
    unknown_left = [row for row in left if row and row.get("unknown")]
    unknown_right = [row for row in right if row and row.get("unknown")]
    consumed_unknown = set()
    effects = []
    for key in sorted(set(left_by) | set(right_by)):
        a, b = left_by.get(key), right_by.get(key)
        if a is None or b is None:
            row = b or a
            unknown_matches = unknown_right if a else unknown_left
            match_index = next(
                (
                    i
                    for i, other in enumerate(unknown_matches)
                    if i not in consumed_unknown
                    and other["provider"] == row["provider"]
                    and other["action"] == row["action"]
                    and other.get("target") == row.get("target")
                ),
                None,
            )
            status = (
                "unknown" if match_index is not None else ("added" if b else "removed")
            )
            if match_index is not None:
                consumed_unknown.add(match_index)
            fields = []
        else:
            af, bf = _flatten(a["fields"]), _flatten(b["fields"])
            fields = []
            unknown = False
            for field in sorted(set(af) | set(bf)):
                before, after = af.get(field), bf.get(field)
                masked = (
                    _masked(before)
                    or _masked(after)
                    or field not in af
                    or field not in bf
                )
                if masked:
                    unknown = True
                    fields.append(
                        {
                            "field": field,
                            "before": "UNKNOWN",
                            "after": "UNKNOWN",
                            "status": "unknown",
                        }
                    )
                elif before != after:
                    fields.append(
                        {
                            "field": field,
                            "before": before,
                            "after": after,
                            "status": "modified",
                        }
                    )
            status = "unknown" if unknown else ("modified" if fields else "unchanged")
            row = b
        fields = [
            {
                **f,
                "before": "UNKNOWN" if _masked(f.get("before")) else f.get("before"),
                "after": "UNKNOWN" if _masked(f.get("after")) else f.get("after"),
            }
            for f in fields
        ]
        effects.append(
            {
                "status": status,
                "provider": row["provider"],
                "account": row.get("account", "unknown"),
                "target": row.get("target", "unknown"),
                "action": row["action"],
                "fields": fields,
                "risk": row.get("risk", "unknown"),
                "approval_needed": row.get("approval", True),
                "evidence": row.get("source"),
                "confidence": (
                    "unverifiable_due_to_missing_fixture"
                    if status == "unknown" and row.get("source") == "inferred_from_text"
                    else row.get("source")
                ),
                "step": row.get("step"),
                "artifact": row.get("artifact"),
            }
        )
    for row in [x for x in left + right if x and x.get("unknown")]:
        group = unknown_left if row in unknown_left else unknown_right
        if group is unknown_right and group.index(row) in consumed_unknown:
            continue
        effects.append(
            {
                "status": "unknown",
                "provider": row["provider"],
                "account": "unknown",
                "target": "unknown",
                "action": row["action"],
                "fields": [],
                "risk": "unknown",
                "approval_needed": "unknown",
                "evidence": "unverifiable_due_to_missing_fixture",
                "step": None,
                "artifact": None,
            }
        )
    counts = {
        name: sum(1 for item in effects if item["status"] == name)
        for name in ("added", "removed", "modified", "unchanged", "unknown")
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "complete",
        "effects": effects,
        "counts": counts,
        "destructive_risk_count": sum(
            1
            for item in effects
            if item["action"].startswith("delete") or item["risk"] == "high"
        ),
        "baseline_target_count": len(left_by),
        "candidate_target_count": len(right_by),
        "comparison_hash": canonical_hash(
            {"baseline": baseline, "candidate": candidate, "schema": SCHEMA_VERSION}
        ),
        "execution_claim": "proposed effects only; executed actions are reported separately",
    }
