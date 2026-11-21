"""Policy gateway primitives — fail closed for non-live modes."""

from __future__ import annotations

from dataclasses import dataclass

from .domain import ExecutionMode, live_writes_allowed


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    reason: str


def authorize_effect_execution(
    *,
    mode: ExecutionMode,
    is_write: bool,
    approval_granted: bool,
) -> PolicyDecision:
    if is_write and not live_writes_allowed(mode):
        return PolicyDecision(
            allowed=False,
            reason=f"live_writes_blocked_for_mode:{mode}",
        )
    if is_write and not approval_granted:
        return PolicyDecision(
            allowed=False,
            reason="approval_required",
        )
    return PolicyDecision(allowed=True, reason="ok")
