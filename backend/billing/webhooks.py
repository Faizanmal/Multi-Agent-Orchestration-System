import hashlib
import logging
from datetime import UTC, datetime
from decimal import Decimal

import stripe
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from authentication.models import Workspace

from .models import Invoice, StripeEventReceipt, Subscription
from .services import tier_for_price

logger = logging.getLogger(__name__)


def _value(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _workspace_for(obj):
    metadata = _value(obj, "metadata", {}) or {}
    customer = _value(obj, "customer")
    customer_id = _value(customer, "id", customer)
    if not customer_id:
        return None
    workspace = Workspace.objects.filter(stripe_customer_id=customer_id).first()
    if not workspace:
        return None
    metadata_workspace_id = _value(metadata, "workspace_id")
    if metadata_workspace_id and str(metadata_workspace_id) != str(workspace.pk):
        logger.warning(
            "Stripe event metadata did not match the stored customer workspace"
        )
        return None
    return workspace


def _subscription_price_id(subscription):
    items = _value(subscription, "items", {}) or {}
    data = _value(items, "data", []) or []
    if not data:
        return None
    price = _value(data[0], "price", {}) or {}
    return _value(price, "id")


def _as_datetime(timestamp):
    if not timestamp:
        return None
    return datetime.fromtimestamp(int(timestamp), tz=UTC)


def _sync_subscription(subscription, workspace=None, event_created=0):
    workspace = workspace or _workspace_for(subscription)
    if not workspace:
        logger.warning("Stripe subscription could not be matched to a workspace")
        return

    status = _value(subscription, "status", "inactive")
    price_id = _subscription_price_id(subscription)
    paid_tier = tier_for_price(price_id)
    entitled = status in {"active", "trialing"}
    tier = paid_tier if entitled and paid_tier else "free"

    with transaction.atomic():
        current = (
            Subscription.objects.select_for_update().filter(workspace=workspace).first()
        )
        if current and event_created and event_created < current.last_event_created:
            return False
        values = {
            "stripe_subscription_id": _value(subscription, "id"),
            "status": status,
            "current_period_end": _as_datetime(
                _value(subscription, "current_period_end")
            ),
            "cancel_at_period_end": bool(
                _value(subscription, "cancel_at_period_end", False)
            ),
            "trial_end": _as_datetime(_value(subscription, "trial_end")),
            "last_event_created": max(
                event_created or 0, current.last_event_created if current else 0
            ),
        }
        if status == "past_due":
            from datetime import timedelta

            grace_days = max(0, int(getattr(settings, "BILLING_GRACE_PERIOD_DAYS", 7)))
            if current and current.status == "past_due" and current.grace_until:
                values["grace_until"] = current.grace_until
            else:
                values["grace_until"] = timezone.now() + timedelta(days=grace_days)
            if (
                values["grace_until"] > timezone.now()
                and current
                and current.status in {"active", "trialing", "past_due"}
            ):
                tier = paid_tier or workspace.subscription_tier
        else:
            values["grace_until"] = None
        if current:
            for field, value in values.items():
                setattr(current, field, value)
            current.save()
        else:
            current = Subscription.objects.create(workspace=workspace, **values)
        workspace.subscription_tier = tier
        customer = _value(subscription, "customer")
        customer_id = _value(customer, "id", customer)
        update_fields = ["subscription_tier", "updated_at"]
        if customer_id and workspace.stripe_customer_id != customer_id:
            workspace.stripe_customer_id = customer_id
            update_fields.append("stripe_customer_id")
        workspace.save(update_fields=update_fields)
    return True


def _sync_invoice(invoice, event_created=0):
    workspace = _workspace_for(invoice)
    invoice_id = _value(invoice, "id")
    if not workspace or not invoice_id:
        return
    with transaction.atomic():
        current = (
            Invoice.objects.select_for_update()
            .filter(stripe_invoice_id=invoice_id)
            .first()
        )
        if current and event_created and event_created < current.last_event_created:
            return False
        defaults = {
            "workspace": workspace,
            "amount_due": Decimal(_value(invoice, "amount_due", 0)) / 100,
            "amount_paid": Decimal(_value(invoice, "amount_paid", 0)) / 100,
            "status": _value(invoice, "status", "open"),
            "currency": str(_value(invoice, "currency", "usd"))[:3].lower(),
            "last_event_created": max(
                event_created or 0, current.last_event_created if current else 0
            ),
        }
        if current:
            for field, value in defaults.items():
                setattr(current, field, value)
            current.save()
        else:
            Invoice.objects.create(stripe_invoice_id=invoice_id, **defaults)
    return True


def _handle_event(event):
    event_type = _value(event, "type")
    data = _value(event, "data", {}) or {}
    obj = _value(data, "object", {}) or {}
    created = int(_value(event, "created", 0) or 0)
    if event_type == "checkout.session.completed":
        workspace = _workspace_for(obj)
        subscription_id = _value(obj, "subscription")
        if workspace and subscription_id:
            subscription = stripe.Subscription.retrieve(subscription_id)
            _sync_subscription(subscription, workspace, created)
    elif event_type in {
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    }:
        subscription_id = _value(obj, "id")
        canonical = (
            stripe.Subscription.retrieve(subscription_id) if subscription_id else obj
        )
        _sync_subscription(canonical, event_created=created)
    elif event_type in {
        "invoice.paid",
        "invoice.payment_failed",
        "invoice.finalized",
        "invoice.updated",
    }:
        _sync_invoice(obj, created)
        subscription_id = _value(obj, "subscription")
        if event_type in {"invoice.payment_failed", "invoice.paid"} and subscription_id:
            subscription = stripe.Subscription.retrieve(subscription_id)
            _sync_subscription(subscription, event_created=created)
    elif event_type == "charge.refunded":
        invoice_id = _value(obj, "invoice")
        if invoice_id:
            invoice = Invoice.objects.filter(
                stripe_invoice_id=invoice_id, last_event_created__lt=created
            ).first()
            if invoice:
                Invoice.objects.filter(pk=invoice.pk).update(
                    status="refunded",
                    amount_paid=Decimal("0.00"),
                    last_event_created=created,
                )
                from authentication.audit_stream import append_event

                append_event(
                    event_type="billing.refund_applied",
                    action="billing_refund_applied",
                    workspace_id=invoice.workspace_id,
                    outcome="success",
                    severity="warning",
                    target_type="invoice",
                    target_id=invoice.pk,
                    metadata={
                        "currency": invoice.currency,
                        "amount_paid": "0.00",
                        "source": "stripe_webhook",
                    },
                )


@require_POST
@csrf_exempt
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE")
    endpoint_secret = getattr(settings, "STRIPE_WEBHOOK_SECRET", "whsec_dummy")

    if not endpoint_secret or endpoint_secret == "whsec_dummy":
        logger.error(
            "Stripe webhook rejected because STRIPE_WEBHOOK_SECRET is not configured"
        )
        return HttpResponse(status=503)

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, endpoint_secret)
    except ValueError:
        return HttpResponse(status=400)
    except Exception as exc:
        if type(exc).__name__ == "SignatureVerificationError":
            return HttpResponse(status=400)
        raise

    try:
        event_id = _value(event, "id")
        event_type = _value(event, "type")
        event_created = int(_value(event, "created", 0) or 0)
        if not event_id or not event_type:
            return HttpResponse(status=400)
        digest = hashlib.sha256(payload).hexdigest()
        with transaction.atomic():
            receipt, created = StripeEventReceipt.objects.get_or_create(
                event_id=event_id,
                defaults={
                    "event_type": event_type,
                    "stripe_created": event_created,
                    "payload_sha256": digest,
                },
            )
            receipt = StripeEventReceipt.objects.select_for_update().get(pk=receipt.pk)
            if not created and receipt.status == "processed":
                if receipt.payload_sha256 != digest:
                    return HttpResponse(status=400)
                return HttpResponse(status=200)
            if receipt.payload_sha256 != digest:
                return HttpResponse(status=400)
            receipt.attempts += 1
            receipt.status = "processing"
            receipt.save(update_fields=["attempts", "status"])
            _handle_event(event)
            receipt.status = "processed"
            receipt.processed_at = timezone.now()
            receipt.error_code = ""
            receipt.save(update_fields=["status", "processed_at", "error_code"])
    except Exception:
        logger.exception("Failed to process Stripe event")
        if "receipt" in locals():
            StripeEventReceipt.objects.filter(pk=receipt.pk).update(
                status="failed",
                error_code="processing_failed",
                attempts=F("attempts") + 1,
            )
        return HttpResponse(status=500)

    return HttpResponse(status=200)
