"""Workspace-admin policy lifecycle and deterministic preflight API."""

import copy

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.audit_stream import append_event
from authentication.models import Workspace, WorkspaceMembership
from workflow_builder.models import VisualWorkflow, WorkflowVersion

from .models import PolicyEvaluation, PolicyTemplate, PolicyVersion, RegressionCase
from .policy import (
    action_context,
    evaluate_policy,
    merge_constraints,
    record_policy_evaluation,
    validate_policy_rules,
)


def _membership(request, workspace_id, roles=("admin", "member")):
    row = WorkspaceMembership.objects.filter(
        user=request.user, workspace_id=workspace_id, role__in=roles
    ).first()
    if not row:
        raise PermissionDenied(
            {
                "code": "workspace_policy_access_denied",
                "message": "Workspace policy access is not authorized.",
            }
        )
    return row


def _admin(request, workspace_id):
    return _membership(request, workspace_id, ("admin",))


def _serialize_policy(row):
    return {
        "id": str(row.pk),
        "workspace_id": str(row.workspace_id),
        "version": row.version,
        "policy_version": row.policy_version,
        "status": row.status,
        "rules": row.rules,
        "constraints": row.constraints,
        "inherited_constraints": row.inherited_constraints,
        "template_id": str(row.template_id) if row.template_id else None,
        "change_reason": row.change_reason,
        "created_by": str(row.created_by_id),
        "tested_at": row.tested_at,
        "test_report": row.test_report,
        "reviewed_by": str(row.reviewed_by_id) if row.reviewed_by_id else None,
        "reviewed_at": row.reviewed_at,
        "activated_at": row.activated_at,
        "created_at": row.created_at,
    }


def _policy_input(row):
    return {
        "version": row.policy_version,
        "rules": row.rules,
        "constraints": merge_constraints(row.inherited_constraints, row.constraints),
    }


def _validate_constraints_within_parent(parent, child):
    merged = merge_constraints(parent, child)
    for key in ("allowed_providers", "allowed_regions"):
        if parent.get(key) and not merged.get(key):
            raise ValidationError(
                {
                    "code": "policy_constraint_conflict",
                    "message": f"No permitted values remain for {key}.",
                }
            )


class PolicyVersionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id):
        _membership(request, workspace_id)
        rows = PolicyVersion.objects.filter(workspace_id=workspace_id).select_related(
            "template"
        )
        active = rows.filter(status="active").first()
        return Response(
            {
                "active": _serialize_policy(active) if active else None,
                "versions": [_serialize_policy(row) for row in rows[:100]],
            }
        )

    def post(self, request, workspace_id):
        workspace = _admin(request, workspace_id).workspace
        reason = str(request.data.get("change_reason", "")).strip()
        template_id = request.data.get("template_id")
        template = (
            get_object_or_404(PolicyTemplate, pk=template_id, workspace=workspace)
            if template_id
            else None
        )
        inherited = copy.deepcopy(template.constraints) if template else {}
        rules = request.data.get("rules", template.rules if template else None)
        constraints = request.data.get("constraints", {})
        if not reason or len(reason) > 2000:
            raise ValidationError(
                {
                    "code": "change_reason_required",
                    "message": "Provide a change reason up to 2000 characters.",
                }
            )
        try:
            validate_policy_rules(rules, constraints)
        except ValueError as exc:
            raise ValidationError(
                {"code": "invalid_policy", "message": str(exc)}
            ) from exc
        _validate_constraints_within_parent(inherited, constraints)
        with transaction.atomic():
            Workspace.objects.select_for_update().get(pk=workspace.pk)
            next_version = (
                PolicyVersion.objects.filter(workspace=workspace)
                .order_by("-version")
                .values_list("version", flat=True)
                .first()
                or 0
            ) + 1
            row = PolicyVersion.objects.create(
                workspace=workspace,
                template=template,
                version=next_version,
                rules=rules,
                constraints=constraints,
                inherited_constraints=inherited,
                change_reason=reason,
                created_by=request.user,
            )
        append_event(
            event_type="policy.version_created",
            action="policy_draft_created",
            user=request.user,
            workspace_id=workspace.pk,
            target_type="policy_version",
            target_id=row.pk,
            metadata={
                "version": row.version,
                "template_id": str(template.pk) if template else None,
                "change_reason": reason,
                "status": row.status,
            },
        )
        return Response(_serialize_policy(row), status=status.HTTP_201_CREATED)


class PolicyTemplateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id):
        _membership(request, workspace_id)
        rows = PolicyTemplate.objects.filter(workspace_id=workspace_id)
        return Response(
            {
                "data": [
                    {
                        "id": str(r.pk),
                        "name": r.name,
                        "rules": r.rules,
                        "constraints": r.constraints,
                        "created_at": r.created_at,
                    }
                    for r in rows
                ]
            }
        )

    def post(self, request, workspace_id):
        workspace = _admin(request, workspace_id).workspace
        try:
            validate_policy_rules(
                request.data.get("rules"), request.data.get("constraints", {})
            )
        except ValueError as exc:
            raise ValidationError(
                {"code": "invalid_policy_template", "message": str(exc)}
            ) from exc
        name = str(request.data.get("name", "")).strip()
        if not name or len(name) > 120:
            raise ValidationError(
                {
                    "code": "invalid_template_name",
                    "message": "Template name is required and limited to 120 characters.",
                }
            )
        row = PolicyTemplate.objects.create(
            workspace=workspace,
            name=name,
            rules=request.data["rules"],
            constraints=request.data.get("constraints", {}),
            created_by=request.user,
        )
        append_event(
            event_type="policy.template_created",
            action="policy_template_created",
            user=request.user,
            workspace_id=workspace.pk,
            target_type="policy_template",
            target_id=row.pk,
            metadata={
                "template_name": row.name,
                "constraint_keys": sorted(row.constraints),
            },
        )
        return Response(
            {
                "id": str(row.pk),
                "name": row.name,
                "rules": row.rules,
                "constraints": row.constraints,
            },
            status=status.HTTP_201_CREATED,
        )


class PolicyLifecycleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, workspace_id, version_id, action):
        workspace = _admin(request, workspace_id).workspace
        with transaction.atomic():
            Workspace.objects.select_for_update().get(pk=workspace.pk)
            row = get_object_or_404(
                PolicyVersion.objects.select_for_update().filter(workspace=workspace),
                pk=version_id,
            )
            if action == "test":
                try:
                    validate_policy_rules(row.rules, row.constraints)
                    validate_policy_rules(
                        row.rules,
                        merge_constraints(row.inherited_constraints, row.constraints),
                    )
                except ValueError as exc:
                    raise ValidationError(
                        {"code": "policy_test_failed", "message": str(exc)}
                    ) from exc
                probe = {
                    "tool": "unknown-provider.unknown",
                    "provider": "unknown-provider",
                    "resource": "unknown",
                    "fields": [],
                    "region": "unknown",
                    "risk_level": "low",
                    "spend": 0,
                    "action": "write",
                }
                decision = evaluate_policy(_policy_input(row), probe)
                if decision.allowed:
                    raise ValidationError(
                        {
                            "code": "policy_test_failed",
                            "message": "Default-deny probe unexpectedly allowed an unknown tool.",
                        }
                    )
                row.tested_at = timezone.now()
                row.test_report = {
                    "status": "pass",
                    "checks": ["typed_schema", "unknown_tool_default_deny"],
                    "probe_decision": decision.as_dict(),
                    "policy_version": row.policy_version,
                }
                row.save(update_fields=["tested_at", "test_report"])
            elif action == "review":
                if not row.tested_at or row.status != "draft":
                    raise ValidationError(
                        {
                            "code": "policy_test_required",
                            "message": "Run deterministic policy tests before review.",
                        }
                    )
                if row.created_by_id == request.user.pk:
                    raise PermissionDenied(
                        {
                            "code": "independent_policy_review_required",
                            "message": "A different workspace administrator must review the policy.",
                        }
                    )
                row.reviewed_by = request.user
                row.reviewed_at = timezone.now()
                row.save(update_fields=["reviewed_by", "reviewed_at"])
            elif action == "activate":
                if (
                    row.status != "draft"
                    or not row.tested_at
                    or not row.reviewed_at
                    or row.reviewed_by_id == row.created_by_id
                ):
                    raise ValidationError(
                        {
                            "code": "policy_review_and_tests_required",
                            "message": "A tested, independently reviewed draft is required.",
                        }
                    )
                PolicyVersion.objects.filter(
                    workspace=workspace, status="active"
                ).update(status="retired")
                row.status = "active"
                row.activated_at = timezone.now()
                row.save(update_fields=["status", "activated_at"])
            else:
                raise ValidationError(
                    {
                        "code": "unknown_policy_action",
                        "message": "Action must be test, review, or activate.",
                    }
                )
        append_event(
            event_type=f"policy.{action}",
            action=f"policy_{action}",
            user=request.user,
            workspace_id=workspace.pk,
            target_type="policy_version",
            target_id=row.pk,
            metadata={
                "version": row.version,
                "policy_version": row.policy_version,
                "status": row.status,
            },
        )
        return Response(_serialize_policy(row))


class PolicyPreflightView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, workspace_id):
        _membership(request, workspace_id)
        actions = request.data.get("actions")
        version_id = request.data.get("version_id")
        workflow_id = request.data.get("workflow_id")
        workflow_revision = request.data.get("workflow_revision")
        workflow = (
            VisualWorkflow.objects.filter(pk=workflow_id, user=request.user).first()
            if workflow_id
            else None
        )
        if workflow_id and (
            not workflow
            or not WorkspaceMembership.objects.filter(
                user=request.user, workspace_id=workspace_id
            ).exists()
        ):
            raise PermissionDenied(
                {
                    "code": "workflow_policy_scope_denied",
                    "message": "Workflow is not in this authorized context.",
                }
            )
        workflow_version = None
        if request.data.get("workflow_version_id"):
            workflow_version = (
                get_object_or_404(
                    WorkflowVersion,
                    pk=request.data["workflow_version_id"],
                    workflow=workflow,
                )
                if workflow
                else None
            )
            if not workflow_version:
                raise ValidationError(
                    {
                        "code": "workflow_version_required",
                        "message": "An owned workflow is required for a version-bound policy evaluation.",
                    }
                )
        if not isinstance(actions, list) or not 1 <= len(actions) <= 100:
            raise ValidationError(
                {
                    "code": "invalid_preflight_actions",
                    "message": "actions must contain 1..100 action objects.",
                }
            )
        version = (
            get_object_or_404(PolicyVersion, pk=version_id, workspace_id=workspace_id)
            if version_id
            else PolicyVersion.objects.filter(
                workspace_id=workspace_id, status="active"
            ).first()
        )
        policy = _policy_input(version) if version else None
        evaluated = []
        for index, raw in enumerate(actions):
            if not isinstance(raw, dict):
                raise ValidationError(
                    {
                        "code": "invalid_preflight_action",
                        "message": f"actions[{index}] must be an object.",
                    }
                )
            try:
                from api_integrations.models import IntegrationConnection
                from orchestration_contracts.effects import tool_is_read_only
                from security.injection import classify_effect_risk

                tool = str(raw.get("tool", ""))
                params = raw.get("params", {})
                if not isinstance(params, dict):
                    raise ValueError("params must be an object")
                action_kind = "read" if tool_is_read_only(tool) else "write"
                risk = (
                    "low"
                    if action_kind == "read"
                    else classify_effect_risk(tool, params).risk.value
                )
                provider = tool.split(".", 1)[0] if "." in tool else ""
                candidates = [
                    row
                    for row in IntegrationConnection.objects.filter(
                        workspace_id=workspace_id,
                        provider=provider,
                        status="active",
                        revoked_at__isnull=True,
                    )
                    if tool in row.allowed_tools
                ]
                region = candidates[0].region if len(candidates) == 1 else "unknown"
                context = action_context(
                    tool=tool,
                    params=params,
                    provider=provider,
                    region=region,
                    risk_level=risk,
                    action=action_kind,
                )
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    {
                        "code": "invalid_preflight_action",
                        "message": f"actions[{index}] is invalid.",
                    }
                ) from exc
            decision = evaluate_policy(policy, context)
            try:
                revision_value = (
                    int(workflow_revision) if workflow_revision is not None else None
                )
            except (ValueError, TypeError) as exc:
                raise ValidationError(
                    {
                        "code": "invalid_workflow_revision",
                        "message": "workflow_revision must be a positive integer.",
                    }
                ) from exc
            if revision_value is not None and revision_value < 1:
                raise ValidationError(
                    {
                        "code": "invalid_workflow_revision",
                        "message": "workflow_revision must be a positive integer.",
                    }
                )
            evidence = record_policy_evaluation(
                workspace_id=workspace_id,
                action=context,
                decision=decision,
                actor=request.user,
                workflow=workflow,
                workflow_version=workflow_version,
                workflow_revision=revision_value,
            )
            evaluated.append(
                {
                    "index": index,
                    "action": context,
                    "decision": decision.as_dict(),
                    "evaluation_id": str(evidence.pk),
                }
            )
        blocked = sum(not row["decision"]["allowed"] for row in evaluated)
        needs_approval = sum(
            row["decision"]["allowed"] and row["decision"]["requires_approval"]
            for row in evaluated
        )
        return Response(
            {
                "policy_version": policy["version"] if policy else "none",
                "mode": "dry_run",
                "counts": {
                    "total": len(evaluated),
                    "blocked": blocked,
                    "needs_approval": needs_approval,
                    "allowed_without_approval": len(evaluated)
                    - blocked
                    - needs_approval,
                },
                "decisions": evaluated,
            }
        )


class PolicyDiffView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id, version_id):
        _membership(request, workspace_id)
        candidate = get_object_or_404(
            PolicyVersion, pk=version_id, workspace_id=workspace_id
        )
        baseline_id = request.query_params.get("against")
        baseline = (
            get_object_or_404(PolicyVersion, pk=baseline_id, workspace_id=workspace_id)
            if baseline_id
            else PolicyVersion.objects.filter(
                workspace_id=workspace_id, status="active"
            )
            .exclude(pk=candidate.pk)
            .first()
        )
        if not baseline:
            return Response(
                {
                    "baseline": None,
                    "candidate": _serialize_policy(candidate),
                    "changes": [
                        {
                            "path": "/",
                            "before": None,
                            "after": {
                                "rules": candidate.rules,
                                "constraints": candidate.constraints,
                            },
                        }
                    ],
                }
            )
        before = {
            "rules": baseline.rules,
            "constraints": baseline.constraints,
            "inherited_constraints": baseline.inherited_constraints,
        }
        after = {
            "rules": candidate.rules,
            "constraints": candidate.constraints,
            "inherited_constraints": candidate.inherited_constraints,
        }
        changes = []
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                changes.append(
                    {
                        "path": f"/{key}",
                        "before": before.get(key),
                        "after": after.get(key),
                    }
                )
        return Response(
            {
                "baseline": _serialize_policy(baseline),
                "candidate": _serialize_policy(candidate),
                "changes": changes,
            }
        )


class PolicyRegressionCaseView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, workspace_id, evaluation_id):
        _admin(request, workspace_id)
        evaluation = get_object_or_404(
            PolicyEvaluation.objects.select_related(
                "run",
                "run__workflow",
                "run__workflow_version",
                "workflow",
                "workflow_version",
            ),
            pk=evaluation_id,
            workspace_id=workspace_id,
        )
        workflow = evaluation.workflow or (
            evaluation.run.workflow if evaluation.run else None
        )
        version = (
            evaluation.workflow_version
            or (evaluation.run.workflow_version if evaluation.run else None)
            or (workflow.published_version if workflow else None)
        )
        if not workflow or not version:
            raise ValidationError(
                {
                    "code": "regression_source_missing",
                    "message": "Policy evaluation has no workflow-version source.",
                }
            )
        assertion = {
            "tool": evaluation.tool,
            "policy_allowed": bool(evaluation.decision.get("allowed")),
            "policy_reason": evaluation.decision.get("reason"),
        }
        if evaluation.resource and evaluation.resource != "unknown":
            assertion["target"] = evaluation.resource
        case = RegressionCase.objects.create(
            workspace_id=workspace_id,
            workflow=workflow,
            workflow_version=version,
            name=f"Policy: {evaluation.tool}"[:200],
            fixture_payload={},
            expected_manifest={},
            input_payload=evaluation.run.input_data if evaluation.run else {},
            fixtures={},
            assertions={
                "policy_decisions": [assertion],
                "approval_policy": "required" if evaluation.action == "write" else None,
            },
            effect_allowlist=[evaluation.tool],
            created_by=request.user,
        )
        from .models import RegressionCaseRevision

        RegressionCaseRevision.objects.create(
            case=case,
            version=1,
            snapshot={
                "assertions": case.assertions,
                "effect_allowlist": case.effect_allowlist,
                "workflow_version_id": str(case.workflow_version_id),
                "workflow_revision": evaluation.workflow_revision,
            },
            change_reason=f"Generated from policy evaluation {evaluation.pk}",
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
        return Response(
            {
                "id": str(case.pk),
                "name": case.name,
                "assertions": case.assertions,
                "source_evaluation_id": str(evaluation.pk),
                "review_required": True,
            },
            status=status.HTTP_201_CREATED,
        )
