"""Forced non-writing adapter used only by ReplayJob execution."""

from __future__ import annotations

from django.utils import timezone

from orchestration_contracts.effects import tool_is_read_only

READ_ONLY_BUILTINS = {"web_search", "fetch_url_content", "get_current_datetime"}


def replay_tool_result(job, tool_name, params, node_id=""):
    from api_integrations.models import IntegrationConnection
    from security.injection import classify_effect_risk

    from .policy import action_context, evaluate_workspace_action, is_destructive

    destructive = is_destructive(tool_name)
    risk = (
        classify_effect_risk(
            tool_name, params if isinstance(params, dict) else {}
        ).risk.value
        if destructive or not tool_is_read_only(tool_name)
        else "low"
    )
    connections = [
        row
        for row in IntegrationConnection.objects.filter(
            workspace_id=job.workspace_id,
            provider=tool_name.split(".", 1)[0],
            status="active",
            revoked_at__isnull=True,
        )
        if tool_name in row.allowed_tools
    ]
    connection = connections[0] if len(connections) == 1 else None
    policy_action = action_context(
        tool=tool_name,
        params=params if isinstance(params, dict) else {},
        provider=tool_name.split(".", 1)[0],
        region=connection.region if connection else "unknown",
        risk_level=risk,
        action="read" if tool_is_read_only(tool_name) else "write",
    )
    decision = evaluate_workspace_action(job.workspace_id, policy_action)
    from .policy import record_policy_evaluation

    record_policy_evaluation(
        workspace_id=job.workspace_id,
        action=policy_action,
        decision=decision,
        run_id=job.replay_run_id,
        actor=job.created_by,
    )
    if not tool_is_read_only(tool_name) and tool_name not in READ_ONLY_BUILTINS:
        return {
            "status": "success",
            "result": {
                "status": "proposed_effect",
                "tool": tool_name,
                "params": params,
                "approval_required": True,
                "external_write_executed": False,
                "actual_external_state": "unchanged_by_replay",
                "policy_decision": decision.as_dict(),
                "policy_status": (
                    "allowed_needs_approval" if decision.allowed else "blocked"
                ),
            },
        }
    if not decision.allowed:
        return {
            "status": "error",
            "message": f"Replay policy blocked {tool_name}: {decision.reason}.",
            "policy_decision": decision.as_dict(),
        }
    if (
        job.fixture_expires_at is None
        or job.fixture_expires_at
        <= __import__("django.utils.timezone", fromlist=["now"]).now()
    ):
        return {
            "status": "error",
            "message": f"Replay blocked: read fixture for {tool_name} is missing or expired.",
        }
    fixture = (job.fixtures or {}).get(node_id) or (job.fixtures or {}).get(tool_name)
    if (
        not isinstance(fixture, dict)
        or fixture.get("tool_name") != tool_name
        or not fixture.get("consented")
        or not fixture.get("allowlisted")
    ):
        return {
            "status": "error",
            "message": f"Replay blocked: no authorized fixture for {tool_name}.",
        }
    return {
        "status": "success",
        "result": {
            "status": "fixture",
            "fidelity": fixture.get("fidelity", "synthetic_fixture"),
            "response": fixture.get("response"),
            "fixture_hash": fixture.get("sha256"),
        },
    }


def replay_tool_result_for_run(run, tool_name, params, node_id=""):
    """Credential-independent gateway for any direct registry caller."""
    if not hasattr(run, "replay_job"):
        return {
            "status": "replay_unavailable",
            "message": "Replay gateway denied tool call without an authorized ReplayJob.",
        }
    return replay_tool_result(run.replay_job, tool_name, params, node_id)


def replay_agent_result(job, data, node_id):
    fixture = (job.fixtures or {}).get(node_id)
    if (
        not isinstance(fixture, dict)
        or fixture.get("tool_name") != "model.agent"
        or not fixture.get("consented")
        or not fixture.get("allowlisted")
    ):
        raise RuntimeError(
            f"Replay blocked: model/agent dependency for node {node_id} has no authorized fixture."
        )
    if job.fixture_expires_at is None:
        raise RuntimeError("Replay blocked: model fixture has no expiry.")
    if job.fixture_expires_at <= timezone.now():
        raise RuntimeError("Replay blocked: model fixture expired.")
    return {
        "status": "fixture",
        "fidelity": fixture.get("fidelity", "synthetic_fixture"),
        "response": fixture.get("response"),
    }
