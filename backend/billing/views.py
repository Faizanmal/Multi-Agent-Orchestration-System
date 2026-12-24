"""Billing API views — Stripe checkout and portal."""

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.models import WorkspaceMembership

from .services import create_checkout_session, get_customer_portal
from .usage import plan_for_workspace, usage_summary


def _resolve_workspace(request, *, billing_admin=False):
    memberships = WorkspaceMembership.objects.filter(user=request.user)
    selected = request.headers.get("X-Workspace-ID")
    if selected:
        membership = (
            memberships.filter(workspace_id=selected)
            .select_related("workspace")
            .first()
        )
    else:
        rows = list(memberships.select_related("workspace")[:2])
        membership = rows[0] if len(rows) == 1 else None
    if not membership:
        return None
    if billing_admin and membership.role != "admin":
        return None
    return membership.workspace


def _stripe_configured() -> bool:
    key = getattr(settings, "STRIPE_SECRET_KEY", "") or ""
    return bool(key) and "dummy" not in key.lower()


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_checkout_session_view(request):
    """Create a Stripe Checkout session for upgrading a plan."""
    from orchestration_contracts.product_control import feature_enabled

    if not _stripe_configured():
        return Response(
            {
                "error": "Stripe is not configured. Set STRIPE_SECRET_KEY to enable checkout.",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    price_id = request.data.get("priceId") or request.data.get("price_id")
    if not price_id:
        return Response(
            {"error": "priceId is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
    success_url = (
        request.data.get("success_url") or f"{frontend}/settings/billing?success=1"
    )
    cancel_url = (
        request.data.get("cancel_url") or f"{frontend}/settings/billing?canceled=1"
    )

    try:
        workspace = _resolve_workspace(request, billing_admin=True)
        if not workspace:
            return Response(
                {"error": "Select a workspace where you are a billing admin."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not feature_enabled("pricing", workspace.pk):
            return Response(
                {"error": "Paid plans are temporarily unavailable for this workspace."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        url = create_checkout_session(workspace, price_id, success_url, cancel_url)
        return Response({"url": url})
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception:  # noqa: BLE001
        return Response(
            {"error": "Could not create billing checkout session."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def customer_portal_view(request):
    if not _stripe_configured():
        return Response(
            {
                "error": "Stripe is not configured. Set STRIPE_SECRET_KEY to enable the customer portal.",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
    return_url = request.data.get("return_url") or f"{frontend}/settings/billing"
    try:
        workspace = _resolve_workspace(request, billing_admin=True)
        if not workspace:
            return Response(
                {"error": "Select a workspace where you are a billing admin."},
                status=status.HTTP_403_FORBIDDEN,
            )
        url = get_customer_portal(workspace, return_url)
        return Response({"url": url})
    except Exception:  # noqa: BLE001
        return Response(
            {"error": "Billing portal is unavailable."},
            status=status.HTTP_400_BAD_REQUEST,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def billing_status_view(request):
    """Return current plan/usage summary for the billing UI."""
    workspace = _resolve_workspace(request)
    if not workspace:
        return Response(
            {"error": "Select a workspace; billing usage is workspace scoped."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    tier = plan_for_workspace(workspace)
    subscription_status = None
    current_period_end = None
    cancel_at_period_end = False
    try:
        tier = plan_for_workspace(workspace)
        usage = usage_summary(workspace)
        from .models import Subscription

        subscription = Subscription.objects.filter(workspace=workspace).first()
        if subscription:
            subscription_status = subscription.status
            current_period_end = (
                subscription.current_period_end.isoformat()
                if subscription.current_period_end
                else None
            )
            cancel_at_period_end = subscription.cancel_at_period_end
        invoices = list(
            workspace.invoices.order_by("-created_at").values(
                "stripe_invoice_id",
                "amount_due",
                "amount_paid",
                "currency",
                "status",
                "created_at",
            )[:10]
        )
        invoices = [
            {**row, "created_at": row["created_at"].isoformat()} for row in invoices
        ]
    except Exception:  # noqa: BLE001
        return Response(
            {"error": "Verified billing usage is temporarily unavailable."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "plan": tier,
            "workspace_id": str(workspace.pk),
            "subscription_status": subscription_status,
            "current_period_end": current_period_end,
            "cancel_at_period_end": cancel_at_period_end,
            "usage": usage,
            "invoices": invoices,
            "stripe_configured": _stripe_configured(),
        }
    )
