"""Safe run capture. Hashes establish byte integrity, not output truth."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime


def canonical_hash(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def event_hash(event, previous_hash):
    material = {
        "run": str(event.run_id),
        "sequence": event.sequence,
        "type": event.event_type,
        "payload": event.payload,
        "created_at": event.created_at.isoformat(),
        "previous": previous_hash,
    }
    return canonical_hash(material)


def verify_event_chain(events):
    previous = ""
    for event in events:
        if event.previous_hash != previous or event.integrity_hash != event_hash(
            event, previous
        ):
            return False
        previous = event.integrity_hash
    return True


def scrub(value):
    secret = re.compile(
        r"(secret|token|password|authorization|api[_-]?key|credential|cookie|session|email|phone|chain[_-]?of[_-]?thought|internal[_-]?reasoning)",
        re.IGNORECASE,
    )
    if isinstance(value, dict):
        return {
            str(k): ("[REDACTED]" if secret.search(str(k)) else scrub(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str):
        value = re.sub(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", value
        )
        value = re.sub(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/-]+=*", r"\1[REDACTED]", value)
        return re.sub(r"\b\d{10,16}\b", "[REDACTED_NUMBER]", value)
    return value


def evaluate_replay_fidelity(manifest, fixtures=None, current_schema=1, now=None):
    """State exactly whether dependencies are replayable without making writes."""
    if int(manifest.get("manifest_schema", 0)) != current_schema:
        return {"status": "incompatible_schema", "dependencies": [], "writes": False}
    fixtures = fixtures or {}
    now = now or datetime.now(UTC)
    results = []
    for dependency in manifest.get("dependencies", []):
        fixture = fixtures.get(dependency.get("id"))
        if not fixture:
            state = (
                "unsupported_live_dependency"
                if dependency.get("availability") == "unsupported_live_dependency"
                else "missing_fixture"
            )
        elif not fixture.get("allowlisted") or not fixture.get("consented"):
            state = "fixture_not_authorized"
        elif (
            fixture.get("expires_at")
            and datetime.fromisoformat(fixture["expires_at"]) <= now
        ):
            state = "expired_fixture"
        else:
            state = fixture.get("fidelity", "redacted_fixture")
        results.append({"id": dependency.get("id"), "status": state})
    statuses = {item["status"] for item in results}
    inventory_complete = bool(
        manifest.get("dependency_inventory", {}).get("complete", False)
    )
    overall = (
        "ready_with_fixtures"
        if inventory_complete
        and results
        and statuses <= {"exact_fixture", "redacted_fixture", "synthetic_fixture"}
        else (
            "incompatible_schema" if "incompatible_schema" in statuses else "incomplete"
        )
    )
    return {
        "status": overall,
        "inventory_complete": inventory_complete,
        "dependencies": results,
        "writes": False,
    }


def capture_run_manifest(run):
    from .models import Artifact, EffectIntent, RunManifest

    if hasattr(run, "manifest"):
        return run.manifest
    workflow_version = run.workflow_version
    version_snapshot = {
        "schema_version": workflow_version.schema_version if workflow_version else None,
        "version_number": workflow_version.version_number if workflow_version else None,
        "nodes": workflow_version.nodes_snapshot if workflow_version else None,
        "edges": workflow_version.edges_snapshot if workflow_version else None,
        "variables": workflow_version.variables_snapshot if workflow_version else None,
        "settings": workflow_version.settings_snapshot if workflow_version else None,
    }
    safe_log = scrub((run.output_data or {}).get("_execution_log", []))
    dependencies = []
    for index, entry in enumerate(safe_log):
        provider = entry.get("provider") if isinstance(entry, dict) else None
        dependencies.append(
            {
                "id": f"step-{index}",
                "provider": provider or "local_workflow_step",
                "model": entry.get("model") if isinstance(entry, dict) else None,
                "availability": (
                    "unsupported_live_dependency" if provider else "simulated"
                ),
                "fidelity": (
                    "live response not captured"
                    if provider
                    else "workflow output recorded"
                ),
            }
        )
    artifacts = list(Artifact.objects.filter(run=run).order_by("created_at"))
    effects = list(EffectIntent.objects.filter(run=run).order_by("created_at"))
    manifest = {
        "manifest_schema": 1,
        "run_id": str(run.pk),
        "workspace_id": str(run.workspace_id),
        "workflow": {
            "id": str(run.workflow_id),
            "version_id": (
                str(run.workflow_version_id) if run.workflow_version_id else None
            ),
            "version_hash": canonical_hash(version_snapshot),
            "snapshot": scrub(version_snapshot),
        },
        "input": {
            "sha256": canonical_hash(scrub(run.input_data)),
            "value": scrub(run.input_data),
        },
        "execution": {
            "mode": run.execution_mode,
            "status": run.status,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "output": scrub(run.output_data),
            "output_hash": canonical_hash(scrub(run.output_data)),
            "error": scrub(run.error_message),
            "token_cost_evidence": "available only when present in sanitized step log; provider spend is not inferred",
        },
        "versions": {
            "policy": "unavailable",
            "tool_registry": "unavailable",
            "prompt_template": "unavailable unless recorded by step",
        },
        "dependency_inventory": {
            "complete": False,
            "source": "sanitized step log and recorded effect intents",
            "unknowns": [
                "provider calls not represented in the run log",
                "tool registry schema version",
                "upstream data changes",
            ],
        },
        "nondeterminism": {
            "clock": "timestamps recorded",
            "randomness": "unsupported unless workflow output records seed",
            "provider_responses": "not captured; live dependencies marked unsupported",
            "upstream_data": "not snapshotted unless an artifact hash is present",
        },
        "dependencies": dependencies
        or [
            {
                "id": "workflow",
                "availability": "synthetic_or_local",
                "fidelity": "recorded run output",
            }
        ],
        "artifacts": [
            {
                "id": str(a.pk),
                "kind": a.kind,
                "sha256": a.checksum_sha256,
                "provenance_url": f"/workflow-builder/api/executions/{run.pk}/inspector/",
            }
            for a in artifacts
        ],
        "effect_intents": [
            {
                "id": str(e.pk),
                "integration": e.integration_key,
                "method": e.method,
                "connection_ref": e.connection_ref,
                "canonical_payload": scrub(e.canonical_payload),
                "payload_digest": e.payload_digest,
                "status": e.status,
                "risk_level": e.risk_level,
                "approval_required": True,
                "workflow_node_id": e.canonical_payload.get("workflow_node_id"),
                "source_artifact": (
                    str(e.source_artifact_id) if e.source_artifact_id else None
                ),
            }
            for e in effects
        ],
        "integrity_note": "Manifest hash verifies captured bytes only; it does not prove model output truth.",
    }
    digest = canonical_hash(manifest)
    return RunManifest.objects.create(
        workspace=run.workspace, run=run, manifest=manifest, integrity_hash=digest
    )
