"""
Satellite domain tables for durable orchestration (workspace-scoped).

Additive only — does not replace VisualWorkflow / WorkflowExecution.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from .domain import ApprovalStatus, EffectStatus, ExecutionMode, RunStatus


class StepAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="step_attempts",
    )
    run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="step_attempts",
    )
    node_id = models.CharField(max_length=128)
    attempt_number = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=32, default=RunStatus.QUEUED)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)  # noqa: RUF012
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["run", "node_id", "attempt_number"],
                name="uniq_step_attempt_per_run_node",
            ),
        ]


class RunEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="run_events",
    )
    run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="run_events",
    )
    sequence = models.PositiveBigIntegerField()
    event_type = models.CharField(max_length=64)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("sequence",)  # noqa: RUF012
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["run", "sequence"],
                name="uniq_run_event_sequence",
            ),
        ]


class Artifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="artifacts",
    )
    run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="artifacts",
        null=True,
        blank=True,
    )
    kind = models.CharField(max_length=64)
    content_type = models.CharField(max_length=128, blank=True)
    storage_key = models.CharField(max_length=512, blank=True)
    checksum_sha256 = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)  # noqa: RUF012


class EffectIntent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="effect_intents",
    )
    run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="effect_intents",
    )
    integration_key = models.CharField(max_length=128)
    method = models.CharField(max_length=128)
    payload_digest = models.CharField(max_length=64)
    canonical_payload = models.JSONField(default=dict)
    status = models.CharField(max_length=32, default=EffectStatus.PROPOSED)
    execution_mode = models.CharField(
        max_length=32, default=ExecutionMode.LIVE
    )
    idempotency_key = models.CharField(max_length=128)
    provider_receipt = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["workspace", "idempotency_key"],
                name="uniq_effect_idempotency_per_workspace",
            ),
        ]


class Approval(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="approvals",
    )
    effect = models.ForeignKey(
        EffectIntent,
        on_delete=models.CASCADE,
        related_name="approvals",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="orchestration_approvals",
    )
    status = models.CharField(max_length=32, default=ApprovalStatus.PENDING)
    payload_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)  # noqa: RUF012


class Replay(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="replays",
    )
    source_run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="replays",
    )
    workflow_version = models.ForeignKey(
        "workflow_builder.WorkflowVersion",
        on_delete=models.PROTECT,
        related_name="replays",
    )
    execution_mode = models.CharField(
        max_length=32, default=ExecutionMode.REPLAY
    )
    result_manifest = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_replays",
    )
    created_at = models.DateTimeField(auto_now_add=True)


class Comparison(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="comparisons",
    )
    left_run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="comparisons_as_left",
    )
    right_run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="comparisons_as_right",
        null=True,
        blank=True,
    )
    diff = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class RegressionCase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="regression_cases",
    )
    name = models.CharField(max_length=200)
    workflow_version = models.ForeignKey(
        "workflow_builder.WorkflowVersion",
        on_delete=models.CASCADE,
        related_name="regression_cases",
    )
    fixture_payload = models.JSONField(default=dict)
    expected_manifest = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
