from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import DataPipeline, DataQualityRule, DataSource, PipelineExecution
from .serializers import (
    DataPipelineSerializer,
    DataQualityRuleSerializer,
    DataSourceSerializer,
    PipelineExecutionSerializer,
)


class DataPipelineListCreateView(generics.ListCreateAPIView):
    """List and create data pipelines"""

    serializer_class = DataPipelineSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return DataPipeline.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class DataPipelineDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, delete data pipeline"""

    serializer_class = DataPipelineSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return DataPipeline.objects.filter(user=self.request.user)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def execute_pipeline_view(request, pk):
    """Return an explicit capability error until an execution engine is configured."""
    get_object_or_404(DataPipeline, pk=pk, user=request.user)
    return Response(
        {
            "error": "Pipeline execution is not available yet.",
            "code": "pipeline_execution_unavailable",
        },
        status=503,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def pipeline_status_view(request, pk):
    """Return the most recent persisted execution state for an owned pipeline."""
    pipeline = get_object_or_404(DataPipeline, pk=pk, user=request.user)
    execution = pipeline.executions.first()
    if execution is None:
        return Response(
            {
                "has_execution": False,
                "status": pipeline.status,
                "progress": 0,
                "current_step": "",
                "logs": [],
            }
        )
    data = dict(PipelineExecutionSerializer(execution).data)
    data["has_execution"] = True
    data["progress"] = data.pop("progress_percentage", 0)
    data["logs"] = []
    return Response(data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def recent_pipeline_executions_view(request):
    """List the latest persisted runs across the requester's pipelines."""
    executions = PipelineExecution.objects.filter(
        pipeline__user=request.user
    ).select_related("pipeline")[:100]
    return Response(PipelineExecutionSerializer(executions, many=True).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def stop_pipeline_view(request, pk):
    """Cancel a currently running execution owned by the requesting user."""
    pipeline = get_object_or_404(DataPipeline, pk=pk, user=request.user)
    execution = pipeline.executions.filter(status="running").first()
    if execution is None:
        return Response({"error": "There is no running execution to stop."}, status=409)
    execution.status = "cancelled"
    execution.completed_at = timezone.now()
    execution.save(update_fields=["status", "completed_at"])
    return Response({"status": execution.status, "stopped_at": execution.completed_at})


class DataSourceListCreateView(generics.ListCreateAPIView):
    """List and create data sources"""

    serializer_class = DataSourceSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return DataSource.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class DataSourceDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, delete data source"""

    serializer_class = DataSourceSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return DataSource.objects.filter(user=self.request.user)


def _test_data_source_connection(data_source):
    """Attempt a real connection based on DataSource type/config."""
    import time
    from pathlib import Path

    from django.conf import settings
    from django.utils import timezone

    config = data_source.connection_config or {}
    source_type = data_source.source_type
    started = time.perf_counter()

    try:
        if source_type == "database":
            db_type = data_source.database_type or config.get("database_type", "")
            database = config.get("database") or config.get("name") or config.get("db")

            if db_type == "sqlite":
                import sqlite3

                from security.paths import normalize_scoped_path

                path = config.get("path") or database
                if not path:
                    raise ValueError("SQLite path is required in connection_config")
                tenant_root = (
                    Path(settings.MEDIA_ROOT) / "tenants" / str(data_source.user_id)
                )
                resolved_path = normalize_scoped_path(path, tenant_root)
                conn = sqlite3.connect(resolved_path, timeout=5)
                conn.execute("SELECT 1")
                conn.close()
            elif (
                db_type == "postgresql"
                or db_type == "mysql"
                or db_type == "redis"
                or db_type == "mongodb"
            ):
                raise ValueError("Remote database probes are disabled by egress policy")
            else:
                raise ValueError(
                    f"Unsupported database_type '{db_type}'. "
                    "Configure postgresql, mysql, sqlite, redis, or mongodb."
                )

        elif source_type == "api":
            from security.egress import safe_fetch

            url = config.get("url") or config.get("endpoint") or config.get("base_url")
            if not url:
                raise ValueError("API url/endpoint is required in connection_config")
            status_code, _, _, _ = safe_fetch(
                url, method="HEAD", max_bytes=64_000, timeout=5
            )
            if status_code >= 400:
                raise ValueError("API endpoint returned an unsuccessful response")

        elif source_type == "file":
            from security.paths import normalize_scoped_path

            path = (
                config.get("path") or config.get("file_path") or config.get("directory")
            )
            if not path:
                raise ValueError("File path is required in connection_config")
            tenant_root = (
                Path(settings.MEDIA_ROOT) / "tenants" / str(data_source.user_id)
            )
            normalize_scoped_path(path, tenant_root)

        elif source_type in ("ftp",):
            raise ValueError("FTP is disabled; it does not satisfy HTTPS egress policy")

        elif source_type in ("webhook", "stream", "cloud_storage", "email"):
            # Validate required config keys exist; full live probes need credentials
            required = {
                "webhook": ["url"],
                "stream": ["url"],
                "cloud_storage": ["bucket"],
                "email": ["host"],
            }.get(source_type, [])
            missing = [k for k in required if not config.get(k)]
            if missing:
                raise ValueError(f"Missing required config keys: {', '.join(missing)}")
            # Soft probe for webhook/stream URL when present
            if source_type in ("webhook", "stream") and config.get("url"):
                from security.egress import safe_fetch

                safe_fetch(config["url"], method="HEAD", max_bytes=64_000, timeout=5)
        else:
            raise ValueError(f"Unsupported source_type '{source_type}'")

        elapsed_ms = (time.perf_counter() - started) * 1000
        data_source.status = "active"
        data_source.last_test_at = timezone.now()
        data_source.last_test_success = True
        data_source.connection_time = elapsed_ms
        data_source.save(
            update_fields=[
                "status",
                "last_test_at",
                "last_test_success",
                "connection_time",
                "updated_at",
            ]
        )
        return {
            "success": True,
            "connection_time": round(elapsed_ms, 2),
            "message": "Connection successful",
        }
    except Exception:  # noqa: BLE001
        elapsed_ms = (time.perf_counter() - started) * 1000
        data_source.status = "error"
        data_source.last_test_at = timezone.now()
        data_source.last_test_success = False
        data_source.connection_time = elapsed_ms
        data_source.save(
            update_fields=[
                "status",
                "last_test_at",
                "last_test_success",
                "connection_time",
                "updated_at",
            ]
        )
        return {
            "success": False,
            "connection_time": round(elapsed_ms, 2),
            "error": "Connection denied or failed by egress policy.",
        }


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def test_data_source_view(request, pk):
    """Test data source connection with a real probe."""
    data_source = get_object_or_404(DataSource, pk=pk, user=request.user)
    result = _test_data_source_connection(data_source)
    status_code = 200 if result.get("success") else 400
    return Response(result, status=status_code)


class DataQualityRuleListCreateView(generics.ListCreateAPIView):
    """List and create data quality rules"""

    serializer_class = DataQualityRuleSerializer
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def get_queryset(self):
        return DataQualityRule.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
