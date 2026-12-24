"""
Satellite domain tables for durable orchestration (workspace-scoped).

Additive only — does not replace VisualWorkflow / WorkflowExecution.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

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
        ordering = ("created_at",)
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
    created_at = models.DateTimeField(default=timezone.now)
    previous_hash = models.CharField(max_length=64, blank=True, default="")
    integrity_hash = models.CharField(max_length=64, blank=True, default="")

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Run events are immutable.")
        from .provenance import scrub

        self.payload = scrub(self.payload)
        previous = (
            type(self)
            .objects.filter(run_id=self.run_id)
            .order_by("-sequence")
            .values_list("integrity_hash", flat=True)
            .first()
            or ""
        )
        self.previous_hash = previous
        self.created_at = self.created_at or timezone.now()
        from .provenance import event_hash

        self.integrity_hash = event_hash(self, previous)
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Run events are immutable.")

    class Meta:
        ordering = ("sequence",)
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["run", "sequence"],
                name="uniq_run_event_sequence",
            ),
        ]


class RunManifest(models.Model):
    """Immutable, scrubbed capture of run inputs, outputs and replay dependencies."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="run_manifests",
    )
    run = models.OneToOneField(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="manifest",
    )
    schema_version = models.PositiveSmallIntegerField(default=1)
    manifest = models.JSONField(default=dict)
    integrity_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Run manifests are immutable.")
        if self.run.workspace_id != self.workspace_id:
            raise ValidationError("Manifest and run must belong to the same workspace.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Run manifests are immutable.")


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
        ordering = ("-created_at",)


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
    execution_mode = models.CharField(max_length=32, default=ExecutionMode.LIVE)
    idempotency_key = models.CharField(max_length=128)
    provider_receipt = models.JSONField(default=dict, blank=True)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requested_effect_intents",
    )
    risk_level = models.CharField(max_length=16, default="medium")
    reason = models.TextField(blank=True)
    source_artifact = models.ForeignKey(
        "orchestration_contracts.Artifact",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_for_effects",
    )
    pre_action_snapshot = models.JSONField(default=dict, blank=True)
    approval_scope = models.CharField(max_length=32, default="single_intent")
    connection_ref = models.CharField(max_length=128, blank=True)
    policy_version = models.CharField(max_length=64, blank=True)
    policy_decision = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            immutable = (
                "workspace_id",
                "run_id",
                "integration_key",
                "method",
                "payload_digest",
                "canonical_payload",
                "requester_id",
                "risk_level",
                "reason",
                "source_artifact_id",
                "pre_action_snapshot",
                "approval_scope",
                "connection_ref",
                "policy_version",
                "policy_decision",
                "execution_mode",
                "idempotency_key",
            )
            original = type(self).objects.only(*immutable).get(pk=self.pk)
            if any(
                getattr(original, field) != getattr(self, field) for field in immutable
            ):
                raise ValidationError(
                    "Effect intent identity and payload are immutable; create a new intent for changes."
                )
        super().save(*args, **kwargs)

    class Meta:
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["workspace", "idempotency_key"],
                name="uniq_effect_idempotency_per_workspace",
            ),
        ]


class Approval(models.Model):
    STATUS_CHOICES = [
        (s, s.replace("_", " ").title())
        for s in ("pending", "granted", "denied", "expired", "revoked", "consumed")
    ]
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
    status = models.CharField(
        max_length=32, choices=STATUS_CHOICES, default=ApprovalStatus.PENDING
    )
    payload_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_approvals",
    )
    revision = models.PositiveIntegerField(default=1)
    comment = models.TextField(blank=True)

    class Meta:
        ordering = ("-created_at",)


class ApprovalAudit(models.Model):
    """Append-only decision and assignment trail for an approval intent."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    approval = models.ForeignKey(
        Approval, on_delete=models.CASCADE, related_name="audit_entries"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approval_audit_entries",
    )
    action = models.CharField(max_length=32)
    comment = models.TextField(blank=True)
    intent_digest = models.CharField(max_length=64)
    policy_version = models.CharField(max_length=64, blank=True)
    connection_ref = models.CharField(max_length=128, blank=True)
    revision = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Approval audit entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Approval audit entries are append-only.")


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
    execution_mode = models.CharField(max_length=32, default=ExecutionMode.REPLAY)
    result_manifest = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_replays",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self._state.adding:
            from billing.usage import QuotaExceeded, admit_periodic_operation

            if self.source_run.workspace_id != self.workspace_id:
                raise ValidationError(
                    "Replay source run must belong to this workspace."
                )
            try:
                with transaction.atomic():
                    admit_periodic_operation(
                        self.workspace_id, "replays", event_key=f"replay:{self.pk}"
                    )
                    return super().save(*args, **kwargs)
            except QuotaExceeded as exc:
                raise ValidationError(str(exc)) from exc
        return super().save(*args, **kwargs)


class ReplayJob(models.Model):
    STATUS = (
        ("queued", "Queued"),
        ("running", "Running"),
        ("completed", "Completed"),
        ("blocked", "Blocked"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
        ("timed_out", "Timed out"),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace", on_delete=models.CASCADE, related_name="replay_jobs"
    )
    source_run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.PROTECT,
        related_name="replay_jobs",
    )
    workflow_version = models.ForeignKey(
        "workflow_builder.WorkflowVersion",
        on_delete=models.PROTECT,
        related_name="replay_jobs",
    )
    replay_run = models.OneToOneField(
        "workflow_builder.WorkflowExecution",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="replay_job",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="replay_jobs"
    )
    idempotency_key = models.CharField(max_length=200)
    request_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=STATUS, default="queued")
    cancel_requested = models.BooleanField(default=False)
    input_snapshot = models.JSONField(default=dict)
    input_manifest_hash = models.CharField(max_length=64)
    candidate_settings = models.JSONField(default=dict)
    encrypted_fixtures = models.BinaryField(default=bytes, blank=True)
    fixture_expires_at = models.DateTimeField(null=True, blank=True)
    timeout_seconds = models.PositiveSmallIntegerField(default=30)
    result_manifest = models.JSONField(default=dict, blank=True)
    result_manifest_hash = models.CharField(max_length=64, blank=True)
    error = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "idempotency_key"),
                name="uniq_replay_idempotency_workspace",
            )
        ]
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        if self._state.adding:
            if (
                self.source_run.workspace_id != self.workspace_id
                or self.workflow_version.workflow_id != self.source_run.workflow_id
            ):
                raise ValidationError(
                    "Replay source, candidate version, and workspace must match."
                )
            from billing.usage import QuotaExceeded, admit_periodic_operation

            try:
                with transaction.atomic():
                    admit_periodic_operation(
                        self.workspace_id,
                        "replays",
                        event_key=f"replay-job:{self.workspace_id}:{self.idempotency_key}",
                    )
                    return super().save(*args, **kwargs)
            except QuotaExceeded as exc:
                raise ValidationError(str(exc)) from exc
        old = type(self).objects.filter(pk=self.pk).first()
        if old:
            frozen = (
                "workspace_id",
                "source_run_id",
                "workflow_version_id",
                "created_by_id",
                "idempotency_key",
                "request_hash",
                "input_snapshot",
                "input_manifest_hash",
                "candidate_settings",
                "encrypted_fixtures",
                "fixture_expires_at",
                "timeout_seconds",
            )
            if any(getattr(old, key) != getattr(self, key) for key in frozen):
                raise ValidationError("Replay job inputs are immutable.")
            if old.status in (
                "completed",
                "blocked",
                "failed",
                "cancelled",
                "timed_out",
            ):
                raise ValidationError("Finalized replay jobs are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Replay jobs are immutable audit records.")

    @property
    def fixtures(self):
        if not self.encrypted_fixtures:
            return {}
        from workflow_builder.document_workflow import decrypt_payload

        return decrypt_payload(bytes(self.encrypted_fixtures))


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

    def save(self, *args, **kwargs):
        if self._state.adding:
            from billing.usage import QuotaExceeded, admit_periodic_operation

            if self.left_run.workspace_id != self.workspace_id or (
                self.right_run_id and self.right_run.workspace_id != self.workspace_id
            ):
                raise ValidationError("Compared runs must belong to this workspace.")
            try:
                with transaction.atomic():
                    admit_periodic_operation(
                        self.workspace_id,
                        "comparisons",
                        event_key=f"comparison:{self.pk}",
                    )
                    return super().save(*args, **kwargs)
            except QuotaExceeded as exc:
                raise ValidationError(str(exc)) from exc
        return super().save(*args, **kwargs)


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
    workflow = models.ForeignKey(
        "workflow_builder.VisualWorkflow",
        on_delete=models.CASCADE,
        related_name="regression_cases",
    )
    case_version = models.PositiveIntegerField(default=1)
    input_payload = models.JSONField(default=dict, blank=True)
    fixtures = models.JSONField(default=dict, blank=True)
    assertions = models.JSONField(default=dict, blank=True)
    effect_allowlist = models.JSONField(default=list, blank=True)
    output_schema = models.JSONField(default=dict, blank=True)
    max_cost = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True
    )
    max_latency_ms = models.PositiveIntegerField(null=True, blank=True)
    state = models.CharField(
        max_length=16,
        default="active",
        choices=(("active", "Active"), ("ignored", "Ignored"), ("flaky", "Flaky")),
    )
    review_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_regression_cases",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_regression_cases",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name", "id")

    def save(self, *args, **kwargs):
        if (
            self.workflow_id
            and self.workflow_version_id
            and self.workflow_version.workflow_id != self.workflow_id
        ):
            raise ValidationError(
                "Regression case version must belong to its workflow."
            )
        super().save(*args, **kwargs)


class RegressionCaseRevision(models.Model):
    case = models.ForeignKey(
        RegressionCase, on_delete=models.PROTECT, related_name="revisions"
    )
    version = models.PositiveIntegerField()
    snapshot = models.JSONField()
    change_reason = models.TextField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="regression_case_revisions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("case", "version"), name="uniq_regression_case_revision"
            )
        ]
        ordering = ("case_id", "version")

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Regression case revisions are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Regression case revisions are immutable.")


class ReleaseGate(models.Model):
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="release_gates",
    )
    workflow = models.ForeignKey(
        "workflow_builder.VisualWorkflow",
        on_delete=models.CASCADE,
        related_name="release_gates",
    )
    required_cases = models.ManyToManyField(
        RegressionCase, blank=True, related_name="release_gates"
    )
    minimum_pass_ratio = models.DecimalField(max_digits=5, decimal_places=4, default=1)
    block_unknown = models.BooleanField(default=True)
    enabled = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "workflow"),
                name="uniq_release_gate_workspace_workflow",
            )
        ]

    def save(self, *args, **kwargs):
        if self.workflow.user_id is None:
            raise ValidationError("Release gate workflow must have an owner.")
        super().save(*args, **kwargs)


class RegressionEvaluation(models.Model):
    STATUS = (
        ("pass", "Pass"),
        ("fail", "Fail"),
        ("unknown", "Unknown"),
        ("ignored", "Ignored"),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="regression_evaluations",
    )
    workflow = models.ForeignKey(
        "workflow_builder.VisualWorkflow",
        on_delete=models.CASCADE,
        related_name="regression_evaluations",
    )
    candidate_version = models.ForeignKey(
        "workflow_builder.WorkflowVersion",
        on_delete=models.PROTECT,
        related_name="regression_evaluations",
    )
    case = models.ForeignKey(
        RegressionCase, on_delete=models.PROTECT, related_name="evaluations"
    )
    case_version = models.PositiveIntegerField()
    snapshot_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=STATUS)
    failures = models.JSONField(default=list, blank=True)
    evidence = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="regression_evaluations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)


class ReleaseGateOverride(models.Model):
    """Append-only, expiring administrator override audit record."""

    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="release_gate_overrides",
    )
    workflow = models.ForeignKey(
        "workflow_builder.VisualWorkflow",
        on_delete=models.CASCADE,
        related_name="release_gate_overrides",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="release_gate_overrides",
    )
    reason = models.TextField()
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Release gate override audit records are immutable.")
        if self.workflow.user_id is None:
            raise ValidationError("Override workflow must have an owner.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Release gate override audit records are append-only.")


class PolicyTemplate(models.Model):
    """Workspace-scoped policy starter with constraints that clients cannot relax."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="policy_templates",
    )
    name = models.CharField(max_length=120)
    rules = models.JSONField(default=list)
    constraints = models.JSONField(default=dict)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_policy_templates",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "name"), name="uniq_policy_template_workspace_name"
            )
        ]
        ordering = ("name", "id")

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            old = type(self).objects.get(pk=self.pk)
            if any(
                getattr(old, field) != getattr(self, field)
                for field in (
                    "workspace_id",
                    "name",
                    "rules",
                    "constraints",
                    "created_by_id",
                )
            ):
                raise ValidationError(
                    "Policy templates are immutable; create a new template version."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Policy templates are immutable and cannot be deleted.")


class PolicyVersion(models.Model):
    """Immutable versioned workspace policy; only lifecycle metadata may change."""

    STATUS = (("draft", "Draft"), ("active", "Active"), ("retired", "Retired"))
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="policy_versions",
    )
    template = models.ForeignKey(
        PolicyTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="policy_versions",
    )
    version = models.PositiveIntegerField()
    rules = models.JSONField(default=list)
    constraints = models.JSONField(default=dict)
    inherited_constraints = models.JSONField(default=dict)
    status = models.CharField(max_length=12, choices=STATUS, default="draft")
    change_reason = models.TextField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_policy_versions",
    )
    tested_at = models.DateTimeField(null=True, blank=True)
    test_report = models.JSONField(default=dict, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_policy_versions",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "version"), name="uniq_policy_workspace_version"
            ),
            models.UniqueConstraint(
                fields=("workspace",),
                condition=models.Q(status="active"),
                name="uniq_active_policy_workspace",
            ),
        ]
        ordering = ("-version",)

    @property
    def policy_version(self):
        return f"{self.workspace_id}:{self.version}:{self.pk}"

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            old = type(self).objects.get(pk=self.pk)
            immutable = (
                "workspace_id",
                "template_id",
                "version",
                "rules",
                "constraints",
                "inherited_constraints",
                "change_reason",
                "created_by_id",
            )
            if any(getattr(old, field) != getattr(self, field) for field in immutable):
                raise ValidationError(
                    "Policy version content is immutable; create a new version."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Policy versions are retained as decision evidence.")


class PolicyEvaluation(models.Model):
    """Append-only evidence of a deterministic preflight or execution-time check."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="policy_evaluations",
    )
    workflow = models.ForeignKey(
        "workflow_builder.VisualWorkflow",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_evaluations",
    )
    run = models.ForeignKey(
        "workflow_builder.WorkflowExecution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_evaluations",
    )
    workflow_version = models.ForeignKey(
        "workflow_builder.WorkflowVersion",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_evaluations",
    )
    workflow_revision = models.PositiveIntegerField(null=True, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_evaluations",
    )
    policy_version = models.CharField(max_length=160)
    tool = models.CharField(max_length=160)
    provider = models.CharField(max_length=100)
    resource = models.CharField(max_length=512, blank=True)
    fields = models.JSONField(default=list)
    action = models.CharField(max_length=16)
    risk_level = models.CharField(max_length=16)
    decision = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        indexes = [
            models.Index(
                fields=("workspace", "created_at"), name="policy_eval_ws_time_idx"
            )
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Policy evaluation evidence is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Policy evaluation evidence is append-only.")


class WorkspaceFeatureFlag(models.Model):
    """Backend controlled feature state, scoped to an optional workspace allowlist."""

    key = models.CharField(max_length=80)
    rollout_stage = models.CharField(
        max_length=20,
        default="internal",
        choices=[
            ("internal", "Internal"),
            ("invite_only", "Invite only"),
            ("small_cohort", "Small cohort"),
            ("public", "Public"),
        ],
    )
    enabled = models.BooleanField(default=False)
    workspace_allowlist = models.JSONField(default=list, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    change_reason = models.CharField(max_length=500, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("key",), name="uniq_workspace_feature_flag_key"
            )
        ]


class ProductEvent(models.Model):
    """Minimal, deduplicated product event. Never stores prompts or document content."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="product_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    event_type = models.CharField(max_length=48)
    event_key = models.CharField(max_length=200)
    properties = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "event_key"),
                name="uniq_product_event_workspace_key",
            )
        ]
        indexes = [
            models.Index(
                fields=("workspace", "event_type", "occurred_at"),
                name="product_evt_ws_type_time",
            )
        ]
