import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.models import WorkspaceMembership

from .models import WebhookSubscription
from .webhook_service import new_webhook_secret, seal_secret, verification_challenge


def _admin(request, workspace_id):
    membership = WorkspaceMembership.objects.filter(
        user=request.user, workspace_id=workspace_id, role="admin"
    ).first()
    if not membership:
        raise PermissionDenied(
            {
                "code": "workspace_admin_required",
                "message": "Workspace administrator access is required.",
            }
        )
    return membership.workspace


class WebhookSubscriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id):
        workspace = _admin(request, workspace_id)
        rows = WebhookSubscription.objects.filter(workspace=workspace).order_by(
            "-created_at"
        )
        return Response(
            {
                "data": [
                    {
                        "id": str(row.pk),
                        "url": row.url,
                        "events": row.events,
                        "verified": row.verified_at is not None,
                        "active": row.is_active,
                        "created_at": row.created_at,
                    }
                    for row in rows
                ]
            }
        )

    def post(self, request, workspace_id):
        workspace = _admin(request, workspace_id)
        url = request.data.get("url", "")
        events = request.data.get("events")
        parsed = urlsplit(url) if isinstance(url, str) else None
        if (
            not parsed
            or parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise ValidationError(
                {
                    "code": "invalid_webhook_url",
                    "message": "Webhook URL must be credential-free HTTPS.",
                }
            )
        if (
            not isinstance(events, list)
            or not events
            or len(events) != len(set(events))
            or not set(events).issubset({"run.status", "approval.status"})
        ):
            raise ValidationError(
                {
                    "code": "invalid_webhook_events",
                    "message": "Choose run.status and/or approval.status.",
                }
            )
        secret = new_webhook_secret()
        challenge = secrets.token_urlsafe(32)
        row = WebhookSubscription.objects.create(
            workspace=workspace,
            created_by=request.user,
            url=url,
            events=events,
            secret_ciphertext=seal_secret(secret),
            challenge_hash=hashlib.sha256(challenge.encode()).hexdigest(),
            challenge_expires_at=timezone.now() + timedelta(minutes=15),
        )
        from authentication.audit_stream import append_event

        append_event(
            event_type="developer_webhook.created",
            action="developer_webhook_created",
            user=request.user,
            workspace_id=workspace.pk,
            target_type="webhook_subscription",
            target_id=row.pk,
            metadata={"url_host": parsed.hostname, "events": events},
        )
        return Response(
            {
                "id": str(row.pk),
                "signing_secret": secret,
                "verification_challenge": challenge,
                "verified": False,
                "warning": "Store both values now. The secret is shown once; endpoint verification is required before delivery.",
            },
            status=status.HTTP_201_CREATED,
        )


class WebhookVerifyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, workspace_id, subscription_id):
        workspace = _admin(request, workspace_id)
        row = get_object_or_404(
            WebhookSubscription.objects.filter(workspace=workspace), pk=subscription_id
        )
        if row.verified_at:
            return Response({"id": str(row.pk), "verified": True})
        challenge = request.data.get("challenge", "")
        supplied = hashlib.sha256(str(challenge).encode()).hexdigest()
        if (
            not challenge
            or row.challenge_expires_at <= timezone.now()
            or not __import__("hmac").compare_digest(supplied, row.challenge_hash)
        ):
            raise ValidationError(
                {
                    "code": "invalid_challenge",
                    "message": "Provide the one-time challenge returned when creating the endpoint.",
                }
            )
        try:
            valid = verification_challenge(row, challenge)
        except Exception as exc:
            from security.egress import EgressDenied

            if isinstance(exc, EgressDenied):
                raise ValidationError(
                    {
                        "code": "endpoint_verification_denied",
                        "message": "Endpoint verification failed outbound security policy.",
                    }
                ) from exc
            raise
        if not valid:
            raise ValidationError(
                {
                    "code": "endpoint_verification_failed",
                    "message": "Endpoint did not echo the challenge over the allowlisted HTTPS connection.",
                }
            )
        row.verified_at = timezone.now()
        row.challenge_hash = ""
        row.save(update_fields=["verified_at", "challenge_hash"])
        from authentication.audit_stream import append_event

        append_event(
            event_type="developer_webhook.verified",
            action="developer_webhook_verified",
            user=request.user,
            workspace_id=workspace.pk,
            target_type="webhook_subscription",
            target_id=row.pk,
            metadata={"event_types": row.events},
        )
        return Response({"id": str(row.pk), "verified": True})


class WebhookDeliveryListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id, subscription_id):
        workspace = _admin(request, workspace_id)
        row = get_object_or_404(
            WebhookSubscription.objects.filter(workspace=workspace), pk=subscription_id
        )
        try:
            page = int(request.query_params.get("page", "1"))
            size = int(request.query_params.get("page_size", "50"))
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                {
                    "code": "invalid_pagination",
                    "message": "page and page_size must be integers.",
                }
            ) from exc
        if page < 1 or size < 1 or size > 100:
            raise ValidationError(
                {
                    "code": "invalid_pagination",
                    "message": "page must be positive and page_size must be 1..100.",
                }
            )
        query = row.deliveries.order_by("-created_at")
        rows = list(query[(page - 1) * size : page * size])
        return Response(
            {
                "data": [
                    {
                        "id": str(item.pk),
                        "event_id": str(item.event_id),
                        "event_type": item.event_type,
                        "status": item.status,
                        "attempts": item.attempts,
                        "next_attempt_at": item.next_attempt_at,
                        "last_status_code": item.last_status_code,
                        "last_error_code": item.last_error_code,
                        "created_at": item.created_at,
                        "delivered_at": item.delivered_at,
                    }
                    for item in rows
                ],
                "pagination": {"page": page, "page_size": size, "total": query.count()},
            }
        )
