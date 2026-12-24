"""Reconcile local subscription/invoice snapshots with Stripe's canonical API."""

from datetime import timedelta

import stripe
from django.core.management.base import BaseCommand
from django.utils import timezone

from authentication.models import Workspace
from billing.models import (
    ActiveRunReservation,
    StripeEventReceipt,
    UsageReservation,
    WorkspaceQuota,
)
from billing.usage import release_ai_reservation
from billing.webhooks import _sync_invoice, _sync_subscription


class Command(BaseCommand):
    help = "Reconcile billing state and mark abandoned webhook receipts retryable."

    def handle(self, *args, **options):
        customers = Workspace.objects.exclude(stripe_customer_id__isnull=True).exclude(
            stripe_customer_id=""
        )
        subscriptions_synced = 0
        invoices_synced = 0
        for workspace in customers.iterator():
            try:
                result = stripe.Subscription.list(
                    customer=workspace.stripe_customer_id, status="all", limit=100
                )
                subscriptions = (
                    result.get("data", []) if isinstance(result, dict) else result.data
                )
                if subscriptions:
                    priority = {
                        "active": 3,
                        "trialing": 3,
                        "past_due": 2,
                        "incomplete": 1,
                        "canceled": 0,
                        "unpaid": 0,
                    }
                    remote = max(
                        subscriptions,
                        key=lambda item: priority.get(item.get("status", ""), 0),
                    )
                    _sync_subscription(remote, workspace)
                    subscriptions_synced += 1
                invoice_result = stripe.Invoice.list(
                    customer=workspace.stripe_customer_id, limit=100
                )
                invoices = (
                    invoice_result.get("data", [])
                    if isinstance(invoice_result, dict)
                    else invoice_result.data
                )
                for invoice in invoices:
                    _sync_invoice(invoice)
                    invoices_synced += 1
            except Exception as exc:
                self.stderr.write(
                    f"Customer reconciliation failed ({type(exc).__name__})."
                )

        stale_before = timezone.now() - timedelta(minutes=5)
        stale_count = StripeEventReceipt.objects.filter(
            status="processing", received_at__lt=stale_before
        ).update(status="failed", error_code="stale_processing")
        stale_reservations = list(
            UsageReservation.objects.filter(
                status="reserved", created_at__lt=timezone.now() - timedelta(minutes=15)
            ).values_list("reservation_key", flat=True)
        )
        released_reservations = sum(
            1
            for reservation_key in stale_reservations
            if release_ai_reservation(reservation_key)
        )
        for quota in WorkspaceQuota.objects.all().iterator():
            actual_active = ActiveRunReservation.objects.filter(
                workspace_id=quota.workspace_id, status="active"
            ).count()
            if quota.active_runs != actual_active:
                quota.active_runs = actual_active
                quota.save(update_fields=["active_runs", "updated_at"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Reconciled subscriptions={subscriptions_synced} invoices={invoices_synced}; stale_receipts={stale_count}; released_ai_reservations={released_reservations}."
            )
        )
