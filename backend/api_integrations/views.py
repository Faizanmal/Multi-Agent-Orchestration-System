from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.permissions_util import public_or_authenticated

from .models import APICallResult, APIIntegration, APITemplate, ScheduledAutomation
from .registry import IntegrationToolRegistry
from .serializers import (
    APICallResultSerializer,
    APIIntegrationSerializer,
    APITemplateSerializer,
    ScheduledAutomationSerializer,
)
from .services import ensure_integration_agents


def _integration_queryset(request):
    return APIIntegration.objects.filter(created_by=request.user)


class APIIntegrationListCreateView(generics.ListCreateAPIView):
    """List and create API integrations"""

    serializer_class = APIIntegrationSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return _integration_queryset(self.request)

    def perform_create(self, serializer):
        auth_data = serializer.validated_data.pop("authentication", {})

        integration = serializer.save(created_by=self.request.user)
        integration.set_auth_data(auth_data)
        integration.status = "inactive"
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
    result = IntegrationToolRegistry.test_integration(integration)
    integration.last_tested = timezone.now()
    if result.get("status") == "success":
        integration.status = "active"
        ensure_integration_agents(integration)
    else:
        integration.status = "error"
    integration.save(update_fields=["last_tested", "status"])
    return Response(
        {
            "success": result.get("status") == "success",
            "message": result.get("message", ""),
            "data": result.get("data"),
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def execute_integration_view(request, pk):
    """Execute a provider tool on an integration."""
    integration = get_object_or_404(_integration_queryset(request), pk=pk)
    tool_name = request.data.get("tool") or request.data.get("action", "")
    params = request.data.get("params", {})
    provider = IntegrationToolRegistry.get_provider(integration)
    if not provider:
        return Response(
            {"success": False, "error": "Unknown integration type"}, status=400
        )
    result = provider.timed_execute(integration, tool_name, params)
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
