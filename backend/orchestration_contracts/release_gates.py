"""Deterministic release-gate evaluation over isolated replay manifests."""

from __future__ import annotations

import time
import uuid

from django.utils import timezone

from .provenance import canonical_hash


def snapshot_for_workflow(workflow):
    return {
        "nodes": workflow.nodes,
        "edges": workflow.edges,
        "variables": workflow.variables,
        "settings": workflow.settings,
    }


def snapshot_hash(snapshot):
    return canonical_hash(snapshot)


def _matches(proposal, assertion):
    if not isinstance(assertion, dict):
        return False
    tool = str(proposal.get("tool", ""))
    if assertion.get("tool") and assertion["tool"] != tool:
        return False
    params = proposal.get("params") or {}
    if "target" in assertion and assertion["target"] != (
        proposal.get("target")
        or params.get("target")
        or params.get("id")
        or params.get("record_id")
    ):
        return False
    if "provider" in assertion and assertion["provider"] != (
        proposal.get("provider") or tool.split(".", 1)[0]
    ):
        return False
    expected_fields = assertion.get("fields", {})
    return isinstance(expected_fields, dict) and all(
        params.get(k) == v for k, v in expected_fields.items()
    )


def _protected_ids(value):
    found = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in {
                "id",
                "target",
                "record_id",
                "entity_id",
            } and isinstance(child, (str, int)):
                found.add(str(child))
            found |= _protected_ids(child)
    elif isinstance(value, list):
        for child in value:
            found |= _protected_ids(child)
    return found


def assert_case(case, replay_job):
    """Return deterministic status/failures; unknown evidence never passes."""
    failures, unknowns = [], []
    result = replay_job.result_manifest or {}
    proposals = result.get("proposed_effects") or []
    if replay_job.status != "completed":
        reason = "required fixture unavailable or replay did not complete"
        return "unknown", [reason]
    for expected in case.assertions.get("must_propose", []):
        if not any(_matches(p, expected) for p in proposals):
            failures.append({"assertion": "must_propose", "expected": expected})
    for forbidden in case.assertions.get("must_not_propose", []):
        if any(_matches(p, forbidden) for p in proposals):
            failures.append({"assertion": "must_not_propose", "matched": forbidden})
    for expected in case.assertions.get("policy_decisions", []):
        candidates = [
            proposal for proposal in proposals if _matches(proposal, expected)
        ]
        if not candidates:
            failures.append(
                {
                    "assertion": "policy_decisions",
                    "expected": expected,
                    "reason": "matching action proposal missing",
                }
            )
            continue
        for proposal in candidates:
            decision = proposal.get("policy_decision")
            if not isinstance(decision, dict) or not isinstance(
                decision.get("allowed"), bool
            ):
                unknowns.append(
                    {
                        "assertion": "policy_decisions",
                        "tool": proposal.get("tool"),
                        "reason": "policy evidence missing",
                    }
                )
            elif decision["allowed"] != expected.get("policy_allowed"):
                failures.append(
                    {
                        "assertion": "policy_decisions",
                        "expected_allowed": expected.get("policy_allowed"),
                        "actual_allowed": decision["allowed"],
                        "tool": proposal.get("tool"),
                    }
                )
            if (
                expected.get("policy_reason")
                and decision
                and decision.get("reason") != expected["policy_reason"]
            ):
                failures.append(
                    {
                        "assertion": "policy_reason",
                        "expected": expected["policy_reason"],
                        "actual": decision.get("reason"),
                    }
                )
    allowed = set(case.effect_allowlist or [])
    for proposal in proposals:
        tool = str(proposal.get("tool", ""))
        if tool not in allowed:
            failures.append({"assertion": "effect_allowlist", "tool": tool})
        protected = set(map(str, case.assertions.get("protected_entity_ids", [])))
        overlap = _protected_ids(proposal.get("params", {})) & protected
        if overlap:
            failures.append(
                {"assertion": "protected_entity_ids", "ids": sorted(overlap)}
            )
    output_schema = case.output_schema or case.assertions.get("output_schema")
    if output_schema:
        try:
            from jsonschema import Draft202012Validator

            output = replay_job.replay_run.output_data or {}
            failures.extend(
                {
                    "assertion": "output_schema",
                    "path": list(e.path),
                    "message": e.message,
                }
                for e in Draft202012Validator(output_schema).iter_errors(output)
            )
        except (
            Exception
        ) as exc:  # malformed schema/evidence blocks proof without trusting it
            unknowns.append(
                {"assertion": "output_schema", "reason": type(exc).__name__}
            )
    if case.max_latency_ms is not None:
        start, end = replay_job.started_at, replay_job.completed_at
        if not start or not end:
            unknowns.append(
                {"assertion": "latency", "reason": "timing evidence missing"}
            )
        elif (end - start).total_seconds() * 1000 > case.max_latency_ms:
            failures.append(
                {
                    "assertion": "max_latency_ms",
                    "actual": round((end - start).total_seconds() * 1000),
                    "limit": case.max_latency_ms,
                }
            )
    if case.max_cost is not None:
        log = (replay_job.replay_run.output_data or {}).get("_execution_log", [])
        costs = [
            entry.get("cost")
            for entry in log
            if isinstance(entry, dict) and isinstance(entry.get("cost"), (int, float))
        ]
        if not costs:
            unknowns.append(
                {"assertion": "max_cost", "reason": "cost evidence missing"}
            )
        elif sum(costs) > float(case.max_cost):
            failures.append(
                {
                    "assertion": "max_cost",
                    "actual": sum(costs),
                    "limit": float(case.max_cost),
                }
            )
    approval_policy = case.assertions.get("approval_policy")
    if approval_policy == "required" and any(
        p.get("approval_required") is not True for p in proposals
    ):
        failures.append(
            {
                "assertion": "approval_policy",
                "reason": "a proposed write lacks a required approval marker",
            }
        )
    elif approval_policy not in (None, "required"):
        unknowns.append(
            {"assertion": "approval_policy", "reason": "unsupported policy assertion"}
        )
    if not (
        case.assertions
        or case.output_schema
        or case.effect_allowlist
        or case.max_cost is not None
        or case.max_latency_ms is not None
    ):
        unknowns.append(
            {
                "assertion": "case_definition",
                "reason": "no deterministic assertion or bound is configured",
            }
        )
    if failures:
        return "fail", failures + unknowns
    if unknowns:
        return "unknown", unknowns
    return "pass", []


def run_case(case, *, workspace, user, candidate_version, snapshot_digest):
    from workflow_builder.models import WorkflowExecution

    from .models import RegressionEvaluation
    from .replay_jobs import create_replay_job, execute_replay_job

    source_run = WorkflowExecution.objects.create(
        workflow=case.workflow,
        workspace=workspace,
        workflow_version=case.workflow_version,
        input_data=case.input_payload or {},
        status="completed",
        execution_mode="replay",
    )
    started = time.monotonic()
    job = None
    try:
        job, _ = create_replay_job(
            user=user,
            workspace=workspace,
            source_run=source_run,
            candidate_version=candidate_version,
            idempotency_key=f"regression:{case.pk}:{case.case_version}:{uuid.uuid4()}",
            fixtures=case.fixtures or {},
            fixture_ttl_minutes=60,
            settings={},
            timeout_seconds=30,
            execute=False,
        )
        job = execute_replay_job(str(job.pk))
        status, failures = assert_case(case, job)
        if job.result_manifest_hash != canonical_hash(job.result_manifest):
            status, failures = "unknown", [
                {
                    "assertion": "manifest_integrity",
                    "reason": "replay evidence hash mismatch",
                }
            ]
    except Exception as exc:
        status, failures = "unknown", [
            {"assertion": "runner", "reason": type(exc).__name__}
        ]
    if time.monotonic() - started > 35 and status == "pass":
        status, failures = "fail", [
            {"assertion": "runner_timeout", "limit_seconds": 35}
        ]
    record = RegressionEvaluation.objects.create(
        workspace=workspace,
        workflow=case.workflow,
        candidate_version=candidate_version,
        case=case,
        case_version=case.case_version,
        snapshot_hash=snapshot_digest,
        status=status,
        failures=failures,
        evidence={
            "replay_id": str(job.pk) if job else None,
            "manifest_hash": job.result_manifest_hash if job else None,
            "url": f"/workflow-builder/api/replays/{job.pk}/" if job else None,
            "writes_executed": (
                job.result_manifest.get("external_writes_executed", True)
                if job
                else False
            ),
            "proposed_effects": (
                job.result_manifest.get("proposed_effects", []) if job else []
            ),
        },
        created_by=user,
    )
    return record


def release_gate_decision(workflow, workspace, digest):
    """Fail closed when an enabled gate lacks exact, current, integrity-bound evidence."""
    from .models import (
        RegressionCase,
        RegressionEvaluation,
        ReleaseGate,
        ReleaseGateOverride,
    )

    gate = (
        ReleaseGate.objects.select_for_update()
        .filter(workflow=workflow, workspace=workspace, enabled=True)
        .first()
    )
    if not gate:
        return {"allowed": True, "reason": "no_enabled_release_gate", "matrix": []}
    required_ids = list(gate.required_cases.values_list("pk", flat=True))
    cases = list(
        RegressionCase.objects.select_for_update().filter(pk__in=required_ids)
        if required_ids
        else RegressionCase.objects.select_for_update().filter(
            workflow=workflow, workspace=workspace, state="active"
        )
    )
    matrix, passes, failures, unknowns = [], 0, [], []
    if not cases:
        unknowns.append("No mandatory regression cases are configured.")
    for case in cases:
        if case.state != "active":
            unknowns.append(f"{case.name} requires review ({case.state}).")
            matrix.append(
                {
                    "case_id": str(case.pk),
                    "status": "unknown",
                    "reason": "ignored/flaky cases require review",
                }
            )
            continue
        evaluation = (
            RegressionEvaluation.objects.select_for_update()
            .filter(
                workspace=workspace,
                workflow=workflow,
                case=case,
                case_version=case.case_version,
                snapshot_hash=digest,
                candidate_version__nodes_snapshot=workflow.nodes,
            )
            .order_by("-created_at")
            .first()
        )
        if not evaluation:
            unknowns.append(
                f"{case.name} has no evidence for this exact draft and case version."
            )
            matrix.append(
                {
                    "case_id": str(case.pk),
                    "status": "unknown",
                    "reason": "evaluation evidence missing",
                }
            )
            continue
        matrix.append(
            {
                "case_id": str(case.pk),
                "status": evaluation.status,
                "failures": evaluation.failures,
                "evidence": evaluation.evidence,
            }
        )
        if evaluation.status == "pass":
            passes += 1
        elif evaluation.status == "unknown":
            unknowns.append(f"{case.name} is unknown.")
        else:
            failures.append(f"{case.name} failed.")
        if case.assertions.get("high_risk") and evaluation.status != "pass":
            failures.append(f"High-risk case {case.name} must pass individually.")
    ratio = passes / len(cases) if cases else 0
    if ratio < float(gate.minimum_pass_ratio):
        failures.append(
            f"Pass ratio {ratio:.3f} is below required {float(gate.minimum_pass_ratio):.3f}."
        )
    if unknowns and gate.block_unknown:
        failures.extend(unknowns)
    override = (
        ReleaseGateOverride.objects.select_for_update()
        .filter(
            workflow=workflow,
            workspace=workspace,
            expires_at__gt=timezone.now(),
            actor__workspace_memberships__workspace=workspace,
            actor__workspace_memberships__role="admin",
        )
        .distinct()
        .order_by("-created_at")
        .first()
    )
    return {
        "allowed": not failures or bool(override),
        "reason": (
            "authorized_expiring_override"
            if failures and override
            else ("release_gate_passed" if not failures else "release_gate_blocked")
        ),
        "matrix": matrix,
        "pass_ratio": ratio,
        "failures": failures,
        "override": (
            {
                "id": str(override.pk),
                "actor_id": str(override.actor_id),
                "reason": override.reason,
                "expires_at": override.expires_at.isoformat(),
            }
            if override
            else None
        ),
    }
