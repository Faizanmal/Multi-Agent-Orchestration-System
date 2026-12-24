"""Low-cardinality operational run health backed by persisted run records."""

from datetime import timedelta
from statistics import median

from django.conf import settings
from django.utils import timezone
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView


class RunObservabilityView(APIView):
    permission_classes = (IsAdminUser,)

    def get(self, request):
        from orchestration_contracts.models import Approval, StepAttempt
        from workflow_builder.models import WorkflowExecution

        observed_at = timezone.now()
        since = observed_at - timedelta(hours=24)
        runs = list(
            WorkflowExecution.objects.filter(created_at__gte=since)
            .only(
                "id",
                "status",
                "created_at",
                "started_at",
                "completed_at",
                "duration_ms",
                "output_data",
            )
            .order_by("-created_at")[:1000]
        )
        finished = [r for r in runs if r.completed_at and r.duration_ms is not None]
        queue_wait = [
            max(int((r.started_at - r.created_at).total_seconds() * 1000), 0)
            for r in runs
            if r.started_at
        ]
        completed = [r for r in runs if r.status == "completed"]
        integrity = [
            r for r in completed if r.output_data is not None and r.run_events.exists()
        ]
        event_freshness = []
        active_runs = [r for r in runs if r.status in ("queued", "running", "stalled")]
        for run in active_runs[:200]:
            last = run.run_events.order_by("-sequence").only("created_at").first()
            last_update = (
                last.created_at if last else (run.started_at or run.created_at)
            )
            event_freshness.append(
                max(int((observed_at - last_update).total_seconds() * 1000), 0)
            )
        stuck_threshold = int(getattr(settings, "RUN_STUCK_AFTER_SECONDS", 0) or 0)
        stuck_runs = []
        if stuck_threshold > 0:
            active_all = (
                WorkflowExecution.objects.filter(
                    status__in=("queued", "running", "stalled")
                )
                .only("id", "status", "created_at", "started_at")
                .order_by("created_at")[:1000]
            )
            for run in active_all:
                last = run.run_events.order_by("-sequence").only("created_at").first()
                last_update = (
                    last.created_at if last else (run.started_at or run.created_at)
                )
                age_ms = max(int((observed_at - last_update).total_seconds() * 1000), 0)
                if age_ms >= stuck_threshold * 1000:
                    stuck_runs.append(
                        {
                            "run_id": str(run.pk),
                            "status": run.status,
                            "last_update_age_ms": age_ms,
                        }
                    )
        retried_run_ids = set(
            StepAttempt.objects.filter(
                run_id__in=[r.pk for r in runs], attempt_number__gt=1
            )
            .values_list("run_id", flat=True)
            .distinct()
        )
        from api_integrations.models import APICallResult

        call_rows = list(
            APICallResult.objects.filter(timestamp__gte=since)
            .select_related("integration")
            .only("status", "response_time", "integration__category")[:5000]
        )
        provider_categories = {}
        for row in call_rows:
            bucket = provider_categories.setdefault(
                row.integration.category, {"durations": [], "errors": 0, "calls": 0}
            )
            bucket["durations"].append(round(row.response_time, 2))
            bucket["errors"] += row.status != "success"
            bucket["calls"] += 1
        from agents.services.provider_circuit import state as circuit_state
        from authentication.models import AuditLog
        from billing.models import StripeEventReceipt

        receipts = list(
            StripeEventReceipt.objects.filter(received_at__gte=since).only(
                "received_at", "processed_at"
            )[:5000]
        )
        webhook_lag = [
            max(int((r.processed_at - r.received_at).total_seconds() * 1000), 0)
            for r in receipts
            if r.processed_at
        ]

        def measured(values):
            return {
                "sample_count": len(values),
                "median": round(median(values), 2) if values else None,
                "min": min(values) if values else None,
                "max": max(values) if values else None,
            }

        return Response(
            {
                "window": {"from": since, "to": observed_at, "sample_cap": 1000},
                "run_count": len(runs),
                "completion_integrity": {
                    "completed_count": len(completed),
                    "with_output_and_durable_event_count": len(integrity),
                    "observed_ratio": (
                        round(len(integrity) / len(completed), 4) if completed else None
                    ),
                },
                "run_duration_ms": measured([r.duration_ms for r in finished]),
                "queue_wait_ms": measured(queue_wait),
                "event_freshness_ms": measured(event_freshness),
                "provider_calls": {
                    "sample_count": len(call_rows),
                    "by_category": {
                        category: {
                            "calls": values["calls"],
                            "error_ratio": round(values["errors"] / values["calls"], 4),
                            "latency_ms": measured(values["durations"]),
                        }
                        for category, values in sorted(provider_categories.items())
                    },
                },
                "provider_circuit_breakers": {"groq": circuit_state("groq")},
                "stuck_run_alert": {
                    "enabled": stuck_threshold > 0,
                    "threshold_seconds": stuck_threshold or None,
                    "count": len(stuck_runs),
                    "runs": stuck_runs[:50],
                    "scan_cap": 1000,
                },
                "approval_backlog": {
                    "pending_count": Approval.objects.filter(status="pending").count()
                },
                "billing_webhook_lag_ms": measured(webhook_lag),
                "billing_webhook_backlog_count": sum(
                    r.processed_at is None for r in receipts
                ),
                "security_signals_24h": {
                    "tool_denials": AuditLog.objects.filter(
                        event_type="security.tool_denied", timestamp__gte=since
                    ).count(),
                    "approval_bypass_attempts": AuditLog.objects.filter(
                        event_type="security.approval_bypass_attempt",
                        timestamp__gte=since,
                    ).count(),
                },
                "failed_ratio": (
                    round(sum(r.status == "failed" for r in runs) / len(runs), 4)
                    if runs
                    else None
                ),
                "retried_run_ratio": (
                    round(len(retried_run_ids) / len(runs), 4) if runs else None
                ),
                "unavailable_metrics": [
                    "per_provider_latency (only bounded provider category is recorded)",
                    "estimated_reconciled_charged_cost",
                ],
                "targets": None,
                "note": "Observed values only. Establish SLO targets from representative production-like baselines; this endpoint does not invent thresholds.",
            }
        )
