"""
Request Logging and Monitoring Middleware
"""

import json
import logging
import time
from datetime import UTC, datetime

from django.conf import settings
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(MiddlewareMixin):
    """
    Middleware to log all HTTP requests and responses
    """

    def process_request(self, request):
        """Log incoming request"""
        request._start_time = time.time()

        # Never log headers, query values, bodies or raw paths: these can carry
        # credentials and customer identifiers.

    def process_response(self, request, response):
        """Log outgoing response"""
        if hasattr(request, "_start_time"):
            duration = time.time() - request._start_time

            # Log response details
            logger.info(
                "http_request method=%s route=%s status=%s duration_ms=%.2f correlation_id=%s",
                request.method,
                _route_template(request),
                response.status_code,
                duration * 1000,
                getattr(request, "request_id", "unknown"),
            )

            # Add response time header
            response["X-Response-Time"] = f"{duration:.3f}s"

        return response

    def process_exception(self, request, exception):
        """Log exceptions"""
        logger.error(
            "http_exception method=%s route=%s exception_type=%s correlation_id=%s",
            request.method,
            _route_template(request),
            type(exception).__name__,
            getattr(request, "request_id", "unknown"),
        )


class APIMetricsMiddleware(MiddlewareMixin):
    """
    Middleware to collect API metrics
    """

    def process_request(self, request):
        """Start timing request"""
        request._metrics_start = time.time()

    def process_response(self, request, response):
        """Collect metrics"""
        if hasattr(request, "_metrics_start"):
            duration = time.time() - request._metrics_start

            # Store metrics (can be sent to monitoring system)
            metrics = {
                "method": request.method,
                "status_code": response.status_code,
                "duration_ms": round(duration * 1000, 2),
                "timestamp": datetime.now(UTC).isoformat(),
                "route": _route_template(request),
                "correlation_id": getattr(request, "request_id", "unknown"),
            }

            # Log slow requests
            if duration > 1.0:  # Slower than 1 second
                logger.warning(f"Slow request detected: {json.dumps(metrics)}")

            # Add metrics to response headers
            response["X-Request-Duration-Ms"] = str(metrics["duration_ms"])

        return response


class ErrorTrackingMiddleware(MiddlewareMixin):
    """
    Middleware to track and log errors
    """

    def process_exception(self, request, exception):
        """Track exceptions"""
        error_data = {
            "type": type(exception).__name__,
            "route": _route_template(request),
            "method": request.method,
            "correlation_id": getattr(request, "request_id", "unknown"),
            "timestamp": datetime.now(UTC).isoformat(),
        }

        logger.error(f"Error tracked: {json.dumps(error_data)}")

        # Could send to error tracking service (Sentry, etc.)
        if hasattr(settings, "SENTRY_DSN"):
            # Send to Sentry
            pass


class CORSDebugMiddleware(MiddlewareMixin):
    """
    Middleware to debug CORS issues
    """

    def process_request(self, request):
        """Log CORS-related headers"""
        if settings.DEBUG:
            # Origin may identify a customer domain; avoid logging it.
            logger.debug("cors_request route=%s", _route_template(request))

    def process_response(self, request, response):
        """Log CORS response headers"""
        if settings.DEBUG:
            cors_headers = {k for k in response if k.startswith("Access-Control-")}
            if cors_headers:
                logger.debug(
                    "cors_response route=%s headers=%s",
                    _route_template(request),
                    sorted(cors_headers),
                )
        return response


def _route_template(request):
    match = getattr(request, "resolver_match", None)
    return getattr(match, "route", None) or "unmatched"
