"""
Audit logging service – write immutable audit records.
Never logs: passwords, tokens, secrets, or any credential material.
"""

import logging

logger = logging.getLogger("authentication.audit")


def log_event(
    action: str,
    user=None,
    email: str = "",
    provider: str = "",
    success: bool = True,
    failure_reason: str = "",
    request=None,
    metadata: dict | None = None,
) -> None:
    """
    Persist an auth event through the reliable audit stream. Persistence errors
    propagate so an authentication success cannot silently lose its evidence.
    """
    from authentication.audit_stream import append_event

    request_id = getattr(request, "request_id", "") if request else ""
    append_event(
        event_type=action,
        action=action,
        user=user,
        outcome="success" if success else "denied",
        severity="info" if success else "warning",
        metadata={**(metadata or {}), "provider": provider or ""},
        request_id=request_id,
    )
    level = logging.INFO if success else logging.WARNING
    logger.log(
        level,
        "AUDIT action=%s actor_id=%s provider=%s success=%s",
        action,
        getattr(user, "pk", None),
        provider,
        success,
    )
