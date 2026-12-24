import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from authentication.encryption_utils import encryption_util

from .models import WebhookDelivery, WebhookSubscription

logger = logging.getLogger(__name__)


def new_webhook_secret():
    return "whsec_" + secrets.token_urlsafe(32)


def seal_secret(secret):
    return encryption_util.encrypt(secret)


def emit_workspace_event(workspace_id, event_type, resource_id, status_value):
    if event_type not in {"run.status", "approval.status"}:
        return 0
    event_id = __import__("uuid").uuid4()
    payload = {
        "id": str(event_id),
        "type": event_type,
        "created_at": timezone.now().isoformat(),
        "workspace_id": str(workspace_id),
        "resource": {"id": str(resource_id), "status": str(status_value)},
    }
    # Filter the JSON field in Python for consistent behavior across PostgreSQL
    # and the SQLite-backed contract test suite.
    subscriptions = [
        row
        for row in WebhookSubscription.objects.filter(
            workspace_id=workspace_id, is_active=True, verified_at__isnull=False
        )
        if event_type in row.events
    ]
    deliveries = [
        WebhookDelivery(
            subscription=row, event_id=event_id, event_type=event_type, payload=payload
        )
        for row in subscriptions
    ]
    WebhookDelivery.objects.bulk_create(deliveries, ignore_conflicts=True)
    for delivery in deliveries:
        transaction.on_commit(
            lambda delivery_id=str(delivery.pk): deliver_public_webhook.delay(
                delivery_id
            )
        )
    return len(deliveries)


def verification_challenge(subscription, challenge):
    from security.egress import safe_fetch

    body = json.dumps(
        {
            "type": "endpoint.verify",
            "subscription_id": str(subscription.pk),
            "challenge": challenge,
        },
        separators=(",", ":"),
    ).encode()
    status, _, response, _ = safe_fetch(
        subscription.url,
        method="POST",
        body=body,
        headers={"Content-Type": "application/json"},
        timeout=5,
    )
    if not 200 <= status < 300:
        return False
    try:
        return json.loads(response).get("challenge") == challenge
    except (ValueError, AttributeError):
        return False


@shared_task(
    bind=True, name="public_api.deliver_webhook", max_retries=5, ignore_result=True
)
def deliver_public_webhook(self, delivery_id):
    row = (
        WebhookDelivery.objects.select_related("subscription")
        .filter(pk=delivery_id)
        .first()
    )
    if not row or row.status == "delivered":
        return
    subscription = row.subscription
    if not subscription.is_active or not subscription.verified_at:
        row.status = "failed"
        row.last_error_code = "endpoint_unverified_or_disabled"
        row.save(update_fields=["status", "last_error_code"])
        return
    try:
        secret = encryption_util.decrypt(subscription.secret_ciphertext)
        body = json.dumps(
            row.payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
        timestamp = str(int(time.time()))
        signature = hmac.new(
            secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        from security.egress import safe_fetch

        status_code, _, _, _ = safe_fetch(
            subscription.url,
            method="POST",
            body=body,
            timeout=8,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Id": str(row.event_id),
                "X-Webhook-Timestamp": timestamp,
                "X-Webhook-Signature": "v1=" + signature,
                "X-Webhook-Event": row.event_type,
            },
        )
        row.last_status_code = status_code
        if 200 <= status_code < 300:
            row.attempts += 1
            row.status = "delivered"
            row.delivered_at = timezone.now()
            row.last_error_code = ""
            row.save(
                update_fields=[
                    "attempts",
                    "last_status_code",
                    "status",
                    "delivered_at",
                    "last_error_code",
                ]
            )
            return
        raise RuntimeError("remote_non_2xx")
    except Exception as exc:  # body/secret/endpoint response never enter logs
        row.attempts += 1
        row.last_status_code = locals().get("status_code")
        row.last_error_code = "delivery_failed"
        if row.attempts >= 5:
            row.status = "failed"
            row.next_attempt_at = None
        else:
            delay = min(900, 2**row.attempts * 5)
            row.status = "retrying"
            row.next_attempt_at = timezone.now() + timedelta(seconds=delay)
        row.save(
            update_fields=[
                "attempts",
                "last_status_code",
                "last_error_code",
                "status",
                "next_attempt_at",
            ]
        )
        logger.warning(
            "public_webhook_delivery_failed id=%s error_type=%s",
            row.pk,
            type(exc).__name__,
        )
        if row.status == "retrying":
            raise self.retry(exc=exc, countdown=delay)
