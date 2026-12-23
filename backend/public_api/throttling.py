from django.core.cache import cache
from django.utils import timezone
from rest_framework.throttling import BaseThrottle


class PublicKeyRateThrottle(BaseThrottle):
    """Per-key fixed-window throttle; never partitions by caller-controlled ID."""

    def allow_request(self, request, view):
        key = getattr(request, "auth", None)
        if key is None:
            return False
        now = timezone.now()
        window = int(now.timestamp() // 60)
        cache_key = f"public-api-rate:{key.pk}:{window}"
        try:
            if cache.add(cache_key, 1, timeout=70):
                self.wait_seconds = 60 - now.second
                return True
            current = cache.incr(cache_key)
        except Exception:  # unavailable shared throttle storage must fail closed
            self.wait_seconds = 60 - now.second
            return False
        limit = min(max(int(key.rate_limit_per_minute), 1), 600)
        self.wait_seconds = 60 - now.second
        return current <= limit

    def wait(self):
        return getattr(self, "wait_seconds", 60)
