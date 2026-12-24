"""Non-writing replay adapter. Never resolves or invokes live integrations."""

import json


def replay_tool_result(run, tool_name: str, node_id: str = "") -> dict:
    recorded = (run.output_data or {}).get("_provider_replay_results", {})
    key = f"{tool_name}:{node_id}"
    result = recorded.get(key)
    if result is None:
        return {
            "status": "replay_unavailable",
            "message": "No recorded provider result is available for this replay step.",
        }
    try:
        if (
            len(json.dumps(result, ensure_ascii=False, default=str).encode("utf-8"))
            > 256_000
        ):
            return {
                "status": "replay_unavailable",
                "message": "Recorded result exceeds the replay limit.",
            }
    except (TypeError, ValueError):
        return {
            "status": "replay_unavailable",
            "message": "Recorded result is invalid.",
        }
    return {"status": "replay", "result": result}
