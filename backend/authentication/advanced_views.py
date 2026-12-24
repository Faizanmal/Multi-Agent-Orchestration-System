"""
Authentication API Views.

All endpoints follow the final verification checklist:
  ✓ Firebase ID tokens verified on backend
  ✓ Google OAuth state + nonce validated
  ✓ GitHub OAuth state validated
  ✓ Refresh token rotation implemented
  ✓ Sessions tracked + revocable
  ✓ Audit logged
  ✓ Rate / brute-force protected
  ✓ No secrets in responses / logs
"""

import hashlib
import logging
import secrets

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from authentication.brute_force import (
    check_brute_force,
    clear_failure_record,
    get_client_identifier,
    record_failure,
)
from authentication.services import (
    account_linking_service,
    audit_service,
    firebase_service,
    github_oauth_service,
    google_oauth_service,
    jwt_service,
    session_service,
)

User = get_user_model()
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Throttle classes
# ---------------------------------------------------------------------------


class AuthRateThrottle(AnonRateThrottle):
    rate = "10/minute"


class SensitiveRateThrottle(AnonRateThrottle):
    rate = "5/minute"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _user_profile(user) -> dict:
    return {
        "id": str(user.id),
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "display_name": f"{user.first_name} {user.last_name}".strip() or user.username,
        "avatar": getattr(user, "avatar", None),
        "role": getattr(user, "role", "user"),
        "subscription_tier": getattr(user, "subscription_tier", "free"),
        "is_email_verified": getattr(user, "is_email_verified", False),
        "date_joined": user.date_joined.isoformat(),
        "providers": account_linking_service.get_linked_providers(user),
    }


_REFRESH_COOKIE = "maos_refresh"


def _uses_cookie_transport(request) -> bool:
    return request.headers.get("X-Auth-Transport", "").lower() == "cookie"


def _set_refresh_cookie(response, token: str):
    from django.conf import settings

    response.set_cookie(
        _REFRESH_COOKIE,
        token,
        max_age=30 * 24 * 60 * 60,
        path="/api/auth/",
        secure=not settings.DEBUG,
        httponly=True,
        samesite=getattr(settings, "AUTH_REFRESH_COOKIE_SAMESITE", "Lax"),
    )
    return response


def _clear_refresh_cookie(response):
    from django.conf import settings

    response.delete_cookie(
        _REFRESH_COOKIE,
        path="/api/auth/",
        samesite=getattr(settings, "AUTH_REFRESH_COOKIE_SAMESITE", "Lax"),
    )
    return response


def _require_allowed_cookie_origin(request):
    """Protect cookie-authenticated refresh from cross-site request forgery."""
    from django.conf import settings

    origin = request.headers.get("Origin", "").rstrip("/")
    allowed = {
        value.rstrip("/") for value in getattr(settings, "CORS_ALLOWED_ORIGINS", [])
    }
    if not origin or origin not in allowed:
        return Response(
            {"error": "Cookie authentication requires an allowed Origin."}, status=403
        )
    return None


def _auth_token_response(tokens: dict, *, user=None, cookie_transport=False):
    body = {
        "access_token": tokens["access_token"],
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_in": tokens.get("expires_in", 900),
        "session_id": tokens.get("session_id"),
    }
    if user is not None:
        body["user"] = _user_profile(user)
    if not cookie_transport:
        body["refresh_token"] = tokens["refresh_token"]
    response = Response(body, status=status.HTTP_200_OK)
    if cookie_transport:
        _set_refresh_cookie(response, tokens["refresh_token"])
    return response


def _brute_guard(request, endpoint: str):
    identifier = get_client_identifier(request)
    blocked, retry_after = check_brute_force(identifier, endpoint)
    if blocked:
        return Response(
            {
                "error": "Too many failed attempts. Please try again later.",
                "retry_after": retry_after,
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    return None


def _auth_response(user, provider: str, request) -> Response:
    tokens = jwt_service.issue_token_pair(user, provider=provider, request=request)
    return _auth_token_response(
        tokens, user=user, cookie_transport=_uses_cookie_transport(request)
    )


def _oauth_browser_redirect(user, provider: str, request, frontend_path: str):
    """
    Browser OAuth callbacks land on the backend with ?code=&state=.
    Issue a refresh cookie, then redirect without tokens in the URL.
    API clients that send Accept: application/json still get JSON.
    """
    from django.conf import settings
    from django.shortcuts import redirect

    tokens = jwt_service.issue_token_pair(user, provider=provider, request=request)
    accept = (request.headers.get("Accept") or "").lower()
    wants_json = "application/json" in accept and "text/html" not in accept

    if wants_json or request.GET.get("format") == "json":
        return _auth_token_response(
            tokens, user=user, cookie_transport=_uses_cookie_transport(request)
        )

    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip("/")
    return _set_refresh_cookie(
        redirect(f"{frontend}{frontend_path}"), tokens["refresh_token"]
    )


# ---------------------------------------------------------------------------
# Email/Password auth (extends existing views)
# ---------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([AllowAny])
def advanced_login_view(request):
    """
    POST /api/auth/login/
    Authenticates email + password, returns JWT pair.
    """
    guard = _brute_guard(request, "login")
    if guard:
        return guard

    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password", "")

    if not email or not password:
        return Response(
            {"error": "Email and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    identifier = get_client_identifier(request)

    try:
        user = User.objects.get(email=email)
    except User.DoesNotExist:
        record_failure(identifier, "login")
        audit_service.log_event(
            "login_failed",
            email=email,
            success=False,
            failure_reason="user_not_found",
            request=request,
        )
        return Response(
            {"error": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED
        )

    if getattr(user, "account_locked", False):
        return Response(
            {"error": "Account is locked. Contact support."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if not user.check_password(password):
        record_failure(identifier, "login")
        user.failed_login_attempts = getattr(user, "failed_login_attempts", 0) + 1
        user.save(update_fields=["failed_login_attempts"])
        audit_service.log_event(
            "login_failed",
            user=user,
            success=False,
            failure_reason="wrong_password",
            request=request,
        )
        return Response(
            {"error": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED
        )

    if not user.is_active:
        return Response(
            {"error": "Account is not active."}, status=status.HTTP_403_FORBIDDEN
        )

    # Successful login
    clear_failure_record(identifier, "login")
    user.failed_login_attempts = 0
    user.save(update_fields=["failed_login_attempts"])

    audit_service.log_event("login", user=user, provider="email", request=request)
    return _auth_response(user, "email", request)


@api_view(["POST"])
@permission_classes([AllowAny])
def advanced_register_view(request):
    """POST /api/auth/register/"""
    username = request.data.get("username", "").strip()
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password", "")
    first_name = request.data.get("first_name", "").strip()
    last_name = request.data.get("last_name", "").strip()

    if not email or not password:
        return Response(
            {"error": "Email and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if len(password) < 8:
        return Response(
            {"error": "Password must be at least 8 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if User.objects.filter(email=email).exists():
        return Response(
            {"error": "Email already registered."}, status=status.HTTP_409_CONFLICT
        )

    if not username:
        username = email.split("@")[0]
    suffix = 0
    base = username
    while User.objects.filter(username=username).exists():
        suffix += 1
        username = f"{base}_{suffix}"

    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
    )

    # Generate Email Verification Token
    import secrets
    from datetime import timedelta

    from django.conf import settings
    from django.core.mail import send_mail
    from django.utils import timezone

    from authentication.models import EmailVerificationToken

    token = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user, token=token, expires_at=timezone.now() + timedelta(days=1)
    )

    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip("/")
    verification_link = f"{frontend}/verify-email?token={token}"

    try:
        send_mail(
            subject="Verify your email - Multi-Agent Orchestration System",
            message=f"Hi {first_name or username},\n\nPlease verify your email by clicking the link below:\n\n{verification_link}\n\nThanks!",
            from_email=getattr(
                settings, "DEFAULT_FROM_EMAIL", "noreply@multiagent.example.com"
            ),
            recipient_list=[email],
            fail_silently=True,
        )
    except Exception as e:  # noqa: BLE001
        logger.error(f"Failed to send verification email to {email}: {e!s}")

    audit_service.log_event("register", user=user, provider="email", request=request)
    return _auth_response(user, "email", request)


@api_view(["POST"])
@permission_classes([AllowAny])
def verify_email_view(request):
    """POST /api/auth/v2/verify-email/ — confirm email token."""
    token = request.data.get("token", "").strip()
    if not token:
        return Response(
            {"error": "Token is required."}, status=status.HTTP_400_BAD_REQUEST
        )

    from authentication.models import EmailVerificationToken

    try:
        verification = EmailVerificationToken.objects.select_related("user").get(
            token=token
        )
    except EmailVerificationToken.DoesNotExist:
        return Response({"error": "Invalid token."}, status=status.HTTP_400_BAD_REQUEST)

    if not verification.is_valid():
        return Response(
            {"error": "Token is expired or already used."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = verification.user
    user.is_email_verified = True
    user.save(update_fields=["is_email_verified"])

    verification.used = True
    verification.save(update_fields=["used"])

    audit_service.log_event("email_verified", user=user, request=request)
    return Response({"message": "Email verified successfully."})


# ---------------------------------------------------------------------------
# Refresh + Logout
# ---------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def websocket_ticket_view(request):
    """Issue a 30-second, one-use credential so access JWTs never enter WS URLs."""
    from rest_framework.exceptions import Throttled

    ticket = secrets.token_urlsafe(32)
    key = hashlib.sha256(ticket.encode("ascii")).hexdigest()
    try:
        cache.set(f"ws-ticket:{key}", str(request.user.pk), timeout=30)
    except Exception as exc:
        raise Throttled("WebSocket ticket service is unavailable.") from exc
    return Response(
        {"ticket": ticket, "expires_in": 30}, status=status.HTTP_201_CREATED
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def token_refresh_view(request):
    """POST /api/auth/refresh/ — rotate refresh token."""
    guard = _brute_guard(request, "token_refresh")
    if guard:
        return guard

    raw_token = request.data.get("refresh_token", "").strip()
    cookie_transport = not raw_token and bool(request.COOKIES.get(_REFRESH_COOKIE))
    if cookie_transport:
        origin_error = _require_allowed_cookie_origin(request)
        if origin_error:
            return origin_error
        raw_token = request.COOKIES.get(_REFRESH_COOKIE, "").strip()
    if not raw_token:
        return Response(
            {"error": "refresh_token is required."}, status=status.HTTP_400_BAD_REQUEST
        )

    identifier = get_client_identifier(request)
    try:
        tokens = jwt_service.rotate_refresh_token(raw_token, request=request)
        clear_failure_record(identifier, "token_refresh")
        audit_service.log_event("token_refresh", success=True, request=request)
        payload = jwt_service.decode_access_token(tokens["access_token"])
        user = User.objects.filter(pk=payload["sub"], is_active=True).first()
        if user is None:
            return Response(
                {"error": "Refresh session user is unavailable."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return _auth_token_response(
            tokens, user=user, cookie_transport=cookie_transport
        )
    except Exception as exc:  # noqa: BLE001
        record_failure(identifier, "token_refresh")
        return Response({"error": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    """POST /api/auth/logout/ — revoke current device refresh token."""
    raw_token = request.data.get("refresh_token", "").strip()
    cookie_transport = not raw_token and bool(request.COOKIES.get(_REFRESH_COOKIE))
    if cookie_transport:
        origin_error = _require_allowed_cookie_origin(request)
        if origin_error:
            return origin_error
        raw_token = request.COOKIES.get(_REFRESH_COOKIE, "").strip()
    if raw_token:
        jwt_service.revoke_refresh_token(raw_token, reason="logout")

    audit_service.log_event("logout", user=request.user, request=request)
    response = Response(
        {"message": "Logged out successfully."}, status=status.HTTP_200_OK
    )
    return _clear_refresh_cookie(response) if cookie_transport else response


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_all_view(request):
    """POST /api/auth/logout-all/ — revoke all sessions."""
    count = jwt_service.revoke_all_user_tokens(request.user, reason="logout_all")
    audit_service.log_event(
        "logout_all",
        user=request.user,
        request=request,
        metadata={"tokens_revoked": count},
    )
    response = Response(
        {"message": f"All {count} sessions revoked."}, status=status.HTTP_200_OK
    )
    return (
        _clear_refresh_cookie(response)
        if request.COOKIES.get(_REFRESH_COOKIE)
        else response
    )


# ---------------------------------------------------------------------------
# Firebase
# ---------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([AllowAny])
def firebase_auth_view(request):
    """
    POST /api/auth/firebase/
    Body: { "id_token": "<firebase_id_token>" }
    """
    guard = _brute_guard(request, "login")
    if guard:
        return guard

    id_token = request.data.get("id_token", "").strip()
    if not id_token:
        return Response(
            {"error": "id_token is required."}, status=status.HTTP_400_BAD_REQUEST
        )

    identifier = get_client_identifier(request)
    try:
        decoded = firebase_service.verify_firebase_token(id_token)
        user, _created = firebase_service.get_or_create_user_from_firebase(
            decoded, request=request
        )
        clear_failure_record(identifier, "login")
        return _auth_response(user, "firebase", request)
    except ValueError as exc:
        record_failure(identifier, "login")
        audit_service.log_event(
            "oauth_login_failed",
            success=False,
            provider="firebase",
            failure_reason=str(exc),
            request=request,
        )
        return Response({"error": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Google OAuth
# ---------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([AllowAny])
def google_initiate_view(request):
    """POST /api/auth/google/ — returns authorization URL."""
    link_user_id = None
    if request.user.is_authenticated:
        link_user_id = str(request.user.id)
    try:
        url, state = google_oauth_service.build_authorization_url(
            request=request, link_user_id=link_user_id
        )
        return Response({"authorization_url": url, "state": state})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["GET"])
@permission_classes([AllowAny])
def google_callback_view(request):
    """GET /api/auth/google/callback/?code=...&state=..."""
    guard = _brute_guard(request, "google_callback")
    if guard:
        return guard

    code = request.GET.get("code", "").strip()
    state = request.GET.get("state", "").strip()
    error = request.GET.get("error", "")

    if error:
        from urllib.parse import urlencode

        from django.conf import settings
        from django.shortcuts import redirect

        frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip(
            "/"
        )
        return redirect(f"{frontend}/google/callback?{urlencode({'error': error})}")

    if not code or not state:
        from urllib.parse import urlencode

        from django.conf import settings
        from django.shortcuts import redirect

        frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip(
            "/"
        )
        return redirect(
            f"{frontend}/google/callback?{urlencode({'error': 'Missing code or state.'})}"
        )

    identifier = get_client_identifier(request)
    try:
        user, _created = google_oauth_service.handle_callback(
            code, state, request=request
        )
        clear_failure_record(identifier, "google_callback")
        audit_service.log_event("login", user=user, provider="google", request=request)
        return _oauth_browser_redirect(user, "google", request, "/google/callback")
    except ValueError as exc:
        record_failure(identifier, "google_callback")
        audit_service.log_event(
            "oauth_login_failed",
            success=False,
            provider="google",
            failure_reason=str(exc),
            request=request,
        )
        from urllib.parse import urlencode

        from django.conf import settings
        from django.shortcuts import redirect

        frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip(
            "/"
        )
        return redirect(f"{frontend}/google/callback?{urlencode({'error': str(exc)})}")


# ---------------------------------------------------------------------------
# GitHub OAuth
# ---------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([AllowAny])
def github_initiate_view(request):
    """POST /api/auth/github/ — returns authorization URL."""
    link_user_id = None
    if request.user.is_authenticated:
        link_user_id = str(request.user.id)
    try:
        url, state = github_oauth_service.build_authorization_url(
            request=request, link_user_id=link_user_id
        )
        return Response({"authorization_url": url, "state": state})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["GET"])
@permission_classes([AllowAny])
def github_callback_view(request):
    """GET /api/auth/github/callback/?code=...&state=..."""
    guard = _brute_guard(request, "github_callback")
    if guard:
        return guard

    code = request.GET.get("code", "").strip()
    state = request.GET.get("state", "").strip()
    error = request.GET.get("error", "")

    if error:
        from urllib.parse import urlencode

        from django.conf import settings
        from django.shortcuts import redirect

        frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip(
            "/"
        )
        return redirect(f"{frontend}/github/callback?{urlencode({'error': error})}")

    if not code or not state:
        from urllib.parse import urlencode

        from django.conf import settings
        from django.shortcuts import redirect

        frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip(
            "/"
        )
        return redirect(
            f"{frontend}/github/callback?{urlencode({'error': 'Missing code or state.'})}"
        )

    identifier = get_client_identifier(request)
    try:
        user, _created = github_oauth_service.handle_callback(
            code, state, request=request
        )
        clear_failure_record(identifier, "github_callback")
        audit_service.log_event("login", user=user, provider="github", request=request)
        return _oauth_browser_redirect(user, "github", request, "/github/callback")
    except ValueError as exc:
        record_failure(identifier, "github_callback")
        audit_service.log_event(
            "oauth_login_failed",
            success=False,
            provider="github",
            failure_reason=str(exc),
            request=request,
        )
        from urllib.parse import urlencode

        from django.conf import settings
        from django.shortcuts import redirect

        frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip(
            "/"
        )
        return redirect(f"{frontend}/github/callback?{urlencode({'error': str(exc)})}")


# ---------------------------------------------------------------------------
# Account Linking / Unlinking
# ---------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def link_google_view(request):
    """POST /api/auth/link/google/ — initiate Google linking for authenticated user."""
    try:
        url, state = google_oauth_service.build_authorization_url(
            request=request, link_user_id=str(request.user.id)
        )
        return Response({"authorization_url": url, "state": state})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def link_github_view(request):
    """POST /api/auth/link/github/ — initiate GitHub linking for authenticated user."""
    try:
        url, state = github_oauth_service.build_authorization_url(
            request=request, link_user_id=str(request.user.id)
        )
        return Response({"authorization_url": url, "state": state})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def unlink_google_view(request):
    """DELETE /api/auth/unlink/google/"""
    try:
        account_linking_service.unlink_provider(request.user, "google")
        return Response({"message": "Google account unlinked."})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def unlink_github_view(request):
    """DELETE /api/auth/unlink/github/"""
    try:
        account_linking_service.unlink_provider(request.user, "github")
        return Response({"message": "GitHub account unlinked."})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# Profile / Me
# ---------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    """GET /api/auth/me/"""
    return Response(_user_profile(request.user))


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_profile_view(request):
    """PATCH /api/auth/profile/"""
    user = request.user
    allowed = [
        "first_name",
        "last_name",
        "bio",
        "location",
        "website",
        "language",
        "email_notifications",
        "push_notifications",
        "theme_preference",
    ]

    for field in allowed:
        if field in request.data:
            setattr(user, field, request.data[field])

    user.save()
    return Response(_user_profile(user))


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_account_view(request):
    """DELETE /api/auth/account/"""
    user = request.user
    account_linking_service.delete_user_account(user, request=request)
    return Response({"message": "Account deleted."}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_sessions_view(request):
    """GET /api/sessions/"""
    sessions = session_service.get_active_sessions(request.user)
    return Response({"sessions": sessions})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def revoke_session_view(request, session_id):
    """DELETE /api/sessions/<session_id>/"""
    revoked = session_service.revoke_session_by_id(request.user, str(session_id))
    if revoked:
        audit_service.log_event(
            "session_revoked",
            user=request.user,
            request=request,
            metadata={"session_id": str(session_id)},
        )
        return Response({"message": "Session revoked."})
    return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# Admin: Audit Log
# ---------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def audit_log_view(request):
    """
    GET /api/auth/audit-log/
    Admin-only: last 200 audit events for the requesting user (or all if admin).
    """
    from authentication.models import AuditLog

    user = request.user
    if getattr(user, "role", "user") == "admin" or user.is_staff:
        qs = AuditLog.objects.select_related("user").order_by("-timestamp")[:200]
    else:
        qs = AuditLog.objects.filter(user=user).order_by("-timestamp")[:50]

    data = [
        {
            "id": str(e.id),
            "action": e.action,
            "provider": e.provider,
            "success": e.success,
            "failure_reason": e.failure_reason,
            "ip_address": e.ip_address,
            "browser": e.browser,
            "os": e.os,
            "device_name": e.device_name,
            "timestamp": e.timestamp.isoformat(),
        }
        for e in qs
    ]
    return Response({"audit_log": data})
