"""
Canonical domain enums and mapping to existing Django models.

These contracts are the source of truth for the vertical slice.
Persistence models live in models.py; adapters must honor these names.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EffectStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    EXECUTING = "executing"
    VERIFIED = "verified"
    FAILED = "failed"
    RECONCILE_NEEDED = "reconcile_needed"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    GRANTED = "granted"
    DENIED = "denied"
    EXPIRED = "expired"


class ExecutionMode(StrEnum):
    LIVE = "live"
    DRY_RUN = "dry_run"
    REPLAY = "replay"
    COMPARE = "compare"
    DEMO = "demo"


LIVE_WRITE_BLOCKED_MODES: Final[frozenset[ExecutionMode]] = frozenset(
    {
        ExecutionMode.DRY_RUN,
        ExecutionMode.REPLAY,
        ExecutionMode.COMPARE,
        ExecutionMode.DEMO,
    }
)


@dataclass(frozen=True, slots=True)
class ModelMapping:
    """Maps a domain concept to an existing or satellite model path."""

    concept: str
    django_label: str
    persistence: str  # existing | satellite | missing


DOMAIN_MAPPINGS: Final[tuple[ModelMapping, ...]] = (
    ModelMapping("Workflow", "workflow_builder.VisualWorkflow", "existing"),
    ModelMapping("WorkflowVersion", "workflow_builder.WorkflowVersion", "existing"),
    ModelMapping("Run", "workflow_builder.WorkflowExecution", "existing"),
    ModelMapping("StepAttempt", "orchestration_contracts.StepAttempt", "satellite"),
    ModelMapping("RunEvent", "orchestration_contracts.RunEvent", "satellite"),
    ModelMapping("Artifact", "orchestration_contracts.Artifact", "satellite"),
    ModelMapping("EffectIntent", "orchestration_contracts.EffectIntent", "satellite"),
    ModelMapping("Approval", "orchestration_contracts.Approval", "satellite"),
    ModelMapping("Replay", "orchestration_contracts.Replay", "satellite"),
    ModelMapping("Comparison", "orchestration_contracts.Comparison", "satellite"),
    ModelMapping(
        "RegressionCase", "orchestration_contracts.RegressionCase", "satellite"
    ),
    ModelMapping("UsageLedger", "billing.MonthlyUsage", "existing"),
)


def live_writes_allowed(mode: ExecutionMode) -> bool:
    """Policy primitive: replay/dry-run/compare/demo never call live write adapters."""
    return mode not in LIVE_WRITE_BLOCKED_MODES


# Existing HTTP prefixes that the vertical slice must reuse (Phase 00 inventory).
EXISTING_ROUTE_PREFIXES: Final[tuple[str, ...]] = (
    "/workflow-builder/api/",
    "/agents/api/",
    "/api/auth/",
    "/api/billing/",
    "/health/",
)
