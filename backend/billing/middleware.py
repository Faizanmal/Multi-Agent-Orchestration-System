"""Atomic pre-admission for billable chat actions."""

from django.http import JsonResponse

from .usage import QuotaExceeded, admit_usage, plan_for_workspace


class QuotaEnforcementMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def is_billable_message_request(request) -> bool:
        if request.method != "POST":
            return False
        path = request.path.rstrip("/")
        return path == "/agents/api/messages" or (
            path.startswith("/agents/api/sessions/") and path.endswith("/send_message")
        )

    def __call__(self, request):
        from .context import billing_scope

        if not self.is_billable_message_request(request):
            workspace_id = None
            if getattr(request.user, "is_authenticated", False):
                memberships = request.user.workspace_memberships.filter(
                    role__in=("admin", "member")
                )
                selected = request.headers.get("X-Workspace-ID")
                if selected:
                    workspace_id = (
                        memberships.filter(workspace_id=selected)
                        .values_list("workspace_id", flat=True)
                        .first()
                    )
                else:
                    rows = list(memberships.values_list("workspace_id", flat=True)[:2])
                    workspace_id = rows[0] if len(rows) == 1 else None
            with billing_scope(workspace_id):
                return self.get_response(request)
        if not getattr(request.user, "is_authenticated", False):
            return JsonResponse({"error": "Authentication required."}, status=401)

        memberships = request.user.workspace_memberships.filter(
            role__in=("admin", "member")
        )
        workspace_id = request.headers.get("X-Workspace-ID")
        if workspace_id:
            membership = (
                memberships.filter(workspace_id=workspace_id)
                .select_related("workspace")
                .first()
            )
        else:
            rows = list(memberships.select_related("workspace")[:2])
            membership = rows[0] if len(rows) == 1 else None
        if not membership:
            return JsonResponse(
                {
                    "error": "Select an authorized workspace before sending a metered message."
                },
                status=400,
            )

        idempotency_key = request.headers.get("Idempotency-Key", "")
        if not idempotency_key or len(idempotency_key) > 200:
            return JsonResponse(
                {"error": "A unique Idempotency-Key header is required."}, status=400
            )
        try:
            admission = admit_usage(
                membership.workspace_id,
                "messages",
                event_key=f"message:{request.user.pk}:{idempotency_key}",
                source="chat_api",
            )
        except QuotaExceeded as exc:
            return JsonResponse(
                {
                    "error": "Usage limit reached",
                    "metric": exc.metric,
                    "used": exc.used,
                    "limit": exc.limit,
                    "plan": plan_for_workspace(membership.workspace),
                },
                status=402,
            )
        except ValueError:
            return JsonResponse(
                {"error": "Idempotency key conflicts with a prior usage event."},
                status=409,
            )
        if admission.duplicate:
            return JsonResponse(
                {
                    "error": "This message request was already admitted; check the conversation before retrying."
                },
                status=409,
            )
        with billing_scope(membership.workspace_id):
            return self.get_response(request)
