import logging
import time

from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class PerformanceTrackingMiddleware(MiddlewareMixin):
    """
    Middleware to track performance metrics for agent operations
    """

    def process_request(self, request):
        """Record the start time of the request"""
        request.start_time = time.time()

    def process_response(self, request, response):
        """Calculate and log the response time"""
        if hasattr(request, "start_time"):
            duration = time.time() - request.start_time

            # Log performance metrics
            logger.info(
                "request_performance method=%s route=%s status=%s duration_ms=%.2f correlation_id=%s",
                request.method,
                _route_template(request),
                response.status_code,
                duration * 1000,
                getattr(request, "request_id", "unknown"),
            )

            # Add performance headers for debugging
            response["X-Response-Time"] = f"{duration:.4f}s"

            # For agent-related endpoints, log additional metrics
            if "/agents/" in _route_template(request):
                logger.info(
                    "agent_request_performance route=%s duration_ms=%.2f correlation_id=%s",
                    _route_template(request),
                    duration * 1000,
                    getattr(request, "request_id", "unknown"),
                )

        return response

    def process_exception(self, request, exception):
        """Log exceptions with performance context"""
        if hasattr(request, "start_time"):
            duration = time.time() - request.start_time
            logger.error(
                "request_exception method=%s route=%s duration_ms=%.2f exception_type=%s correlation_id=%s",
                request.method,
                _route_template(request),
                duration * 1000,
                type(exception).__name__,
                getattr(request, "request_id", "unknown"),
            )


def _route_template(request):
    match = getattr(request, "resolver_match", None)
    return getattr(match, "route", None) or "unmatched"
