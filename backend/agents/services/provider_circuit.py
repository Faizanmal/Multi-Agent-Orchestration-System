"""Small cross-process cache-backed circuit breaker for model providers."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)


class ProviderCircuitOpen(RuntimeError):
    """Raised when a provider is cooling down or another probe owns the lease."""

    def __init__(self, message, retry_after=1):
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))


def _keys(provider):
    # Fixed provider identifiers only; never use tenant or request values here.
    name = "".join(ch for ch in str(provider).lower() if ch.isalnum() or ch in "-_:")[
        :48
    ]
    root = f"provider-circuit:{name}"
    return f"{root}:failures", f"{root}:open_until", f"{root}:probe"


def _config():
    return {
        "threshold": max(
            1, int(getattr(settings, "PROVIDER_CIRCUIT_FAILURE_THRESHOLD", 5))
        ),
        "window": max(
            5, int(getattr(settings, "PROVIDER_CIRCUIT_FAILURE_WINDOW_SECONDS", 60))
        ),
        "cooldown": max(
            5, int(getattr(settings, "PROVIDER_CIRCUIT_COOLDOWN_SECONDS", 30))
        ),
        "probe_lease": max(
            5, int(getattr(settings, "PROVIDER_CIRCUIT_PROBE_LEASE_SECONDS", 20))
        ),
    }


def _check(provider):
    failures_key, open_key, probe_key = _keys(provider)
    now = time.time()
    open_until = cache.get(open_key)
    if open_until is None:
        return None
    if float(open_until) > now:
        raise ProviderCircuitOpen(
            "Provider circuit is cooling down.", float(open_until) - now
        )
    conf = _config()
    if not cache.add(probe_key, True, timeout=conf["probe_lease"]):
        raise ProviderCircuitOpen(
            "Provider recovery probe is already in progress.", conf["probe_lease"]
        )
    return failures_key, open_key, probe_key


def _retry_delay(exc):
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) or {}
    value = headers.get("retry-after") or headers.get("Retry-After")
    try:
        return min(max(int(float(value)), 0), 300) if value is not None else None
    except (TypeError, ValueError):
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            return min(max(int((when - datetime.now(UTC)).total_seconds()), 0), 300)
        except (TypeError, ValueError, OverflowError):
            return None


def _mark_failure(provider, retry_delay=None, probe_keys=None):
    failures_key, open_key, probe_key = _keys(provider)
    conf = _config()
    try:
        if probe_keys:
            cache.delete(probe_key)
        cache.add(failures_key, 0, timeout=conf["window"])
        failures = cache.incr(failures_key)
        if failures >= conf["threshold"] or retry_delay is not None:
            cooldown = max(conf["cooldown"], retry_delay or 0)
            cache.set(
                open_key, time.time() + cooldown, timeout=cooldown + conf["probe_lease"]
            )
            logger.warning(
                "provider_circuit_open provider=%s retry_after_seconds=%s",
                str(provider).split(":", 1)[0],
                cooldown,
            )
    except Exception:
        pass


def call(provider, operation):
    """Run operation behind a circuit; cache failures across workers when available."""
    try:
        probe_keys = _check(provider)
    except ProviderCircuitOpen:
        raise
    except Exception:
        probe_keys = None
    failures_key, open_key, probe_key = _keys(provider)
    conf = _config()
    try:
        result = operation()
    except Exception as exc:
        _mark_failure(provider, _retry_delay(exc), probe_keys)
        raise
    if isinstance(result, dict) and result.get("status") == "error":
        retry_delay = result.get("retry_after")
        try:
            retry_delay = (
                min(max(int(retry_delay), 0), 300) if retry_delay is not None else None
            )
        except (TypeError, ValueError):
            retry_delay = None
        status_code = result.get("status_code")
        if status_code == 429 and retry_delay is None:
            retry_delay = conf["cooldown"]
        if retry_delay is not None:
            result.setdefault("retry_after", retry_delay)
        _mark_failure(provider, retry_delay, probe_keys)
        return result
    try:
        if probe_keys:
            cache.delete(probe_key)
        cache.delete(failures_key)
        cache.delete(open_key)
    except Exception:
        pass
    return result


def state(provider):
    """Return a bounded breaker state for operator diagnostics."""
    try:
        _, open_key, probe_key = _keys(provider)
        until = cache.get(open_key)
        if until is None:
            return "closed"
        if float(until) > time.time():
            return "open"
        return "half_open" if cache.get(probe_key) else "half_open_available"
    except Exception:
        return "unknown"
