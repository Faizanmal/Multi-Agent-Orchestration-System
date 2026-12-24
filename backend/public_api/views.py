import hashlib
import re
import uuid

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from orchestration_contracts.models import Approval, Artifact, RunEvent
from workflow_builder.models import VisualWorkflow, WorkflowExecution, WorkflowVersion
from workflow_builder.serializers import WorkflowExecutionSerializer

from .authentication import WorkspaceAPIKeyAuthentication
from .models import RunDispatchOutbox
from .permissions import has_workspace_role, require_scope
from .throttling import PublicKeyRateThrottle


class PublicAPIError(APIException):
    def __init__(self, code, message, http_status=400):
        self.status_code = http_status
        super().__init__({"code": code, "message": message})


class ScopedAPIView(APIView):
    authentication_classes = [WorkspaceAPIKeyAuthentication]  # noqa: RUF012
    permission_classes = [IsAuthenticated]  # noqa: RUF012
    throttle_classes = [PublicKeyRateThrottle]  # noqa: RUF012

    def get_exception_handler(self):
        from .errors import public_api_exception_handler

        return public_api_exception_handler

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["X-API-Version"] = "v1"
        deprecated_at = getattr(settings, "PUBLIC_API_V1_DEPRECATED_AT", "")
        sunset_at = getattr(settings, "PUBLIC_API_V1_SUNSET_AT", "")
        if deprecated_at:
            response["Deprecation"] = deprecated_at
            response["Link"] = '</api/docs/v1/>; rel="deprecation"'
        if sunset_at:
            response["Sunset"] = sunset_at
        return response

    @property
    def credential(self):
        return self.request.auth

    def paged(self, request, queryset, serialize, *, default_size=50):
        try:
            page = int(request.query_params.get("page", "1"))
            size = int(request.query_params.get("page_size", str(default_size)))
        except (TypeError, ValueError):
            raise PublicAPIError(
                "invalid_pagination", "page and page_size must be integers."
            )
        if page < 1 or size < 1 or size > 100:
            raise PublicAPIError(
                "invalid_pagination",
                "page must be positive and page_size must be 1..100.",
            )
        total = queryset.count()
        start = (page - 1) * size
        rows = list(queryset[start : start + size])
        return {
            "data": [serialize(row) for row in rows],
            "pagination": {
                "page": page,
                "page_size": size,
                "total": total,
                "next": page + 1 if start + size < total else None,
            },
        }

    def safe_user(self, request):
        if not self.credential or not self.credential.active():
            raise PublicAPIError(
                "credential_inactive", "The API credential is not active.", 401
            )
        if not has_workspace_role(request.user, self.credential.workspace_id):
            raise PermissionDenied(
                {
                    "code": "workspace_role_required",
                    "message": "Current workspace membership does not permit API access.",
                }
            )
        return request.user


class WorkflowListView(ScopedAPIView):
    def get(self, request):
        require_scope(request, "workflows:read")
        user = self.safe_user(request)
        ids = self.credential.workflow_ids
        query = VisualWorkflow.objects.filter(user=user, pk__in=ids).order_by(
            "name", "pk"
        )
        return Response(
            self.paged(
                request,
                query,
                lambda w: {
                    "id": str(w.pk),
                    "name": w.name,
                    "description": w.description,
                    "status": w.status,
                    "draft_revision": w.draft_revision,
                    "published_version_id": (
                        str(w.published_version_id) if w.published_version_id else None
                    ),
                    "updated_at": w.updated_at,
                },
            )
        )


class WorkflowVersionListView(ScopedAPIView):
    def get(self, request, workflow_id):
        require_scope(request, "workflows:read")
        user = self.safe_user(request)
        if str(workflow_id) not in self.credential.workflow_ids:
            raise PublicAPIError("not_found", "Workflow not found.", 404)
        workflow = get_object_or_404(VisualWorkflow, pk=workflow_id, user=user)
        query = WorkflowVersion.objects.filter(workflow=workflow).order_by(
            "-version_number"
        )
        return Response(
            self.paged(
                request,
                query,
                lambda v: {
                    "id": str(v.pk),
                    "workflow_id": str(v.workflow_id),
                    "version": v.version_number,
                    "schema_version": v.schema_version,
                    "change_description": v.change_description,
                    "created_at": v.created_at,
                },
            )
        )


class RunListCreateView(ScopedAPIView):
    def get(self, request):
        require_scope(request, "runs:read")
        self.safe_user(request)
        query = WorkflowExecution.objects.filter(
            workspace=self.credential.workspace,
            workflow_id__in=self.credential.workflow_ids,
        ).order_by("-created_at", "-pk")
        return Response(self.paged(request, query, self.serialize_run))

    def post(self, request):
        require_scope(request, "runs:write")
        user = self.safe_user(request)
        if not has_workspace_role(user, self.credential.workspace_id):
            raise PermissionDenied(
                {
                    "code": "workspace_role_required",
                    "message": "Current workspace membership does not permit running workflows.",
                }
            )
        workflow_id = str(request.data.get("workflow_id", ""))
        if workflow_id not in self.credential.workflow_ids:
            raise PublicAPIError(
                "workflow_not_allowed", "Workflow is outside this key's allowlist.", 403
            )
        workflow = get_object_or_404(
            VisualWorkflow.objects.filter(user=user), pk=workflow_id
        )
        version = workflow.published_version
        if not version:
            raise PublicAPIError(
                "workflow_not_published",
                "Publish an immutable workflow version before triggering a run.",
                409,
            )
        input_data = request.data.get("input_data", {})
        if not isinstance(input_data, dict):
            raise PublicAPIError("invalid_input", "input_data must be a JSON object.")
        idempotency = request.headers.get("Idempotency-Key", "").strip()
        if not idempotency or len(idempotency) > 200:
            raise PublicAPIError(
                "idempotency_key_required",
                "Provide an Idempotency-Key header of at most 200 characters.",
            )
        from orchestration_contracts.provenance import scrub

        safe_input = scrub(input_data)
        idem_hash = hashlib.sha256(idempotency.encode()).hexdigest()
        event_key = f"public-api-run:{self.credential.pk}:{idem_hash}"
        stable_run_id = uuid.uuid5(uuid.NAMESPACE_URL, event_key)
        from billing.usage import QuotaExceeded, admit_usage

        try:
            with transaction.atomic():
                admission = admit_usage(
                    self.credential.workspace_id,
                    "runs",
                    event_key=event_key,
                    run_id=stable_run_id,
                    source="public_api",
                )
                if admission.duplicate:
                    prior = WorkflowExecution.objects.filter(
                        pk=admission.run_id,
                        workspace=self.credential.workspace,
                        workflow_id=workflow_id,
                    ).first()
                    if (
                        not prior
                        or prior.input_data != safe_input
                        or prior.workflow_version_id != version.pk
                    ):
                        raise PublicAPIError(
                            "idempotency_conflict",
                            "This idempotency key was already used with a different request.",
                            409,
                        )
                    return Response(
                        {
                            "id": str(prior.pk),
                            "status": prior.status,
                            "status_url": f"/api/v1/runs/{prior.pk}",
                            "replayed": True,
                        },
                        status=200,
                    )
                run = WorkflowExecution.objects.create(
                    id=admission.run_id,
                    workflow=workflow,
                    workspace=self.credential.workspace,
                    workflow_version=version,
                    input_data=safe_input,
                    status="queued",
                )
                RunDispatchOutbox.objects.create(run=run)
        except QuotaExceeded as exc:
            raise PublicAPIError("quota_exceeded", str(exc), 402) from exc
        from orchestration_contracts.run_events import append_run_event

        append_run_event(
            run, "run.queued", {"status": "queued", "source": "public_api"}
        )
        from .tasks import dispatch_run_now

        dispatch_run_now(
            str(run.pk)
        )  # outbox beat retries if the broker is unavailable
        return Response(
            {
                "id": str(run.pk),
                "status": "queued",
                "status_url": f"/api/v1/runs/{run.pk}",
                "events_url": f"/api/v1/runs/{run.pk}/events",
            },
            status=status.HTTP_202_ACCEPTED,
        )

    @staticmethod
    def serialize_run(run):
        return {
            "id": str(run.pk),
            "workflow_id": str(run.workflow_id),
            "workflow_version_id": (
                str(run.workflow_version_id) if run.workflow_version_id else None
            ),
            "status": run.status,
            "created_at": run.created_at,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
        }


class RunDetailView(ScopedAPIView):
    def get_run(self, run_id):
        self.safe_user(self.request)
        if str(self.request.auth.workspace_id) != str(self.credential.workspace_id):
            raise PublicAPIError("not_found", "Run not found.", 404)
        return get_object_or_404(
            WorkflowExecution.objects.filter(
                workspace=self.credential.workspace,
                workflow_id__in=self.credential.workflow_ids,
            ),
            pk=run_id,
        )

    def get(self, request, run_id):
        require_scope(request, "runs:read")
        run = self.get_run(run_id)
        body = WorkflowExecutionSerializer(run).data
        return Response(
            {
                "id": str(run.pk),
                "workflow_id": str(run.workflow_id),
                "workflow_version_id": (
                    str(run.workflow_version_id) if run.workflow_version_id else None
                ),
                "status": run.status,
                "created_at": run.created_at,
                "started_at": run.started_at,
                "completed_at": run.completed_at,
                "duration_ms": run.duration_ms,
                "input_data": body.get("input_data"),
                "output_data": body.get("output_data"),
                "error": body.get("error_message"),
                "correlation_id": str(run.pk),
            }
        )


class RunEventsView(RunDetailView):
    def get(self, request, run_id):
        require_scope(request, "runs:read")
        run = self.get_run(run_id)
        try:
            after = max(int(request.query_params.get("after", "0")), 0)
            size = min(max(int(request.query_params.get("page_size", "100")), 1), 100)
        except (TypeError, ValueError):
            raise PublicAPIError(
                "invalid_pagination", "after and page_size must be integers."
            )
        rows = list(
            RunEvent.objects.filter(
                run=run, workspace=self.credential.workspace, sequence__gt=after
            ).order_by("sequence")[: size + 1]
        )
        more = len(rows) > size
        rows = rows[:size]
        from orchestration_contracts.provenance import scrub

        data = [
            {
                "id": str(row.pk),
                "sequence": row.sequence,
                "type": row.event_type,
                "payload": scrub(row.payload),
                "created_at": row.created_at,
            }
            for row in rows
        ]
        return Response(
            {
                "data": data,
                "next_cursor": rows[-1].sequence if more and rows else None,
                "snapshot_status": run.status,
                "last_sequence": run.run_events.order_by("-sequence")
                .values_list("sequence", flat=True)
                .first()
                or 0,
            }
        )


class RunArtifactsView(RunDetailView):
    def get(self, request, run_id):
        require_scope(request, "artifacts:read")
        run = self.get_run(run_id)
        rows = Artifact.objects.filter(
            run=run, workspace=self.credential.workspace
        ).order_by("created_at", "pk")
        return Response(
            {
                "data": [
                    {
                        "id": str(a.pk),
                        "run_id": str(run.pk),
                        "kind": a.kind,
                        "content_type": a.content_type,
                        "checksum_sha256": a.checksum_sha256,
                        "metadata": WorkflowExecutionSerializer._sanitize(a.metadata),
                        "created_at": a.created_at,
                        "content_available": bool(
                            a.storage_key and default_storage.exists(a.storage_key)
                        ),
                        "content_url": (
                            f"/api/v1/artifacts/{a.pk}/?content=1"
                            if a.storage_key and default_storage.exists(a.storage_key)
                            else None
                        ),
                    }
                    for a in rows
                ]
            }
        )


class ArtifactDetailView(ScopedAPIView):
    def get(self, request, artifact_id):
        require_scope(request, "artifacts:read")
        self.safe_user(request)
        artifact = get_object_or_404(
            Artifact.objects.filter(
                workspace=self.credential.workspace,
                run__workflow_id__in=self.credential.workflow_ids,
                run__workspace=self.credential.workspace,
            ),
            pk=artifact_id,
        )
        if request.query_params.get("content") == "1":
            if not artifact.storage_key or not default_storage.exists(
                artifact.storage_key
            ):
                raise PublicAPIError(
                    "artifact_content_unavailable",
                    "This artifact has no stored content.",
                    404,
                )
            try:
                if default_storage.size(artifact.storage_key) > 10 * 1024 * 1024:
                    raise PublicAPIError(
                        "artifact_too_large",
                        "Artifact exceeds the 10 MiB download limit.",
                        413,
                    )
                with default_storage.open(artifact.storage_key, "rb") as stored:
                    content = stored.read(10 * 1024 * 1024 + 1)
                if len(content) > 10 * 1024 * 1024:
                    raise PublicAPIError(
                        "artifact_too_large",
                        "Artifact exceeds the 10 MiB download limit.",
                        413,
                    )
                digest = hashlib.sha256(content).hexdigest()
                if (
                    artifact.checksum_sha256
                    and digest.lower() != artifact.checksum_sha256.lower()
                ):
                    raise PublicAPIError(
                        "artifact_integrity_failed",
                        "Stored artifact checksum does not match.",
                        409,
                    )
                content_type = artifact.content_type or "application/octet-stream"
                if not re.fullmatch(r"[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+", content_type):
                    content_type = "application/octet-stream"
                response = HttpResponse(content, content_type=content_type)
                response["Content-Disposition"] = (
                    f'attachment; filename="{artifact.pk}.bin"'
                )
                response["X-Content-Type-Options"] = "nosniff"
                response["Cache-Control"] = "private, no-store"
                return response
            except OSError as exc:
                raise PublicAPIError(
                    "artifact_content_unavailable",
                    "Artifact content could not be read.",
                    404,
                ) from exc
        return Response(
            {
                "id": str(artifact.pk),
                "run_id": str(artifact.run_id),
                "kind": artifact.kind,
                "content_type": artifact.content_type,
                "checksum_sha256": artifact.checksum_sha256,
                "metadata": WorkflowExecutionSerializer._sanitize(artifact.metadata),
                "created_at": artifact.created_at,
                "content_available": bool(
                    artifact.storage_key
                    and default_storage.exists(artifact.storage_key)
                ),
                "content_url": (
                    f"/api/v1/artifacts/{artifact.pk}/?content=1"
                    if artifact.storage_key
                    and default_storage.exists(artifact.storage_key)
                    else None
                ),
            }
        )


class RunCompareView(ScopedAPIView):
    def post(self, request):
        require_scope(request, "runs:compare")
        self.safe_user(request)
        baseline_id, candidate_id = request.data.get(
            "baseline_run_id"
        ), request.data.get("candidate_run_id")
        runs = list(
            WorkflowExecution.objects.filter(
                pk__in=(baseline_id, candidate_id),
                workspace=self.credential.workspace,
                workflow_id__in=self.credential.workflow_ids,
            )
        )
        if len(runs) != 2 or str(baseline_id) == str(candidate_id):
            raise PublicAPIError(
                "run_not_found", "Two distinct authorized runs are required.", 404
            )
        by_id = {str(row.pk): row for row in runs}
        from orchestration_contracts.effect_diff import compare_manifests
        from orchestration_contracts.provenance import (
            canonical_hash,
            capture_run_manifest,
        )

        baseline = capture_run_manifest(by_id[str(baseline_id)])
        candidate = capture_run_manifest(by_id[str(candidate_id)])
        if (
            canonical_hash(baseline.manifest) != baseline.integrity_hash
            or canonical_hash(candidate.manifest) != candidate.integrity_hash
        ):
            raise PublicAPIError(
                "manifest_integrity_failed",
                "A run manifest failed integrity verification.",
                409,
            )
        return Response(compare_manifests(baseline.manifest, candidate.manifest))


class ApprovalListView(ScopedAPIView):
    def get(self, request):
        require_scope(request, "approvals:read")
        user = self.safe_user(request)
        if not has_workspace_role(
            user, self.credential.workspace_id, ("admin", "member")
        ):
            raise PermissionDenied(
                {
                    "code": "workspace_role_required",
                    "message": "Workspace reviewer membership is required.",
                }
            )
        membership = user.workspace_memberships.filter(
            workspace_id=self.credential.workspace_id, role__in=("admin", "member")
        ).first()
        qs = (
            Approval.objects.filter(
                workspace=self.credential.workspace,
                effect__run__workflow_id__in=self.credential.workflow_ids,
            )
            .exclude(effect__requester=user)
            .select_related("effect", "effect__run", "workspace")
        )
        if membership.role != "admin":
            qs = qs.filter(Q(assigned_to__isnull=True) | Q(assigned_to=user))
        qs = qs.order_by("expires_at", "created_at")
        return Response(
            self.paged(request, qs, lambda row: self.serialize_approval(request, row))
        )

    @staticmethod
    def serialize_approval(request, approval):
        from orchestration_contracts.views import ApprovalInboxViewSet

        inbox = ApprovalInboxViewSet()
        inbox.request = request
        return inbox._serialize(approval, include_audit=True)


class ApprovalDecisionView(ScopedAPIView):
    def post(self, request, approval_id):
        require_scope(request, "approvals:decide")
        self.safe_user(request)
        if not has_workspace_role(
            request.user, self.credential.workspace_id, ("admin", "member")
        ):
            raise PermissionDenied(
                {
                    "code": "workspace_role_required",
                    "message": "Workspace reviewer membership is required.",
                }
            )
        if not Approval.objects.filter(
            pk=approval_id,
            workspace=self.credential.workspace,
            effect__run__workflow_id__in=self.credential.workflow_ids,
        ).exists():
            raise PublicAPIError("not_found", "Approval not found.", 404)
        if request.data.get("decision") not in ("approve", "deny"):
            raise PublicAPIError(
                "invalid_decision", "decision must be approve or deny."
            )
        from orchestration_contracts.views import ApprovalInboxViewSet

        inbox = ApprovalInboxViewSet()
        inbox.request = request
        return inbox.decide(request, pk=approval_id)
