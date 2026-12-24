"""Sanitized, sequenced audit events and tamper-evident chain verification."""

from __future__ import annotations

import hashlib
import json
import re

from django.db import transaction
from django.utils import timezone

from authentication.models import AuditChainHead, AuditLog

_SENSITIVE = re.compile(
    r"(token|secret|password|credential|api.?key|authorization|cookie|email|phone)",
    re.IGNORECASE,
)
_MASK = "[REDACTED]"


def sanitize(value, key=""):
    if _SENSITIVE.search(str(key)):
        return _MASK
    if isinstance(value, dict):
        return {str(k): sanitize(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        # Avoid accidental bearer/API-key material in free-form metadata.
        value = re.sub(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", value)
        value = re.sub(
            r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
            "[REDACTED]",
            value,
            flags=re.IGNORECASE,
        )
        value = re.sub(
            r"(?i)\b(sk|pk|ghp|github_pat|xox[baprs])-?[A-Za-z0-9_-]{12,}\b",
            "[REDACTED]",
            value,
        )
        return value[:4000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return "[UNSUPPORTED_VALUE]"


def _canonical(payload):
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def append_event(
    *,
    event_type: str,
    action: str | None = None,
    user=None,
    workspace_id=None,
    outcome="success",
    severity="info",
    target_type="",
    target_id="",
    correlation_id="",
    metadata=None,
    success=None,
    provider="",
    request_id="",
) -> AuditLog:
    """Append one event. Call inside the critical decision's transaction where possible."""
    now = timezone.now()
    clean = sanitize(metadata or {})
    is_success = outcome in {"success", "verified", "completed", "granted", "published"}
    with transaction.atomic():
        head = AuditChainHead.objects.select_for_update().get(pk=1)
        seq = head.sequence + 1
        payload = {
            "sequence": seq,
            "event_type": event_type,
            "action": action or event_type[:50],
            "workspace_id": str(workspace_id) if workspace_id else None,
            "actor_id": str(user.pk) if user else None,
            "workspace_ref": str(workspace_id) if workspace_id else "",
            "actor_ref": str(user.pk) if user else "",
            "outcome": outcome,
            "severity": severity,
            "target_type": target_type,
            "target_id": str(target_id)[:128] if target_id else "",
            "correlation_id": str(correlation_id)[:128] if correlation_id else "",
            "metadata": clean,
            "previous_hash": head.latest_hash,
        }
        row = AuditLog(
            user=user if getattr(user, "pk", None) else None,
            user_email="",
            action=(action or event_type)[:50],
            provider=provider[:20],
            success=is_success if success is None else success,
            failure_reason="" if is_success else outcome[:255],
            metadata=clean,
            request_id=request_id[:64],
            timestamp=now,
            workspace_id=workspace_id,
            event_type=event_type[:100],
            severity=severity,
            outcome=outcome[:24],
            target_type=target_type[:100],
            target_id=payload["target_id"],
            correlation_id=payload["correlation_id"],
            sequence=seq,
            actor_ref=payload["actor_ref"],
            workspace_ref=payload["workspace_ref"],
            previous_hash=head.latest_hash,
            integrity_hash="",
        )
        row._audit_append_authorized = True
        row.save()
        payload["timestamp"] = row.timestamp.isoformat()
        digest = hashlib.sha256(_canonical(payload).encode()).hexdigest()
        AuditLog._base_manager.filter(pk=row.pk).update(integrity_hash=digest)
        row.integrity_hash = digest
        head.sequence, head.latest_hash = seq, digest
        head._audit_writer = True
        head.save(update_fields=["sequence", "latest_hash", "updated_at"])
        return row


def verify_chain() -> dict:
    """Recompute all event hashes; detects gaps, edits, reorder and stale heads."""
    expected_previous = ""
    count = 0
    for row in AuditLog.objects.filter(sequence__isnull=False).order_by("sequence"):
        count += 1
        if row.sequence != count or row.previous_hash != expected_previous:
            return {
                "valid": False,
                "checked": count,
                "sequence": row.sequence,
                "reason": "sequence_or_link_mismatch",
            }
        payload = {
            "sequence": row.sequence,
            "event_type": row.event_type,
            "action": row.action,
            "workspace_id": row.workspace_ref
            or (str(row.workspace_id) if row.workspace_id else None),
            "actor_id": row.actor_ref or (str(row.user_id) if row.user_id else None),
            "workspace_ref": row.workspace_ref
            or (str(row.workspace_id) if row.workspace_id else ""),
            "actor_ref": row.actor_ref or (str(row.user_id) if row.user_id else ""),
            "outcome": row.outcome,
            "severity": row.severity,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "correlation_id": row.correlation_id,
            "metadata": sanitize(row.metadata),
            "timestamp": row.timestamp.isoformat(),
            "previous_hash": row.previous_hash,
        }
        actual = hashlib.sha256(_canonical(payload).encode()).hexdigest()
        if actual != row.integrity_hash:
            return {
                "valid": False,
                "checked": count,
                "sequence": row.sequence,
                "reason": "hash_mismatch",
            }
        expected_previous = actual
    head = AuditChainHead.objects.filter(pk=1).first()
    if not head or head.sequence != count or head.latest_hash != expected_previous:
        return {
            "valid": False,
            "checked": count,
            "sequence": count,
            "reason": "head_mismatch",
        }
    return {
        "valid": True,
        "checked": count,
        "sequence": count,
        "latest_hash": expected_previous,
    }
