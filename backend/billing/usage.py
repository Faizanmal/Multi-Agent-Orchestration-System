"""Workspace entitlements and atomic usage accounting."""

import uuid
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone

from authentication.models import Workspace

from .models import (
    ActiveRunReservation,
    MonthlyUsage,
    UsageCounter,
    UsageLedger,
    UsageReservation,
    WorkspaceQuota,
)

LEGACY_PLAN_EQUIVALENCE = {"free": "free", "pro": "pro", "premium": "premium"}
PLAN_ENTITLEMENTS = {
    "free": {
        "runs": 100,
        "concurrency": 1,
        "tool_invocations": 500,
        "ai_tokens": 100_000,
        "storage_bytes": 1_073_741_824,
        "seats": 2,
        "replays": 10,
        "comparisons": 5,
        "messages": 100,
    },
    "pro": {
        "runs": 10_000,
        "concurrency": 5,
        "tool_invocations": 50_000,
        "ai_tokens": 10_000_000,
        "storage_bytes": 107_374_182_400,
        "seats": 25,
        "replays": 1_000,
        "comparisons": 500,
        "messages": 10_000,
    },
    "premium": {
        "runs": 1_000_000,
        "concurrency": 20,
        "tool_invocations": 1_000_000,
        "ai_tokens": 1_000_000_000,
        "storage_bytes": 1_099_511_627_776,
        "seats": 500,
        "replays": 100_000,
        "comparisons": 50_000,
        "messages": 1_000_000,
    },
}
COUNTER_FIELDS = {
    "runs": "run_count",
    "tool_invocations": "tool_invocations",
    "ai_tokens": "ai_tokens",
    "storage_bytes": "storage_bytes",
}
LEDGER_UNITS = {
    "runs": "run",
    "tool_invocations": "tool_invocation",
    "ai_tokens": "ai_token",
    "storage_bytes": "storage_byte",
    "messages": "message",
    "replays": "replay",
    "comparisons": "comparison",
    "seats": "seat",
}


class QuotaExceeded(Exception):
    def __init__(self, metric, used, limit):
        self.metric, self.used, self.limit = metric, used, limit
        super().__init__(f"Workspace {metric} limit reached ({used}/{limit}).")


@dataclass(frozen=True)
class Admission:
    admitted: bool
    duplicate: bool = False
    run_id: str | None = None


def enforcement_enabled() -> bool:
    return bool(getattr(settings, "BILLING_METERING_ENFORCEMENT", True))


def plan_for_workspace(workspace) -> str:
    legacy_tier = getattr(workspace, "subscription_tier", "free") or "free"
    plan = LEGACY_PLAN_EQUIVALENCE.get(legacy_tier, "free")
    try:
        subscription = workspace.subscription
    except ObjectDoesNotExist:
        return plan
    if subscription.status in {"canceled", "unpaid", "inactive", "incomplete_expired"}:
        return "free"
    if (
        subscription.status == "trialing"
        and subscription.trial_end
        and subscription.trial_end <= timezone.now()
    ):
        return "free"
    if subscription.status == "past_due" and (
        not subscription.grace_until or subscription.grace_until <= timezone.now()
    ):
        return "free"
    return plan


def entitlements_for_workspace(workspace) -> dict:
    return PLAN_ENTITLEMENTS[plan_for_workspace(workspace)].copy()


def current_period():
    today = timezone.now().date()
    return today.replace(day=1)


@transaction.atomic
def admit_usage(
    workspace_id,
    metric,
    *,
    event_key,
    quantity=1,
    run_id=None,
    step_id="",
    provider="",
    tool="",
    source="server",
    enforce_limit=True,
) -> Admission:
    """Atomically check a limit and persist one measured event; safe to retry by event_key."""
    if (
        metric not in LEDGER_UNITS
        or quantity < 1
        or not event_key
        or len(event_key) > 255
    ):
        raise ValueError("Invalid usage event.")
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    prior = UsageLedger.objects.filter(workspace=workspace, event_key=event_key).first()
    if prior:
        if (
            prior.unit != LEDGER_UNITS[metric]
            or prior.quantity != quantity
            or (str(prior.run_id) if prior.run_id else None)
            != (str(run_id) if run_id else None)
        ):
            raise ValueError("Idempotency key was already used for different usage.")
        return Admission(
            True, duplicate=True, run_id=str(prior.run_id) if prior.run_id else None
        )

    period = current_period()
    counter, _ = UsageCounter.objects.get_or_create(workspace=workspace, period=period)
    quota, _ = WorkspaceQuota.objects.get_or_create(workspace=workspace)
    plan = plan_for_workspace(workspace)
    limits = PLAN_ENTITLEMENTS[plan]

    current = 0
    field = COUNTER_FIELDS.get(metric)
    if field:
        current = int(getattr(counter, field))
    elif metric == "messages":
        current = int(
            MonthlyUsage.objects.filter(workspace=workspace, period=period)
            .values_list("message_count", flat=True)
            .first()
            or 0
        )
    elif metric == "seats":
        current = workspace.memberships.count()
        quantity = 0  # seat usage is a snapshot, not a cumulative additive event
    elif metric == "runs":
        current = int(counter.run_count)

    if (
        enforce_limit
        and enforcement_enabled()
        and metric in limits
        and current + quantity > limits[metric]
    ):
        raise QuotaExceeded(metric, current, limits[metric])
    if (
        enforce_limit
        and metric == "runs"
        and enforcement_enabled()
        and quota.active_runs >= limits["concurrency"]
    ):
        raise QuotaExceeded("concurrency", quota.active_runs, limits["concurrency"])
    if (
        enforce_limit
        and metric == "seats"
        and enforcement_enabled()
        and current > limits["seats"]
    ):
        raise QuotaExceeded("seats", current, limits["seats"])

    UsageLedger.objects.create(
        workspace=workspace,
        event_key=event_key,
        run_id=run_id,
        step_id=step_id,
        provider=provider,
        tool=tool,
        unit=LEDGER_UNITS[metric],
        quantity=quantity or current,
        measured=True,
        source=source,
    )
    if field:
        setattr(counter, field, current + quantity)
        counter.save(update_fields=[field, "updated_at"])
    elif metric == "messages":
        row, _ = MonthlyUsage.objects.get_or_create(workspace=workspace, period=period)
        row.message_count += quantity
        row.save(update_fields=["message_count", "updated_at"])
    if metric == "runs":
        quota.active_runs += 1
        quota.save(update_fields=["active_runs", "updated_at"])
        if run_id:
            ActiveRunReservation.objects.get_or_create(
                workspace=workspace, run_id=run_id
            )
    return Admission(True, run_id=str(run_id) if run_id else None)


@transaction.atomic
def release_run(workspace_id, run_id):
    reservation = (
        ActiveRunReservation.objects.select_for_update()
        .filter(workspace_id=workspace_id, run_id=run_id, status="active")
        .first()
    )
    if not reservation:
        return False
    quota, _ = WorkspaceQuota.objects.select_for_update().get_or_create(
        workspace_id=workspace_id
    )
    if quota.active_runs:
        quota.active_runs -= 1
        quota.save(update_fields=["active_runs", "updated_at"])
    reservation.status = "released"
    reservation.released_at = timezone.now()
    reservation.save(update_fields=["status", "released_at"])
    return True


@transaction.atomic
def reserve_ai_tokens(workspace_id, reservation_key, quantity, run_id=None):
    if quantity < 1 or len(reservation_key) > 255:
        raise ValueError("Invalid AI usage reservation.")
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    existing = UsageReservation.objects.filter(reservation_key=reservation_key).first()
    if existing:
        if existing.workspace_id != workspace.pk:
            raise ValueError("AI reservation belongs to a different workspace.")
        return existing.status == "reserved"
    period = current_period()
    counter, _ = UsageCounter.objects.get_or_create(workspace=workspace, period=period)
    limit = PLAN_ENTITLEMENTS[plan_for_workspace(workspace)]["ai_tokens"]
    total = counter.ai_tokens + counter.reserved_ai_tokens + quantity
    if enforcement_enabled() and total > limit:
        raise QuotaExceeded(
            "ai_tokens", counter.ai_tokens + counter.reserved_ai_tokens, limit
        )
    UsageReservation.objects.create(
        workspace=workspace,
        reservation_key=reservation_key,
        quantity=quantity,
        period=period,
        run_id=run_id,
    )
    counter.reserved_ai_tokens += quantity
    counter.save(update_fields=["reserved_ai_tokens", "updated_at"])
    return True


@transaction.atomic
def settle_ai_tokens(reservation_key, actual_quantity, *, provider, tool):
    reservation = (
        UsageReservation.objects.select_for_update()
        .filter(reservation_key=reservation_key)
        .first()
    )
    if not reservation or reservation.status != "reserved":
        return False
    counter, _ = UsageCounter.objects.select_for_update().get_or_create(
        workspace_id=reservation.workspace_id, period=reservation.period
    )
    counter.reserved_ai_tokens = max(
        0, counter.reserved_ai_tokens - reservation.quantity
    )
    counter.ai_tokens += max(0, int(actual_quantity))
    counter.save(update_fields=["reserved_ai_tokens", "ai_tokens", "updated_at"])
    UsageLedger.objects.create(
        workspace_id=reservation.workspace_id,
        event_key=f"ai:{reservation.reservation_key}",
        run_id=reservation.run_id,
        provider=provider,
        tool=tool,
        unit="ai_token",
        quantity=max(0, int(actual_quantity)),
        measured=True,
        source="provider_reported_usage",
    )
    reservation.status = "settled"
    reservation.actual_quantity = max(0, int(actual_quantity))
    reservation.settled_at = timezone.now()
    reservation.save(update_fields=["status", "actual_quantity", "settled_at"])
    return True


@transaction.atomic
def release_ai_reservation(reservation_key):
    reservation = (
        UsageReservation.objects.select_for_update()
        .filter(reservation_key=reservation_key, status="reserved")
        .first()
    )
    if not reservation:
        return False
    counter, _ = UsageCounter.objects.select_for_update().get_or_create(
        workspace_id=reservation.workspace_id, period=reservation.period
    )
    counter.reserved_ai_tokens = max(
        0, counter.reserved_ai_tokens - reservation.quantity
    )
    counter.save(update_fields=["reserved_ai_tokens", "updated_at"])
    reservation.status = "released"
    reservation.settled_at = timezone.now()
    reservation.save(update_fields=["status", "settled_at"])
    return True


def get_message_usage(workspace_id) -> int:
    return int(
        MonthlyUsage.objects.filter(workspace_id=workspace_id, period=current_period())
        .values_list("message_count", flat=True)
        .first()
        or 0
    )


@transaction.atomic
def admit_workspace_seat(workspace_id, membership_id):
    """Atomically gate a new seat; membership creation owns this reservation."""
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    existing = workspace.memberships.filter(pk=membership_id).exists()
    if existing:
        return Admission(True, duplicate=True)
    count = workspace.memberships.count()
    limit = PLAN_ENTITLEMENTS[plan_for_workspace(workspace)]["seats"]
    if enforcement_enabled() and count + 1 > limit:
        raise QuotaExceeded("seats", count, limit)
    UsageLedger.objects.create(
        workspace=workspace,
        event_key=f"seat:{membership_id}",
        unit="seat",
        quantity=1,
        measured=True,
        source="membership_create",
    )
    return Admission(True)


@transaction.atomic
def admit_storage_bytes(workspace_id, *, event_key, byte_count):
    """Record newly persisted bytes before storage writes; callers must release on failed writes."""
    if not isinstance(byte_count, int) or byte_count < 1:
        raise ValueError("Storage byte count must be a positive integer.")
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    prior = UsageLedger.objects.filter(workspace=workspace, event_key=event_key).first()
    if prior:
        if prior.unit != "storage_byte" or prior.quantity != byte_count:
            raise ValueError(
                "Idempotency key was already used for different storage usage."
            )
        return Admission(True, duplicate=True)
    period = current_period()
    counter, _ = UsageCounter.objects.get_or_create(workspace=workspace, period=period)
    quota, _ = WorkspaceQuota.objects.select_for_update().get_or_create(
        workspace=workspace
    )
    limit = PLAN_ENTITLEMENTS[plan_for_workspace(workspace)]["storage_bytes"]
    if enforcement_enabled() and quota.storage_bytes + byte_count > limit:
        raise QuotaExceeded("storage_bytes", quota.storage_bytes, limit)
    UsageLedger.objects.create(
        workspace=workspace,
        event_key=event_key,
        unit="storage_byte",
        quantity=byte_count,
        measured=True,
        source="persistent_upload",
    )
    counter.storage_bytes += byte_count
    counter.save(update_fields=["storage_bytes", "updated_at"])
    quota.storage_bytes += byte_count
    quota.save(update_fields=["storage_bytes", "updated_at"])
    return Admission(True)


@transaction.atomic
def release_storage_bytes(
    workspace_id, *, event_key, byte_count, source="retention_delete"
):
    """Credit bytes removed by a verified retention/deletion operation."""
    if not isinstance(byte_count, int) or byte_count < 1:
        raise ValueError("Storage byte count must be a positive integer.")
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    if UsageLedger.objects.filter(workspace=workspace, event_key=event_key).exists():
        return False
    UsageLedger.objects.create(
        workspace=workspace,
        event_key=event_key,
        unit="storage_byte",
        quantity=byte_count,
        measured=True,
        source=source,
        metadata={"direction": "release"},
    )
    quota, _ = WorkspaceQuota.objects.select_for_update().get_or_create(
        workspace=workspace
    )
    quota.storage_bytes = max(0, quota.storage_bytes - byte_count)
    quota.save(update_fields=["storage_bytes", "updated_at"])
    counter = UsageCounter.objects.filter(
        workspace=workspace, period=current_period()
    ).first()
    if counter:
        counter.storage_bytes = max(0, counter.storage_bytes - byte_count)
        counter.save(update_fields=["storage_bytes", "updated_at"])
    return True


@transaction.atomic
def admit_periodic_operation(workspace_id, metric, *, event_key):
    """Gate replay/comparison work atomically against monthly operation counts."""
    if metric not in {"replays", "comparisons"}:
        raise ValueError("Unsupported operation quota.")
    workspace = Workspace.objects.select_for_update().get(pk=workspace_id)
    unit = LEDGER_UNITS[metric]
    if UsageLedger.objects.filter(workspace=workspace, event_key=event_key).exists():
        return Admission(True, duplicate=True)
    period = current_period()
    used = UsageLedger.objects.filter(
        workspace=workspace, unit=unit, created_at__date__gte=period
    ).count()
    limit = PLAN_ENTITLEMENTS[plan_for_workspace(workspace)][metric]
    if enforcement_enabled() and used + 1 > limit:
        raise QuotaExceeded(metric, used, limit)
    UsageLedger.objects.create(
        workspace=workspace,
        event_key=event_key,
        unit=unit,
        quantity=1,
        measured=True,
        source="operation_start",
    )
    return Admission(True)


def increment_message_usage(
    workspace_id, amount: int = 1, event_key: str | None = None
) -> int:
    admit_usage(
        workspace_id,
        "messages",
        event_key=event_key or f"legacy-message:{uuid.uuid4()}",
        quantity=amount,
        source="legacy_chat",
    )
    return get_message_usage(workspace_id)


def get_tier_limit(tier: str) -> int:
    return PLAN_ENTITLEMENTS.get(
        LEGACY_PLAN_EQUIVALENCE.get(tier or "free", "free"), PLAN_ENTITLEMENTS["free"]
    )["messages"]


def usage_summary(workspace) -> dict:
    limits = entitlements_for_workspace(workspace)
    period = current_period()
    counter = UsageCounter.objects.filter(workspace=workspace, period=period).first()
    used = get_message_usage(workspace.id)
    message_limit = limits["messages"]
    return {
        "unit": "messages",
        "period": period.strftime("%Y-%m"),
        "measured": True,
        "used": used,
        "limit": message_limit,
        "percentage": (
            min(100, round(used / message_limit * 100)) if message_limit else 0
        ),
        "runs": {"used": counter.run_count if counter else 0, "limit": limits["runs"]},
        "tool_invocations": {
            "used": counter.tool_invocations if counter else 0,
            "limit": limits["tool_invocations"],
            "measured": True,
            "coverage": "integration registry and approved effects",
        },
        "ai_tokens": {
            "used": counter.ai_tokens if counter else 0,
            "reserved": counter.reserved_ai_tokens if counter else 0,
            "limit": limits["ai_tokens"],
            "measured": True,
            "coverage": "Groq responses with provider usage metadata",
        },
        "storage_bytes": {
            "used": getattr(
                getattr(workspace, "quota_state", None), "storage_bytes", 0
            ),
            "limit": limits["storage_bytes"],
            "measured": True,
            "coverage": "new persistent Message.file_attachment uploads; cumulative bytes, deletions are not credited",
        },
        "seats": {
            "used": workspace.memberships.count(),
            "limit": limits["seats"],
            "measured": True,
        },
        "replays": {
            "used": UsageLedger.objects.filter(
                workspace=workspace, unit="replay", created_at__date__gte=period
            ).count(),
            "limit": limits["replays"],
            "measured": True,
        },
        "comparisons": {
            "used": UsageLedger.objects.filter(
                workspace=workspace, unit="comparison", created_at__date__gte=period
            ).count(),
            "limit": limits["comparisons"],
            "measured": True,
        },
        # Legacy response field names retained for existing clients.
        "used_tokens": used,
        "total_tokens": message_limit,
    }
