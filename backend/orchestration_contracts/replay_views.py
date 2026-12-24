from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.models import WorkspaceMembership

from .models import ReplayJob
from .replay_jobs import ReplayInputError, create_replay_job


class ReplayJobViewSet(viewsets.ViewSet):
    permission_classes = (IsAuthenticated,)

    def _workspaces(self):
        return WorkspaceMembership.objects.filter(
            user=self.request.user, role__in=("admin", "member")
        )

    def _workspace_ids(self):
        return self._workspaces().values_list("workspace_id", flat=True)

    def list(self, request):
        workspace_id = request.headers.get(
            "X-Workspace-ID"
        ) or request.query_params.get("workspace_id")
        rows = ReplayJob.objects.filter(workspace_id__in=self._workspace_ids())
        if workspace_id:
            rows = rows.filter(workspace_id=workspace_id)
        return Response([self._serialize(job) for job in rows[:100]])

    def retrieve(self, request, pk=None):
        job = get_object_or_404(
            ReplayJob.objects.filter(workspace_id__in=self._workspace_ids()), pk=pk
        )
        return Response(self._serialize(job))

    def create(self, request):
        key = request.headers.get("Idempotency-Key", "")
        workspace_id = request.headers.get("X-Workspace-ID") or request.data.get(
            "workspace_id"
        )
        membership = (
            self._workspaces()
            .filter(workspace_id=workspace_id)
            .select_related("workspace")
            .first()
        )
        if not membership:
            return Response(
                {"error": "Select an authorized workspace."},
                status=status.HTTP_403_FORBIDDEN,
            )
        from .product_control import feature_enabled

        if not feature_enabled("replay", membership.workspace_id):
            return Response(
                {"error": "Replay is temporarily disabled for this workspace."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        from workflow_builder.models import WorkflowExecution, WorkflowVersion

        source = WorkflowExecution.objects.filter(
            pk=request.data.get("source_run_id"), workspace=membership.workspace
        ).first()
        if not source:
            return Response(
                {"error": "Source run is unavailable."},
                status=status.HTTP_404_NOT_FOUND,
            )
        candidate = WorkflowVersion.objects.filter(
            pk=request.data.get("candidate_version_id"), workflow_id=source.workflow_id
        ).first()
        if not candidate:
            return Response(
                {"error": "Candidate version is unavailable for this workflow."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            with transaction.atomic():
                job, created = create_replay_job(
                    user=request.user,
                    workspace=membership.workspace,
                    source_run=source,
                    candidate_version=candidate,
                    idempotency_key=key,
                    fixtures=request.data.get("fixtures", {}),
                    fixture_ttl_minutes=request.data.get("fixture_ttl_minutes", 60),
                    settings=request.data.get("settings", {}),
                    timeout_seconds=request.data.get("timeout_seconds", 30),
                    execute=False,
                )
                if created:
                    from authentication.audit_stream import append_event

                    append_event(
                        event_type="replay.queued",
                        action="replay_queued",
                        user=request.user,
                        workspace_id=membership.workspace_id,
                        target_type="replay_job",
                        target_id=job.pk,
                        correlation_id=job.input_manifest_hash,
                        metadata={
                            "source_run_id": str(source.pk),
                            "candidate_version_id": str(candidate.pk),
                            "writes_allowed": False,
                        },
                    )
        except (ReplayInputError, ValueError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payload = self._serialize(job)
        payload["idempotent_replay"] = not created
        if created:
            try:
                from .tasks import execute_replay_job_task

                execute_replay_job_task.delay(str(job.pk))
            except Exception:
                ReplayJob.objects.filter(pk=job.pk, status="queued").update(
                    status="failed",
                    error="Replay worker queue unavailable.",
                    completed_at=timezone.now(),
                )
                job.refresh_from_db()
                payload = self._serialize(job)
                return Response(payload, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(
            payload, status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        job = get_object_or_404(
            ReplayJob.objects.filter(workspace_id__in=self._workspace_ids()), pk=pk
        )
        if job.status not in ("queued", "running"):
            return Response(
                {"error": "Replay job is no longer running."},
                status=status.HTTP_409_CONFLICT,
            )
        job.cancel_requested = True
        job.save(update_fields=["cancel_requested"])
        return Response(self._serialize(job))

    @staticmethod
    def _serialize(job):
        return {
            "id": str(job.pk),
            "status": job.status,
            "cancel_requested": job.cancel_requested,
            "source_run_id": str(job.source_run_id),
            "candidate_version_id": str(job.workflow_version_id),
            "replay_run_id": str(job.replay_run_id) if job.replay_run_id else None,
            "input_manifest_hash": job.input_manifest_hash,
            "result_manifest": job.result_manifest,
            "result_manifest_hash": job.result_manifest_hash,
            "error": job.error,
            "created_at": job.created_at,
            "started_at": job.started_at,
            "completed_at": job.completed_at,
            "no_external_writes": True,
        }
