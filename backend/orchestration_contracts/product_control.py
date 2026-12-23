"""Privacy-safe product event capture and backend feature kill switches."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.utils import timezone

FEATURE_KEYS = {
    "durable_run_engine",
    "replay",
    "impact_diff",
    "policy_gates",
    "pricing",
    "product_analytics",
}
EVENTS = {
    "workflow_created",
    "run_completed",
    "approval_resolved",
    "replay_completed",
    "diff_viewed",
    "regression_saved",
    "published_safe_version",
}
ALLOWED_PROPERTIES = {
    "workflow_id",
    "run_id",
    "version_id",
    "status",
    "duration_ms",
    "category",
}
CANARY_STAGES = ("internal", "invite_only", "small_cohort", "public")
# Minimum completed-run observations before a canary comparison may claim signal.
MIN_CANARY_SAMPLE = 30


def feature_enabled(key: str, workspace_id) -> bool:
    if key not in FEATURE_KEYS or not workspace_id:
        return False
    from .models import WorkspaceFeatureFlag

    flag = WorkspaceFeatureFlag.objects.filter(key=key).first()
    # Preserve installed behavior until an operator manages a key; managed
    # enabled flags always require an explicit workspace allowlist (or public).
    if flag is None:
        return True
    return bool(
        flag.enabled
        and (
            flag.rollout_stage == "public"
            or str(workspace_id)
            in {str(value) for value in flag.workspace_allowlist}
        )
    )


def sanitize_properties(properties: dict | None) -> dict:
    """Allowlist scalar dimensions only — never prompts or document bodies."""
    safe_properties: dict = {}
    for key, value in (properties or {}).items():
        if key not in ALLOWED_PROPERTIES:
            continue
        if isinstance(value, bool):
            safe_properties[key] = value
        elif isinstance(value, int) and not isinstance(value, bool):
            safe_properties[key] = value
        elif isinstance(value, float):
            safe_properties[key] = value
        elif isinstance(value, str):
            safe_properties[key] = value[:120]
    return safe_properties


def record_product_event(
    *, workspace_id, event_type, event_key, actor=None, properties=None
):
    """Persist only approved scalar dimensions; dedupe within workspace."""
    if event_type not in EVENTS or not event_key:
        return None
    if not feature_enabled("product_analytics", workspace_id):
        return None
    if actor is not None:
        from authentication.models import WorkspaceMembership

        membership = WorkspaceMembership.objects.filter(
            user=actor, workspace_id=workspace_id
        ).first()
        if not membership:
            return None
        if getattr(membership, "analytics_opt_out", False):
            return None
    safe_properties = sanitize_properties(properties)
    feature_for_event = {
        "run_completed": "durable_run_engine",
        "replay_completed": "replay",
        "diff_viewed": "impact_diff",
        "approval_resolved": "policy_gates",
        "published_safe_version": "policy_gates",
        "workflow_created": "durable_run_engine",
        "regression_saved": "policy_gates",
    }[event_type]
    from .models import WorkspaceFeatureFlag

    flag = WorkspaceFeatureFlag.objects.filter(key=feature_for_event).first()
    if flag is None:
        safe_properties["cohort"] = "unmanaged"
    elif flag.enabled and (
        flag.rollout_stage == "public"
        or str(workspace_id) in {str(value) for value in flag.workspace_allowlist}
    ):
        safe_properties["cohort"] = flag.rollout_stage
    else:
        safe_properties["cohort"] = "control"
    from .models import ProductEvent

    event, _ = ProductEvent.objects.get_or_create(
        workspace_id=workspace_id,
        event_key=str(event_key)[:200],
        defaults={
            "event_type": event_type,
            "actor": actor,
            "properties": safe_properties,
            "occurred_at": timezone.now(),
        },
    )
    return event


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 1)


def compute_time_to_recover_ms(events) -> float | None:
    """
    Mean ms from a failed run_completed to the next successful run_completed
    for the same workspace + workflow_id. Measured only; never estimated.
    """
    by_key: dict[tuple, list] = defaultdict(list)
    for event in events.filter(event_type="run_completed").order_by("occurred_at"):
        props = event.properties or {}
        workflow_id = props.get("workflow_id")
        status = str(props.get("status") or "").lower()
        if not workflow_id or status not in {"failed", "completed", "success"}:
            continue
        by_key[(str(event.workspace_id), str(workflow_id))].append(
            (event.occurred_at, status)
        )
    recoveries: list[float] = []
    for series in by_key.values():
        pending_fail = None
        for occurred_at, status in series:
            if status == "failed":
                pending_fail = occurred_at
            elif pending_fail is not None and status in {"completed", "success"}:
                recoveries.append((occurred_at - pending_fail).total_seconds() * 1000)
                pending_fail = None
    return _mean(recoveries)


def compute_test_cases_per_published_workflow(events) -> float | None:
    """regression_saved count / distinct published workflow_ids in the window."""
    published = {
        str((row.properties or {}).get("workflow_id"))
        for row in events.filter(event_type="published_safe_version")
        if (row.properties or {}).get("workflow_id")
    }
    if not published:
        return None
    cases = 0
    for row in events.filter(event_type="regression_saved"):
        workflow_id = str((row.properties or {}).get("workflow_id") or "")
        if workflow_id in published:
            cases += 1
    return round(cases / len(published), 2)


def compute_false_block_rate(events) -> float | None:
    """
    Share of approval_resolved deny events later marked category=false_positive
    via a subsequent labeled event for the same run_id. Without labels → None.
    """
    denies = {}
    labeled_fp = 0
    for row in events.filter(event_type="approval_resolved").order_by("occurred_at"):
        props = row.properties or {}
        run_id = props.get("run_id")
        status = str(props.get("status") or "").lower()
        category = str(props.get("category") or "").lower()
        if not run_id:
            continue
        if status in {"deny", "denied", "rejected"}:
            denies[str(run_id)] = True
        if category == "false_positive" and str(run_id) in denies:
            labeled_fp += 1
    if not denies:
        return None
    if labeled_fp == 0:
        # Denies exist but no operator-labeled false positives → unknown, not 0.
        return None
    return round(labeled_fp / len(denies), 4)


def build_cohort_observations(events) -> dict:
    cohorts = {}
    for name in (*CANARY_STAGES, "control", "unmanaged"):
        cohort_events = events.filter(properties__cohort=name)
        completed = cohort_events.filter(event_type="run_completed").count()
        cohorts[name] = {
            "workspaces": cohort_events.values("workspace_id").distinct().count(),
            "completed_runs": completed,
            "replay_completions": cohort_events.filter(
                event_type="replay_completed"
            ).count(),
            "sample_size_ok": completed >= MIN_CANARY_SAMPLE,
        }
    return cohorts


def build_canary_comparison(cohorts: dict) -> dict:
    """
    Descriptive canary vs control counts with sample-size caveats.
    Never asserts causal improvement.
    """
    control = cohorts.get("control") or {}
    comparisons = []
    for stage in CANARY_STAGES:
        canary = cohorts.get(stage) or {}
        canary_n = int(canary.get("completed_runs") or 0)
        control_n = int(control.get("completed_runs") or 0)
        comparisons.append(
            {
                "stage": stage,
                "canary_completed_runs": canary_n,
                "control_completed_runs": control_n,
                "canary_replay_completions": int(
                    canary.get("replay_completions") or 0
                ),
                "control_replay_completions": int(
                    control.get("replay_completions") or 0
                ),
                "sample_size_ok": canary_n >= MIN_CANARY_SAMPLE
                and control_n >= MIN_CANARY_SAMPLE,
                "caveat": (
                    "Descriptive counts only; not a causal comparison. "
                    f"Require ≥{MIN_CANARY_SAMPLE} completed runs per arm "
                    "and matched workflow mix before promotion."
                ),
            }
        )
    return {
        "minimum_sample": MIN_CANARY_SAMPLE,
        "stages": comparisons,
        "stop_conditions": [
            "tenant_isolation_leak",
            "unsafe_external_write",
            "billing_anomaly",
        ],
    }


def build_adoption_dashboard(window_days: int = 30) -> dict:
    """Staff dashboard payload — measured events only; unknowns stay null."""
    from .models import ProductEvent

    now = timezone.now()
    since = now - timedelta(days=window_days)
    events = ProductEvent.objects.filter(occurred_at__gte=since)

    def workspace_count(name, since_ts):
        return (
            ProductEvent.objects.filter(event_type=name, occurred_at__gte=since_ts)
            .values("workspace_id")
            .distinct()
            .count()
        )

    first = (
        events.filter(event_type="run_completed", properties__category="first_run")
        .values("workspace_id")
        .distinct()
        .count()
    )
    durations = [
        row["properties__duration_ms"]
        for row in events.filter(
            event_type="run_completed", properties__has_key="duration_ms"
        ).values("properties__duration_ms")
        if isinstance(row["properties__duration_ms"], (int, float))
    ]
    cohorts = build_cohort_observations(events)
    time_to_recover = compute_time_to_recover_ms(events)
    cases_per = compute_test_cases_per_published_workflow(events)
    false_block = compute_false_block_rate(events)
    unknown = []
    if time_to_recover is None:
        unknown.append("time_to_recover_ms")
    if cases_per is None:
        unknown.append("test_cases_per_published_workflow")
    if false_block is None:
        unknown.append("false_block_rate")
    return {
        "window_days": window_days,
        "measured_events": events.count(),
        "seven_day_active_workspaces": workspace_count(
            "run_completed", now - timedelta(days=7)
        ),
        "thirty_day_active_workspaces": workspace_count(
            "run_completed", now - timedelta(days=30)
        ),
        "first_run_completion_workspaces": first,
        "replay_adoption_workspaces": workspace_count(
            "replay_completed", now - timedelta(days=30)
        ),
        "published_safe_versions": workspace_count(
            "published_safe_version", now - timedelta(days=30)
        ),
        "regression_cases_saved": events.filter(event_type="regression_saved").count(),
        "average_run_duration_ms": _mean(durations),
        "cohort_observations": cohorts,
        "canary_comparison": build_canary_comparison(cohorts),
        "time_to_recover_ms": time_to_recover,
        "test_cases_per_published_workflow": cases_per,
        "false_block_rate": false_block,
        "unknown_metrics": unknown,
    }
