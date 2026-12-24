from datetime import datetime, timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.models import WorkspaceMembership
from workflow_builder.models import VisualWorkflow, WorkflowExecution, WorkflowVersion

from .models import (
    RegressionCase,
    RegressionCaseRevision,
    ReleaseGate,
    ReleaseGateOverride,
)
from .release_gates import run_case, snapshot_for_workflow, snapshot_hash


def _validate_case_body(body):
    for field in ("input_payload", "fixtures", "assertions", "output_schema"):
        value = body.get(field)
        if field in body and not isinstance(value, dict):
            return f"{field} must be a JSON object."
    assertions = body.get("assertions", {})
    for field in ("must_propose", "must_not_propose"):
        if field in assertions and (
            not isinstance(assertions[field], list)
            or any(not isinstance(item, dict) for item in assertions[field])
        ):
            return f"assertions.{field} must be a list of typed matcher objects."
    if "protected_entity_ids" in assertions and (
        not isinstance(assertions["protected_entity_ids"], list)
        or any(
            not isinstance(i, (str, int)) for i in assertions["protected_entity_ids"]
        )
    ):
        return "assertions.protected_entity_ids must be a list of strings or integers."
    if assertions.get("approval_policy") not in (None, "required"):
        return "assertions.approval_policy supports only 'required'."
    allowlist = body.get("effect_allowlist")
    if allowlist is not None and (
        not isinstance(allowlist, list)
        or any(not isinstance(tool, str) for tool in allowlist)
    ):
        return "effect_allowlist must be a list of tool names."
    schema = body.get("output_schema")
    if schema:
        try:
            from jsonschema import Draft202012Validator

            Draft202012Validator.check_schema(schema)
        except Exception as exc:  # noqa: BLE001
            return f"output_schema is invalid ({type(exc).__name__})."
    try:
        if body.get("max_cost") is not None and float(body["max_cost"]) < 0:
            return "max_cost cannot be negative."
        if body.get("max_latency_ms") is not None and int(body["max_latency_ms"]) < 1:
            return "max_latency_ms must be positive."
    except (TypeError, ValueError):
        return "Cost and latency bounds must be numeric."
    return None


def _case_snapshot(case):
    return {
        "name": case.name,
        "workflow_version_id": str(case.workflow_version_id),
        "input_payload": case.input_payload,
        "fixtures": case.fixtures,
        "assertions": case.assertions,
        "effect_allowlist": case.effect_allowlist,
        "output_schema": case.output_schema,
        "max_cost": str(case.max_cost) if case.max_cost is not None else None,
        "max_latency_ms": case.max_latency_ms,
        "state": case.state,
        "expected_manifest": case.expected_manifest,
    }


class RegressionCaseViewSet(viewsets.ViewSet):
    permission_classes = (IsAuthenticated,)

    def _membership(self, workspace_id):
        return WorkspaceMembership.objects.filter(
            user=self.request.user,
            workspace_id=workspace_id,
            role__in=("admin", "member"),
        ).first()

    def list(self, request):
        rows = RegressionCase.objects.filter(
            workspace_id__in=WorkspaceMembership.objects.filter(
                user=request.user, role__in=("admin", "member")
            ).values("workspace_id")
        )
        if request.query_params.get("workflow_id"):
            rows = rows.filter(workflow_id=request.query_params["workflow_id"])
        return Response(
            [
                self._serialize(case)
                for case in rows.select_related("workflow_version")[:200]
            ]
        )

    def create(self, request):
        invalid = _validate_case_body(request.data)
        if invalid:
            return Response({"error": invalid}, status=400)
        workflow_id = request.data.get("workflow_id")
        workspace_id = request.data.get("workspace_id") or request.headers.get(
            "X-Workspace-ID"
        )
        membership = self._membership(workspace_id)
        workflow = VisualWorkflow.objects.filter(
            pk=workflow_id, user=request.user
        ).first()
        if not membership or not workflow:
            return Response(
                {"error": "Authorized workflow and workspace are required."}, status=403
            )
        baseline = WorkflowExecution.objects.filter(
            pk=request.data.get("baseline_run_id"),
            workflow=workflow,
            workspace_id=workspace_id,
        ).first()
        version_id = request.data.get("workflow_version_id") or (
            baseline.workflow_version_id if baseline else None
        )
        version = WorkflowVersion.objects.filter(
            pk=version_id, workflow=workflow
        ).first()
        if not version:
            return Response(
                {"error": "A baseline run or workflow version is required."}, status=400
            )
        payload = request.data
        case = RegressionCase.objects.create(
            workspace_id=workspace_id,
            workflow=workflow,
            workflow_version=version,
            name=str(payload.get("name", "Regression case"))[:200],
            fixture_payload=payload.get("fixtures", {}),
            fixtures=payload.get("fixtures", {}),
            input_payload=payload.get(
                "input_payload", baseline.input_data if baseline else {}
            ),
            expected_manifest=payload.get("expected_manifest", {}),
            assertions=payload.get("assertions", {}),
            effect_allowlist=payload.get("effect_allowlist", []),
            output_schema=payload.get("output_schema", {}),
            max_cost=payload.get("max_cost"),
            max_latency_ms=payload.get("max_latency_ms"),
            created_by=request.user,
        )
        RegressionCaseRevision.objects.create(
            case=case,
            version=1,
            snapshot=_case_snapshot(case),
            change_reason=str(payload.get("change_reason", "Promoted baseline")),
            actor=request.user,
        )
        from .product_control import record_product_event

        record_product_event(
            workspace_id=workspace_id,
            event_type="regression_saved",
            event_key=f"regression_saved:{case.pk}:1",
            actor=request.user,
            properties={"workflow_id": str(workflow.pk), "version_id": str(version.pk)},
        )
        return Response(self._serialize(case), status=201)

    def retrieve(self, request, pk=None):
        case = get_object_or_404(
            RegressionCase.objects.filter(
                workspace_id__in=WorkspaceMembership.objects.filter(
                    user=request.user, role__in=("admin", "member")
                ).values("workspace_id")
            ),
            pk=pk,
        )
        return Response(self._serialize(case))

    def partial_update(self, request, pk=None):
        invalid = _validate_case_body(request.data)
        if invalid:
            return Response({"error": invalid}, status=400)
        with transaction.atomic():
            case = get_object_or_404(
                RegressionCase.objects.select_for_update().filter(
                    workspace_id__in=WorkspaceMembership.objects.filter(
                        user=request.user, role__in=("admin", "member")
                    ).values("workspace_id")
                ),
                pk=pk,
            )
            if (
                not request.data.get("change_reason")
                or len(str(request.data["change_reason"]).strip()) < 8
            ):
                return Response(
                    {"error": "A review reason of at least 8 characters is required."},
                    status=400,
                )
            if request.data.get("expected_case_version") != case.case_version:
                return Response(
                    {"error": "Regression case version is stale."}, status=409
                )
            membership = (
                WorkspaceMembership.objects.select_for_update()
                .filter(
                    user=request.user,
                    workspace_id=case.workspace_id,
                    role__in=("admin", "member"),
                )
                .first()
            )
            if not membership:
                return Response(
                    {"error": "Workspace access changed; reload and retry."}, status=403
                )
            if (
                request.data.get("state") in ("ignored", "flaky")
                and membership.role != "admin"
            ):
                return Response(
                    {
                        "error": "Only workspace admins may mark mandatory cases ignored or flaky."
                    },
                    status=403,
                )
            fields = (
                "name",
                "input_payload",
                "fixtures",
                "assertions",
                "effect_allowlist",
                "output_schema",
                "max_cost",
                "max_latency_ms",
                "expected_manifest",
                "state",
            )
            for field in fields:
                if field in request.data:
                    setattr(case, field, request.data[field])
            case.fixture_payload = case.fixtures
            case.case_version += 1
            case.review_reason = str(request.data["change_reason"])[:2000]
            case.reviewed_by = request.user if membership.role == "admin" else None
            case.save()
            RegressionCaseRevision.objects.create(
                case=case,
                version=case.case_version,
                snapshot=_case_snapshot(case),
                change_reason=case.review_reason,
                actor=request.user,
            )
            return Response(self._serialize(case))

    @action(detail=True, methods=["get"])
    def revisions(self, request, pk=None):
        case = get_object_or_404(
            RegressionCase.objects.filter(
                workspace_id__in=WorkspaceMembership.objects.filter(
                    user=request.user, role__in=("admin", "member")
                ).values("workspace_id")
            ),
            pk=pk,
        )
        return Response(
            [
                {
                    "version": row.version,
                    "snapshot": row.snapshot,
                    "change_reason": row.change_reason,
                    "actor_id": str(row.actor_id),
                    "created_at": row.created_at,
                }
                for row in case.revisions.all()
            ]
        )

    @staticmethod
    def _serialize(case):
        return {
            "id": str(case.pk),
            "workflow_id": str(case.workflow_id),
            "workspace_id": str(case.workspace_id),
            "name": case.name,
            "version": case.case_version,
            "state": case.state,
            "input_payload": case.input_payload,
            "fixtures": case.fixtures,
            "assertions": case.assertions,
            "effect_allowlist": case.effect_allowlist,
            "output_schema": case.output_schema,
            "max_cost": str(case.max_cost) if case.max_cost is not None else None,
            "max_latency_ms": case.max_latency_ms,
            "workflow_version_id": str(case.workflow_version_id),
        }


class ReleaseGateViewSet(viewsets.ViewSet):
    permission_classes = (IsAuthenticated,)

    def _workflow(self, pk):
        return get_object_or_404(
            VisualWorkflow.objects.filter(user=self.request.user), pk=pk
        )

    def list(self, request):
        gates = ReleaseGate.objects.filter(
            workspace_id__in=WorkspaceMembership.objects.filter(
                user=request.user, role__in=("admin", "member")
            ).values("workspace_id")
        )
        if request.query_params.get("workflow_id"):
            gates = gates.filter(workflow_id=request.query_params["workflow_id"])
        return Response([self._gate_json(g) for g in gates])

    @action(detail=True, methods=["get", "put"])
    @transaction.atomic
    def policy(self, request, pk=None):
        workflow = self._workflow(pk)
        workspace_id = (
            request.data.get("workspace_id")
            if request.method == "PUT"
            else request.query_params.get("workspace_id")
        )
        membership = WorkspaceMembership.objects.filter(
            user=request.user, workspace_id=workspace_id, role__in=("admin", "member")
        ).first()
        if not membership:
            return Response({"error": "Select an authorized workspace."}, status=403)
        gate = (
            ReleaseGate.objects.select_for_update()
            .filter(workflow=workflow, workspace_id=workspace_id)
            .first()
        )
        if request.method == "GET":
            body = (
                self._gate_json(gate)
                if gate
                else {"enabled": False, "required_case_ids": [], "revision": 0}
            )
            override = (
                ReleaseGateOverride.objects.filter(
                    workflow=workflow, workspace_id=workspace_id
                )
                .order_by("-created_at")
                .first()
            )
            body["override"] = (
                {
                    "id": str(override.pk),
                    "actor_id": str(override.actor_id),
                    "reason": override.reason,
                    "expires_at": override.expires_at.isoformat(),
                    "active": override.expires_at > timezone.now()
                    and override.actor.workspace_memberships.filter(
                        workspace_id=workspace_id, role="admin"
                    ).exists(),
                }
                if override
                else None
            )
            return Response(body)
        if membership.role != "admin":
            return Response(
                {"error": "Only workspace admins may change release gate policy."},
                status=403,
            )
        if gate and request.data.get("expected_revision") != gate.revision:
            return Response(
                {"error": "Release gate policy revision is stale."}, status=409
            )
        ids = request.data.get("required_case_ids", [])
        cases = list(
            RegressionCase.objects.filter(
                pk__in=ids, workspace_id=workspace_id, workflow=workflow
            )
        )
        if len(cases) != len(set(ids)):
            return Response(
                {
                    "error": "Every required case must belong to this workflow and workspace."
                },
                status=400,
            )
        ratio = float(request.data.get("minimum_pass_ratio", 1))
        if not 0 < ratio <= 1:
            return Response(
                {"error": "minimum_pass_ratio must be between 0 and 1."}, status=400
            )
        if not gate:
            gate = ReleaseGate.objects.create(
                workflow=workflow, workspace_id=workspace_id, updated_by=request.user
            )
        gate.required_cases.set(cases)
        gate.minimum_pass_ratio = ratio
        gate.block_unknown = bool(request.data.get("block_unknown", True))
        gate.enabled = bool(request.data.get("enabled", True))
        gate.revision += 1
        gate.updated_by = request.user
        gate.save()
        return Response(self._gate_json(gate))

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def override(self, request, pk=None):
        workflow = self._workflow(pk)
        workspace_id = request.data.get("workspace_id") or request.headers.get(
            "X-Workspace-ID"
        )
        membership = (
            WorkspaceMembership.objects.select_for_update()
            .filter(user=request.user, workspace_id=workspace_id, role="admin")
            .first()
        )
        if not membership:
            return Response(
                {"error": "Only a workspace admin may authorize a release override."},
                status=403,
            )
        reason = str(request.data.get("reason", "")).strip()
        if len(reason) < 12:
            return Response(
                {"error": "Override reason must contain at least 12 characters."},
                status=400,
            )
        try:
            expires = datetime.fromisoformat(str(request.data.get("expires_at")))
            if timezone.is_naive(expires):
                expires = timezone.make_aware(expires)
        except (TypeError, ValueError):
            return Response(
                {"error": "A valid expires_at timestamp is required."}, status=400
            )
        now = timezone.now()
        if expires <= now or expires > now + timedelta(hours=24):
            return Response(
                {"error": "Override expiry must be within the next 24 hours."},
                status=400,
            )
        row = ReleaseGateOverride.objects.create(
            workspace_id=workspace_id,
            workflow=workflow,
            actor=request.user,
            reason=reason,
            expires_at=expires,
        )
        return Response(
            {
                "id": str(row.pk),
                "reason": row.reason,
                "expires_at": row.expires_at,
                "actor_id": str(row.actor_id),
            },
            status=201,
        )

    @action(detail=True, methods=["post"])
    def evaluate(self, request, pk=None):
        workflow = self._workflow(pk)
        workspace_id = request.data.get("workspace_id") or request.headers.get(
            "X-Workspace-ID"
        )
        membership = WorkspaceMembership.objects.filter(
            user=request.user, workspace_id=workspace_id, role__in=("admin", "member")
        ).first()
        if not membership:
            return Response({"error": "Select an authorized workspace."}, status=403)
        with transaction.atomic():
            locked = VisualWorkflow.objects.select_for_update().get(pk=workflow.pk)
            snapshot = snapshot_for_workflow(locked)
            requested_version = request.data.get("candidate_version_id")
            version = (
                WorkflowVersion.objects.filter(
                    pk=requested_version, workflow=locked
                ).first()
                if requested_version
                else None
            )
            if version:
                snapshot = {
                    "nodes": version.nodes_snapshot,
                    "edges": version.edges_snapshot,
                    "variables": version.variables_snapshot,
                    "settings": version.settings_snapshot,
                }
            else:
                number = (
                    locked.version_history.order_by("-version_number")
                    .values_list("version_number", flat=True)
                    .first()
                    or 0
                ) + 1
                version = WorkflowVersion.objects.create(
                    workflow=locked,
                    version_number=number,
                    nodes_snapshot=snapshot["nodes"],
                    edges_snapshot=snapshot["edges"],
                    variables_snapshot=snapshot["variables"],
                    settings_snapshot=snapshot["settings"],
                    change_description="Regression evaluation candidate",
                    created_by=request.user,
                )
            digest = snapshot_hash(snapshot)
        gate = ReleaseGate.objects.filter(
            workflow=workflow, workspace_id=workspace_id, enabled=True
        ).first()
        cases = list(
            gate.required_cases.all()
            if gate and gate.required_cases.exists()
            else RegressionCase.objects.filter(
                workflow=workflow, workspace_id=workspace_id, state="active"
            )
        )
        matrix = []
        for case in cases:
            if case.state != "active":
                matrix.append(
                    {
                        "case_id": str(case.pk),
                        "case": case.name,
                        "status": "unknown",
                        "failures": ["Case is marked for ignore/flaky review."],
                        "evidence": None,
                    }
                )
                continue
            record = run_case(
                case,
                workspace=membership.workspace,
                user=request.user,
                candidate_version=version,
                snapshot_digest=digest,
            )
            matrix.append(
                {
                    "case_id": str(case.pk),
                    "case": case.name,
                    "status": record.status,
                    "failures": record.failures,
                    "evidence": record.evidence,
                }
            )
        return Response(
            {
                "candidate_version_id": str(version.pk),
                "snapshot_hash": digest,
                "matrix": matrix,
                "no_external_writes": True,
            }
        )

    @staticmethod
    def _gate_json(gate):
        return {
            "id": str(gate.pk),
            "workflow_id": str(gate.workflow_id),
            "workspace_id": str(gate.workspace_id),
            "enabled": gate.enabled,
            "minimum_pass_ratio": float(gate.minimum_pass_ratio),
            "block_unknown": gate.block_unknown,
            "revision": gate.revision,
            "required_case_ids": list(
                map(str, gate.required_cases.values_list("pk", flat=True))
            ),
            "updated_at": gate.updated_at,
        }
