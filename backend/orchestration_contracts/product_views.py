from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.models import WorkspaceMembership

from .models import WorkspaceFeatureFlag
from .product_control import FEATURE_KEYS, build_adoption_dashboard


class FeatureFlagsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        workspace_id = request.query_params.get("workspace_id")
        membership = WorkspaceMembership.objects.filter(
            user=request.user, workspace_id=workspace_id
        ).first()
        if not membership:
            return Response(
                {"error": "Workspace access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        rows = WorkspaceFeatureFlag.objects.filter(key__in=FEATURE_KEYS)
        return Response(
            {
                key: {
                    "enabled": bool(
                        (row := rows.filter(key=key).first())
                        and row.enabled
                        and (
                            row.rollout_stage == "public"
                            or str(workspace_id)
                            in {str(x) for x in row.workspace_allowlist}
                        )
                    ),
                    "managed": row is not None,
                }
                for key in sorted(FEATURE_KEYS)
            }
        )

    def put(self, request):
        if not request.user.is_staff:
            return Response(
                {"error": "Staff role required."}, status=status.HTTP_403_FORBIDDEN
            )
        key = request.data.get("key")
        allowlist = request.data.get("workspace_allowlist")
        enabled = request.data.get("enabled")
        stage = request.data.get("rollout_stage", "internal")
        reason = request.data.get("reason", "")
        if (
            key not in FEATURE_KEYS
            or stage not in {"internal", "invite_only", "small_cohort", "public"}
            or not isinstance(allowlist, list)
            or not isinstance(enabled, bool)
            or not reason
        ):
            return Response(
                {
                    "error": "Valid key, rollout_stage, boolean enabled, workspace allowlist and reason are required."
                },
                status=400,
            )
        if len(allowlist) > 1000 or any(
            not isinstance(value, str) or len(value) > 64 for value in allowlist
        ):
            return Response({"error": "Invalid workspace allowlist."}, status=400)
        previous = WorkspaceFeatureFlag.objects.filter(key=key).first()
        previous_allowlist = previous.workspace_allowlist if previous else []
        row, _ = WorkspaceFeatureFlag.objects.update_or_create(
            key=key,
            defaults={
                "enabled": enabled,
                "rollout_stage": stage,
                "workspace_allowlist": sorted(set(allowlist)),
                "changed_by": request.user,
                "change_reason": reason[:500],
            },
        )
        from authentication.audit_stream import append_event

        append_event(
            event_type="feature_flag.changed",
            action="feature_flag_changed",
            user=request.user,
            outcome="allowed",
            severity="warning",
            metadata={
                "key": key,
                "enabled": enabled,
                "rollout_stage": stage,
                "before_workspace_allowlist": previous_allowlist,
                "after_workspace_allowlist": row.workspace_allowlist,
                "reason": reason[:200],
            },
        )
        return Response(
            {
                "key": key,
                "enabled": row.enabled,
                "rollout_stage": row.rollout_stage,
                "workspace_allowlist": row.workspace_allowlist,
            }
        )


class AnalyticsPreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    def _membership(self, request):
        workspace_id = (
            request.headers.get("X-Workspace-ID")
            or request.query_params.get("workspace_id")
            or request.data.get("workspace_id")
        )
        return WorkspaceMembership.objects.filter(
            user=request.user, workspace_id=workspace_id
        ).first()

    def get(self, request):
        membership = self._membership(request)
        if not membership:
            return Response(
                {"error": "Workspace access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        return Response({"analytics_opt_out": membership.analytics_opt_out})

    def put(self, request):
        membership = self._membership(request)
        if not membership:
            return Response(
                {"error": "Workspace access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        value = request.data.get("analytics_opt_out")
        if not isinstance(value, bool):
            return Response({"error": "analytics_opt_out must be boolean."}, status=400)
        membership.analytics_opt_out = value
        membership.save(update_fields=["analytics_opt_out"])
        return Response({"analytics_opt_out": membership.analytics_opt_out})


class ProductAnalyticsDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_staff:
            return Response(
                {"error": "Staff role required."}, status=status.HTTP_403_FORBIDDEN
            )
        return Response(build_adoption_dashboard(window_days=30))
