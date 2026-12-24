from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions_util import public_or_authenticated

from .credential_store import (
    revoke_connection,
    rotate_connection_key,
    store_credentials,
)
from .models import (
    APICallResult,
    APIIntegration,
    APITemplate,
    IntegrationConnection,
    ScheduledAutomation,
)
from .registry import ALL_PROVIDERS, IntegrationToolRegistry
from .serializers import (
    APICallResultSerializer,
    APIIntegrationSerializer,
    APITemplateSerializer,
    ScheduledAutomationSerializer,
)
from .services import ensure_integration_agents


class IntegrationConnectionListCreateView(APIView):
    """Manage safe connection metadata and write-only credential material."""

    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get(self, request):
        qs = IntegrationConnection.objects.filter(
            workspace__memberships__user=request.user
        ).distinct()
        workspace_id = request.query_params.get("workspace_id")
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        return Response({"results": [_serialize_connection(row) for row in qs]})

    @transaction.atomic
    def post(self, request):
        from authentication.models import WorkspaceMembership

        workspace_id = request.data.get("workspace_id")
        membership = WorkspaceMembership.objects.filter(
            user=request.user, workspace_id=workspace_id, role="admin"
        ).first()
        if not membership:
            return Response(
                {"error": "Workspace administrator access required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        provider_key = request.data.get("provider", "").strip().lower()
        provider = next(
            (p for p in ALL_PROVIDERS if p.provider_key == provider_key), None
        )
        if not provider:
            return Response(
                {"error": "Unsupported provider."}, status=status.HTTP_400_BAD_REQUEST
            )
        tools = request.data.get("allowed_tools", [])
        valid_tools = {item.get("name") for item in provider.tool_definitions()}
        if (
            not isinstance(tools, list)
            or not tools
            or any(not isinstance(item, str) for item in tools)
            or not set(tools).issubset(valid_tools)
        ):
            return Response(
                {"error": "Allowed tools must come from the provider manifest."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        scopes = request.data.get("scopes", [])
        if (
            not isinstance(scopes, list)
            or not scopes
            or any(
                not isinstance(scope, str) or not scope.startswith(provider_key + ".")
                for scope in scopes
            )
        ):
            return Response(
                {"error": "Explicit provider scopes are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        from orchestration_contracts.effects import tool_is_read_only

        required_scopes = {
            f"{provider_key}.{'read' if tool_is_read_only(tool_name) else 'write'}"
            for tool_name in tools
        }
        if not required_scopes.issubset(set(scopes)):
            return Response(
                {
                    "error": "Scopes must cover each selected tool's read or write action."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        credentials = request.data.get("credentials")
        if not isinstance(credentials, dict) or not credentials:
            return Response(
                {"error": "Credentials must be a non-empty object."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        integration = APIIntegration.objects.filter(
            pk=request.data.get("integration_id"), created_by=request.user
        ).first()
        if (
            not integration
            or IntegrationToolRegistry.get_provider_key(integration) != provider_key
        ):
            return Response(
                {"error": "Choose an existing integration for this provider."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rate_limit = request.data.get("rate_limit", {})
        if not isinstance(rate_limit, dict):
            return Response(
                {"error": "rate_limit must be an object."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if "max_calls" in rate_limit:
            try:
                if (
                    int(rate_limit["max_calls"]) < 1
                    or int(rate_limit.get("window_seconds", 60)) < 1
                ):
                    raise ValueError
            except (TypeError, ValueError):
                return Response(
                    {"error": "Rate limits must be positive call and window counts."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        budget_limit = request.data.get("budget_limit")
        if budget_limit is not None:
            try:
                from decimal import Decimal

                budget_limit = Decimal(str(budget_limit))
                if not budget_limit.is_finite() or budget_limit < 0:
                    raise ValueError
            except (TypeError, ValueError, ArithmeticError):
                return Response(
                    {"error": "budget_limit must be a non-negative decimal."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        region = request.data.get("region", "")
        if (
            not isinstance(region, str)
            or len(region) > 64
            or (region and not all(ch.isalnum() or ch in "._-" for ch in region))
        ):
            return Response(
                {
                    "error": "region must be a provider region identifier of at most 64 characters."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        expires_at = None
        if request.data.get("expires_at"):
            expiration_value = request.data["expires_at"]
            expires_at = (
                parse_datetime(expiration_value)
                if isinstance(expiration_value, str)
                else None
            )
            if (
                not expires_at
                or timezone.is_naive(expires_at)
                or expires_at <= timezone.now()
            ):
                return Response(
                    {"error": "expires_at must be a future timezone-aware timestamp."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        connection = IntegrationConnection(
            workspace=membership.workspace,
            integration=integration,
            owner=request.user,
            provider=provider_key,
            region=region,
            scopes=scopes,
            allowed_tools=tools,
            rate_limit=rate_limit,
            budget_limit=budget_limit,
            expires_at=expires_at,
        )
        connection.save()
        try:
            store_credentials(connection, credentials)
        except Exception:  # noqa: BLE001
            connection.delete()
            return Response(
                {"error": "Credential encryption is unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        for previous in IntegrationConnection.objects.filter(
            integration=integration, workspace=membership.workspace, status="active"
        ).exclude(pk=connection.pk):
            revoke_connection(previous)
        integration.encrypted_auth_data = ""
        integration.save(update_fields=["encrypted_auth_data", "updated_at"])
        from authentication.audit_stream import append_event

        append_event(
            event_type="integration.tool_policy_changed",
            action="tool_policy_configured",
            user=request.user,
            workspace_id=connection.workspace_id,
            provider=connection.provider,
            target_type="integration_connection",
            target_id=connection.pk,
            metadata={
                "allowed_tools": tools,
                "scopes": scopes,
                "rate_limit": rate_limit,
                "budget_limit": str(budget_limit) if budget_limit is not None else None,
            },
        )
        return Response(
            _serialize_connection(connection), status=status.HTTP_201_CREATED
        )


class IntegrationConnectionDetailView(APIView):
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    @transaction.atomic
    def delete(self, request, pk):
        connection = get_object_or_404(
            IntegrationConnection.objects.filter(
                workspace__memberships__user=request.user
            ),
            pk=pk,
        )
        if not request.user.workspace_memberships.filter(
            workspace_id=connection.workspace_id, role="admin"
        ).exists():
            return Response(
                {"error": "Workspace administrator access required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        revoke_connection(connection)
        from authentication.audit_stream import append_event

        append_event(
            event_type="integration.connection_revoked",
            action="connection_revoked",
            user=request.user,
            workspace_id=connection.workspace_id,
            provider=connection.provider,
            target_type="integration_connection",
            target_id=connection.pk,
            metadata={"provider": connection.provider},
        )
        return Response({"status": "revoked", "id": str(connection.pk)})

    @transaction.atomic
    def post(self, request, pk):
        connection = get_object_or_404(
            IntegrationConnection.objects.filter(
                workspace__memberships__user=request.user
            ),
            pk=pk,
        )
        if not request.user.workspace_memberships.filter(
            workspace_id=connection.workspace_id, role="admin"
        ).exists():
            return Response(
                {"error": "Workspace administrator access required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            rotate_connection_key(connection)
        except Exception:  # noqa: BLE001
            return Response(
                {"error": "Credential key rotation failed."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        from authentication.audit_stream import append_event

        append_event(
            event_type="integration.key_rotated",
            action="connection_key_rotated",
            user=request.user,
            workspace_id=connection.workspace_id,
            provider=connection.provider,
            target_type="integration_connection",
            target_id=connection.pk,
            metadata={
                "provider": connection.provider,
                "key_id": connection.credential_key_id,
            },
        )
        return Response(_serialize_connection(connection))


def _serialize_connection(connection):
    return {
        "id": str(connection.pk),
        "workspace_id": str(connection.workspace_id),
        "provider": connection.provider,
        "region": connection.region or None,
        "integration_id": (
            str(connection.integration_id) if connection.integration_id else None
        ),
        "scopes": connection.scopes,
        "allowed_tools": connection.allowed_tools,
        "status": connection.status,
        "health": connection.health,
        "expires_at": connection.expires_at,
        "revoked_at": connection.revoked_at,
        "last_used_at": connection.last_used_at,
        "rate_limit": connection.rate_limit,
        "budget_limit": connection.budget_limit,
        "credentials_configured": bool(connection.encrypted_credentials),
    }


def _integration_queryset(request):
    return APIIntegration.objects.filter(created_by=request.user)


def _request_workspace_id(request):
    memberships = request.user.workspace_memberships.filter(
        role__in=("admin", "member")
    )
    requested = request.headers.get("X-Workspace-ID")
    if requested:
        return (
            memberships.filter(workspace_id=requested)
            .values_list("workspace_id", flat=True)
            .first()
        )
    ids = list(memberships.values_list("workspace_id", flat=True)[:2])
    return ids[0] if len(ids) == 1 else None


class APIIntegrationListCreateView(generics.ListCreateAPIView):
    """List and create API integrations"""

    serializer_class = APIIntegrationSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return _integration_queryset(self.request)

    def perform_create(self, serializer):
        serializer.validated_data.pop("authentication", None)

        integration = serializer.save(created_by=self.request.user)
        integration.status = "inactive"
        integration.encrypted_auth_data = ""
        integration.save(update_fields=["encrypted_auth_data", "status"])


class APIIntegrationDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, delete API integration"""

    serializer_class = APIIntegrationSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return _integration_queryset(self.request)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        if "authentication" in request.data:
            return Response(
                {
                    "error": "Replace credentials through the workspace connection manager."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        previous_connection = {
            "endpoint": instance.endpoint,
            "method": instance.method,
            "headers": instance.headers,
        }
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        auth_was_supplied = "authentication" in serializer.validated_data
        auth_data = serializer.validated_data.pop("authentication", None)
        self.perform_update(serializer)

        connection_changed = any(
            getattr(instance, field) != value
            for field, value in previous_connection.items()
        )
        update_fields = []
        if auth_was_supplied:
            instance.set_auth_data(auth_data or {})
            update_fields.append("encrypted_auth_data")
        if auth_was_supplied or connection_changed:
            instance.status = "inactive"
            update_fields.append("status")
        if update_fields:
            update_fields.append("updated_at")
            instance.save(update_fields=update_fields)

        return Response(serializer.data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def test_integration_view(request, pk):
    """Test API integration connection with real provider."""
    integration = get_object_or_404(_integration_queryset(request), pk=pk)
    workspace_id = _request_workspace_id(request)
    provider = IntegrationToolRegistry.get_provider(integration)
    connection = (
        IntegrationConnection.objects.filter(
            integration=integration, workspace_id=workspace_id, status="active"
        ).first()
        if workspace_id
        else None
    )
    if not provider or not connection:
        return Response(
            {
                "success": False,
                "message": "A workspace-authorized connection is required.",
            },
            status=status.HTTP_403_FORBIDDEN,
        )
    from orchestration_contracts.effects import tool_is_read_only

    read_tool = next(
        (
            tool.get("name")
            for tool in provider.tool_definitions()
            if tool_is_read_only(tool.get("name", ""))
            and tool.get("name") in connection.allowed_tools
        ),
        None,
    )
    if not read_tool:
        return Response(
            {
                "success": False,
                "message": "Connection has no permitted read action to test.",
            },
            status=status.HTTP_403_FORBIDDEN,
        )
    from .credential_context import provide_authorized_credentials

    try:
        with provide_authorized_credentials(
            integration, connection, workspace_id, read_tool, "read"
        ):
            result = provider.test_connection(integration)
    except PermissionError:
        return Response(
            {"success": False, "message": "Connection policy denied the test."},
            status=status.HTTP_403_FORBIDDEN,
        )
    integration.last_tested = timezone.now()
    connection.health = "healthy" if result.get("status") == "success" else "unhealthy"
    if result.get("status") == "success":
        integration.status = "active"
        ensure_integration_agents(integration)
    else:
        integration.status = "error"
        connection.status = "error"
    connection.save(update_fields=["health", "status", "updated_at"])
    integration.save(update_fields=["last_tested", "status"])
    return Response(
        {
            "success": result.get("status") == "success",
            "message": (
                "Connection test succeeded."
                if result.get("status") == "success"
                else "Connection test failed."
            ),
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def execute_integration_view(request, pk):
    """Execute a provider tool on an integration."""
    integration = get_object_or_404(_integration_queryset(request), pk=pk)
    tool_name = request.data.get("tool") or request.data.get("action", "")
    params = request.data.get("params", {})
    if not isinstance(params, dict):
        return Response(
            {"success": False, "error": "params must be an object"}, status=400
        )
    provider = IntegrationToolRegistry.get_provider(integration)
    if not provider:
        return Response(
            {"success": False, "error": "Unknown integration type"}, status=400
        )
    # Direct calls are read-only; write effects require the workflow approval gateway.
    if not IntegrationToolRegistry._read_only(tool_name):
        return Response(
            {
                "success": False,
                "error": "Write-capable actions must be initiated by a durable workflow run for approval.",
            },
            status=403,
        )
    if not tool_name.startswith(provider.provider_key + "."):
        return Response(
            {"success": False, "error": "Tool does not match this integration."},
            status=400,
        )
    if tool_name not in {
        definition.get("name") for definition in provider.tool_definitions()
    }:
        return Response(
            {"success": False, "error": "Tool is not available on this integration."},
            status=400,
        )
    workspace_id = _request_workspace_id(request)
    if not workspace_id:
        return Response(
            {
                "success": False,
                "error": "Select a workspace before using an integration.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    result = IntegrationToolRegistry.execute(
        tool_name, params, user=request.user, workspace_id=workspace_id
    )
    return Response({"success": result.get("status") == "success", "result": result})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def integration_activity_view(request):
    """Real activity logs from APICallResult."""
    qs = (
        APICallResult.objects.select_related("integration")
        .filter(integration__created_by=request.user)
        .order_by("-timestamp")[:50]
    )
    serializer = APICallResultSerializer(qs, many=True)
    return Response({"results": serializer.data})


class IntegrationTemplateListView(generics.ListAPIView):
    """List integration templates"""

    serializer_class = APITemplateSerializer
    queryset = APITemplate.objects.filter(is_public=True)
    permission_classes = public_or_authenticated()


class ScheduledAutomationListCreateView(generics.ListCreateAPIView):
    serializer_class = ScheduledAutomationSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return ScheduledAutomation.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        automation = serializer.save(user=self.request.user)
        from django.utils import timezone

        automation.next_run_at = timezone.now()
        automation.save(update_fields=["next_run_at"])


class ScheduledAutomationDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ScheduledAutomationSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return ScheduledAutomation.objects.filter(user=self.request.user)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def run_automation_now_view(request, pk):
    from django.shortcuts import get_object_or_404

    from .automation_runner import run_automation

    qs = ScheduledAutomation.objects.filter(user=request.user)
    automation = get_object_or_404(qs, pk=pk)
    result = run_automation(automation)
    return Response({"success": result.get("status") == "success", "result": result})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def integration_tools_view(request):
    return Response(
        {"results": IntegrationToolRegistry.all_tool_definitions(request.user)}
    )
