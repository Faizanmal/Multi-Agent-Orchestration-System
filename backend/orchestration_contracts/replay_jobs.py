"""Synchronous, bounded ReplayJob service. All integrations route through replay_gateway."""

from __future__ import annotations

import json
import time
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .provenance import canonical_hash, scrub


class ReplayInputError(ValueError):
    pass


def _validated_fixtures(fixtures, ttl_minutes):
    if not isinstance(fixtures, dict) or len(fixtures) > 100:
        raise ReplayInputError("Fixtures must be an object with at most 100 entries.")
    if not 1 <= ttl_minutes <= 1440:
        raise ReplayInputError("Fixture TTL must be 1 to 1440 minutes.")
    from orchestration_contracts.effects import tool_is_read_only

    allowed_fidelity = {"exact_fixture", "redacted_fixture", "synthetic_fixture"}
    server_allowlist = set(getattr(settings, "REPLAY_FIXTURE_TOOL_ALLOWLIST", []))
    clean = {}
    total_bytes = 0
    for key, item in fixtures.items():
        if not isinstance(key, str) or not isinstance(item, dict):
            raise ReplayInputError("Fixture entries are invalid.")
        tool = item.get("tool_name")
        if tool not in server_allowlist:
            raise ReplayInputError(
                f"Fixture tool {tool!r} is not on the server replay fixture allowlist."
            )
        if tool != "model.agent" and not tool_is_read_only(str(tool or "")):
            raise ReplayInputError(
                "Only explicitly read-only tools or model.agent fixtures are accepted."
            )
        if (
            not item.get("consented")
            or not item.get("allowlisted")
            or item.get("fidelity") not in allowed_fidelity
        ):
            raise ReplayInputError(
                "Every fixture requires consent, allowlist approval, and a fidelity label."
            )
        response = item.get("response")
        response_bytes = len(json.dumps(response, default=str).encode())
        total_bytes += response_bytes
        if response_bytes > 1_000_000 or total_bytes > 4_000_000:
            raise ReplayInputError(
                "Fixture responses exceed per-entry or aggregate size limits."
            )
        fixture = scrub(
            {
                "tool_name": tool,
                "response": response,
                "consented": True,
                "allowlisted": True,
                "fidelity": item["fidelity"],
            }
        )
        fixture["sha256"] = canonical_hash(fixture["response"])
        clean[key] = fixture
    return clean


def create_replay_job(
    *,
    user,
    workspace,
    source_run,
    candidate_version,
    idempotency_key,
    fixtures=None,
    fixture_ttl_minutes=60,
    settings=None,
    timeout_seconds=30,
    execute=True,
):
    from workflow_builder.models import WorkflowExecution

    from .models import ReplayJob

    if not idempotency_key or len(idempotency_key) > 200:
        raise ReplayInputError("Idempotency-Key is required (maximum 200 characters).")
    if (
        source_run.workspace_id != workspace.pk
        or candidate_version.workflow_id != source_run.workflow_id
    ):
        raise ReplayInputError(
            "Source run, candidate workflow version, and workspace must match."
        )
    try:
        timeout_seconds = int(timeout_seconds)
    except (ValueError, TypeError) as exc:
        raise ReplayInputError(
            "Timeout must be an integer from 1 to 120 seconds."
        ) from exc
    if not 1 <= timeout_seconds <= 120:
        raise ReplayInputError("Timeout must be an integer from 1 to 120 seconds.")
    if not isinstance(settings, dict) or set(settings) - {"max_parallel"}:
        if settings is None:
            settings = {}
        else:
            raise ReplayInputError(
                "Only max_parallel replay setting can be overridden."
            )
    candidate_settings = dict(candidate_version.settings_snapshot or {})
    try:
        candidate_settings["max_parallel"] = max(
            1, min(4, int(candidate_settings.get("max_parallel", 2)))
        )
    except (TypeError, ValueError) as exc:
        raise ReplayInputError("Candidate max_parallel setting is invalid.") from exc
    if settings and "max_parallel" in settings:
        candidate_settings["max_parallel"] = max(
            1, min(4, int(settings["max_parallel"]))
        )
    candidate_settings = scrub(candidate_settings)
    if len(json.dumps(candidate_settings, default=str).encode()) > 1_000_000:
        raise ReplayInputError("Candidate settings exceed 1 MB.")
    clean_fixtures = _validated_fixtures(fixtures or {}, int(fixture_ttl_minutes))
    encrypted_fixtures = b""
    if clean_fixtures:
        from workflow_builder.document_workflow import encrypt_payload

        encrypted_fixtures = encrypt_payload(clean_fixtures)
    input_snapshot = scrub(source_run.input_data or {})
    if len(json.dumps(input_snapshot, default=str).encode()) > 4_000_000:
        raise ReplayInputError("Replay input snapshot exceeds 4 MB.")
    snapshot_hash = canonical_hash(input_snapshot)
    request_hash = canonical_hash(
        {
            "source": str(source_run.pk),
            "candidate": str(candidate_version.pk),
            "input": snapshot_hash,
            "settings": candidate_settings,
            "fixtures": clean_fixtures,
            "timeout": timeout_seconds,
        }
    )
    try:
        with transaction.atomic():
            job = ReplayJob.objects.create(
                workspace=workspace,
                source_run=source_run,
                workflow_version=candidate_version,
                created_by=user,
                idempotency_key=idempotency_key,
                input_snapshot=input_snapshot,
                request_hash=request_hash,
                input_manifest_hash=snapshot_hash,
                candidate_settings=candidate_settings,
                encrypted_fixtures=encrypted_fixtures,
                fixture_expires_at=timezone.now()
                + timedelta(minutes=int(fixture_ttl_minutes)),
                timeout_seconds=timeout_seconds,
            )
    except IntegrityError:
        job = ReplayJob.objects.get(
            workspace=workspace, idempotency_key=idempotency_key
        )
        if (
            job.source_run_id != source_run.pk
            or job.workflow_version_id != candidate_version.pk
            or job.request_hash != request_hash
        ):
            raise ReplayInputError(
                "Idempotency-Key was already used for a different replay."
            )
        return job, False
    run = WorkflowExecution.objects.create(
        workflow=source_run.workflow,
        workspace=workspace,
        workflow_version=candidate_version,
        execution_mode="replay",
        input_data=input_snapshot,
        status="queued",
    )
    job.replay_run = run
    job.save(update_fields=["replay_run"])
    _replay_event(
        run,
        "replay_queued",
        {
            "job_id": str(job.pk),
            "source_run_id": str(source_run.pk),
            "candidate_version_id": str(candidate_version.pk),
            "input_hash": snapshot_hash,
        },
    )
    if execute:
        return execute_replay_job(job.pk), True
    return job, True


def execute_replay_job(job_id):
    from agents.services.workflow_executor import VisualWorkflowExecutor
    from orchestration_contracts.models import ReplayJob

    job = ReplayJob.objects.select_related(
        "source_run", "workflow_version", "replay_run", "created_by"
    ).get(pk=job_id)
    if job.cancel_requested or job.status == "cancelled":
        if job.status != "cancelled":
            job.status = "cancelled"
            job.completed_at = timezone.now()
            job.error = "Replay cancelled before execution."
            job.replay_run.status = "cancelled"
            job.replay_run.completed_at = job.completed_at
            job.replay_run.save(update_fields=["status", "completed_at"])
            job.result_manifest = _manifest(
                job, job.replay_run, "cancelled", [], "cancelled_before_execution"
            )
            job.result_manifest_hash = canonical_hash(job.result_manifest)
            job.save(
                update_fields=[
                    "status",
                    "completed_at",
                    "error",
                    "result_manifest",
                    "result_manifest_hash",
                ]
            )
            _replay_event(
                job.replay_run,
                "replay_finalized",
                {
                    "job_id": str(job.pk),
                    "status": "cancelled",
                    "manifest_hash": job.result_manifest_hash,
                },
            )
        return job
    run = job.replay_run
    job.status = "running"
    job.started_at = timezone.now()
    job.save(update_fields=["status", "started_at"])
    run.status = "running"
    run.started_at = job.started_at
    run.save(update_fields=["status", "started_at"])
    _replay_event(
        run, "replay_started", {"job_id": str(job.pk), "write_policy": "deny_all"}
    )
    started = time.monotonic()

    def persist(entry):
        from orchestration_contracts.run_events import append_run_event

        append_run_event(
            run, "step." + str(entry.get("status", "unknown")), scrub(entry)
        )

    def cancelled():
        current = ReplayJob.objects.only("cancel_requested").get(pk=job.pk)
        from .product_control import feature_enabled

        return (
            current.cancel_requested
            or not feature_enabled("replay", job.workspace_id)
            or time.monotonic() - started >= job.timeout_seconds
        )

    run_definition = {
        "nodes": job.workflow_version.nodes_snapshot,
        "edges": job.workflow_version.edges_snapshot,
    }
    if len(run_definition["nodes"]) > 200:
        job.status, job.error = (
            "blocked",
            "Replay blocked: candidate exceeds 200 node budget.",
        )
        run.status = "failed"
        run.error_message = job.error
        run.completed_at = timezone.now()
        run.save(update_fields=["status", "error_message", "completed_at"])
        job.completed_at = timezone.now()
        job.result_manifest = _manifest(job, run, "blocked", [], "node_budget_exceeded")
        job.result_manifest_hash = canonical_hash(job.result_manifest)
        job.save(
            update_fields=[
                "status",
                "error",
                "completed_at",
                "result_manifest",
                "result_manifest_hash",
            ]
        )
        _replay_event(
            run,
            "replay_finalized",
            {
                "job_id": str(job.pk),
                "status": "blocked",
                "manifest_hash": job.result_manifest_hash,
            },
        )
        return job
    context = {
        "input_data": job.input_snapshot,
        "settings": job.candidate_settings,
        "run_id": str(run.pk),
        "execution_mode": "replay",
        "_replay_job_id": str(job.pk),
        "_replay_fixtures": job.fixtures,
        "_replay_clock": (
            job.source_run.started_at or job.source_run.created_at
        ).isoformat(),
    }
    try:
        result = VisualWorkflowExecutor(
            run_definition,
            context=context,
            user=job.created_by,
            cancel_check=cancelled,
            event_callback=persist,
        ).execute()
        elapsed = time.monotonic() - started
        was_cancelled = ReplayJob.objects.filter(
            pk=job.pk, cancel_requested=True
        ).exists()
        timed_out = elapsed >= job.timeout_seconds
        blocked = any(
            "Replay blocked:" in str((e or {}).get("error", ""))
            for e in result.get("log", [])
        )
        run.status = (
            "cancelled"
            if was_cancelled
            else ("failed" if timed_out or blocked else result.get("status", "failed"))
        )
        if blocked:
            run.error_message = "Replay blocked because a required fixture or dependency was unavailable."
        elif timed_out:
            run.error_message = "Replay exceeded its configured time budget."
        run.completed_at = timezone.now()
        run.output_data = scrub(
            {
                **result.get("context", {}),
                "_execution_log": result.get("log", []),
                "_replay_proposed_effects": _proposals(result.get("log", [])),
            }
        )
        run.save(update_fields=["status", "completed_at", "output_data"])
        final = (
            "cancelled"
            if was_cancelled or run.status == "cancelled"
            else (
                "timed_out"
                if timed_out
                else (
                    "blocked"
                    if blocked
                    else ("completed" if run.status == "completed" else "failed")
                )
            )
        )
        proposals = _proposals(result.get("log", []))
        job.status = final
        job.error = (
            "Replay timed out."
            if timed_out
            else ("Replay dependency unavailable." if blocked else "")
        )
        job.completed_at = timezone.now()
        job.result_manifest = _manifest(job, run, final, proposals, None)
        job.result_manifest_hash = canonical_hash(job.result_manifest)
        job.save(
            update_fields=[
                "status",
                "error",
                "completed_at",
                "result_manifest",
                "result_manifest_hash",
            ]
        )
        _replay_event(
            run,
            "replay_finalized",
            {
                "job_id": str(job.pk),
                "status": final,
                "manifest_hash": job.result_manifest_hash,
            },
        )
        from .product_control import record_product_event

        record_product_event(
            workspace_id=job.workspace_id,
            event_type="replay_completed",
            event_key=f"replay_completed:{job.pk}",
            actor=job.created_by,
            properties={
                "workflow_id": str(job.source_run.workflow_id),
                "run_id": str(job.source_run_id),
                "status": final,
            },
        )
    except Exception as exc:  # noqa: BLE001
        run.status = "failed"
        run.error_message = f"Replay failed: {type(exc).__name__}"
        run.completed_at = timezone.now()
        run.save(update_fields=["status", "error_message", "completed_at"])
        job.status = "failed"
        job.error = "Replay execution failed."
        job.completed_at = timezone.now()
        job.result_manifest = _manifest(job, run, "failed", [], type(exc).__name__)
        job.result_manifest_hash = canonical_hash(job.result_manifest)
        job.save(
            update_fields=[
                "status",
                "error",
                "completed_at",
                "result_manifest",
                "result_manifest_hash",
            ]
        )
        _replay_event(
            run,
            "replay_finalized",
            {
                "job_id": str(job.pk),
                "status": "failed",
                "manifest_hash": job.result_manifest_hash,
            },
        )
    return job


def _replay_event(run, event_type, payload):
    from orchestration_contracts.run_events import append_run_event

    return append_run_event(run, event_type, scrub(payload))


def _proposals(log):
    proposed = []
    for entry in log:
        result = ((entry or {}).get("result") or {}).get("result")
        if isinstance(result, dict) and result.get("status") == "proposed_effect":
            proposed.append(scrub(result))
    return proposed


def _manifest(job, run, status, proposals, error):
    fixtures = job.fixtures
    node_data = {
        str(n.get("id")): n.get("data", {})
        for n in job.workflow_version.nodes_snapshot
        if isinstance(n, dict)
    }
    from orchestration_contracts.effects import tool_is_read_only

    dependencies = []
    for node_id, data in node_data.items():
        node_type = data.get("nodeType")
        tool = data.get("tool_name")
        fixture = fixtures.get(node_id) or fixtures.get(tool)
        if node_type in ("agent", "action"):
            dependencies.append(
                {
                    "id": node_id,
                    "tool": "model.agent",
                    "availability": (
                        fixture.get("fidelity") if fixture else "unavailable_fixture"
                    ),
                }
            )
        elif node_type == "integration":
            if fixture:
                availability = fixture.get("fidelity")
            elif tool == "calculate":
                availability = "simulated_deterministic"
            elif tool_is_read_only(str(tool or "")) or tool in {
                "web_search",
                "fetch_url_content",
                "get_current_datetime",
            }:
                availability = "unavailable_fixture"
            else:
                availability = "write_proposed_only"
            dependencies.append(
                {"id": node_id, "tool": tool, "availability": availability}
            )
    recorded_steps = (
        (run.output_data or {}).get("_execution_log", [])
        if isinstance(run.output_data, dict)
        else []
    )
    unavailable = [
        {
            "node_id": entry.get("node_id"),
            "tool": node_data.get(str(entry.get("node_id")), {}).get("tool_name"),
            "availability": "unavailable_fixture",
        }
        for entry in recorded_steps
        if entry.get("status") == "failed"
        and "Replay blocked:" in str(entry.get("error", ""))
    ]
    divergence = [
        (
            "candidate workflow differs from baseline version"
            if job.workflow_version_id != job.source_run.workflow_version_id
            else "candidate version equals baseline"
        )
    ]
    if any(v.get("tool_name") == "model.agent" for v in fixtures.values()):
        divergence.append(
            "model output is fixture-backed; stochastic behavior is not sampled"
        )
    if unavailable:
        divergence.append("missing fixture prevents comparable completion")
    return {
        "schema": 1,
        "job_id": str(job.pk),
        "source_run_id": str(job.source_run_id),
        "candidate_version_id": str(job.workflow_version_id),
        "replay_run_id": str(run.pk),
        "candidate_settings": job.candidate_settings,
        "write_gateway_policy": "deny_all",
        "baseline_input_hash": canonical_hash(scrub(job.source_run.input_data or {})),
        "candidate_input_hash": job.input_manifest_hash,
        "input_hashes_match": canonical_hash(scrub(job.source_run.input_data or {}))
        == job.input_manifest_hash,
        "status": status,
        "fixture_fidelity": {k: v.get("fidelity") for k, v in fixtures.items()},
        "dependencies": dependencies + unavailable,
        "unavailable_dependencies_fail_closed": True,
        "proposed_effects": proposals,
        "executed_effects": [],
        "external_writes_executed": False,
        "actual_external_state": "unchanged by this replay; proposed effects are not committed",
        "candidate_output_hash": canonical_hash(scrub(run.output_data or {})),
        "divergence": divergence,
        "sample_count": 1,
        "confidence_statistics": "not computed; one sample is not a calibrated confidence estimate",
        "proof": "NO EXTERNAL WRITES EXECUTED: replay gateway never resolves provider credentials or invokes write adapters.",
        "caveats": [
            "Stochastic model calls require explicit fixtures.",
            "Upstream state is simulated from fixtures only.",
            "Replay runs in the application process; no OS-level resource sandbox is provided.",
        ],
        "error_category": error,
    }
