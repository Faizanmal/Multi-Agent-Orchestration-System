import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class WorkspaceAPIKey(models.Model):
    """Hash-only developer credential restricted to one workspace and workflows."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="developer_api_keys",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="developer_api_keys",
    )
    name = models.CharField(max_length=120)
    key_prefix = models.CharField(max_length=32, unique=True, db_index=True)
    key_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField(default=list)
    workflow_ids = models.JSONField(default=list)
    rate_limit_per_minute = models.PositiveSmallIntegerField(default=60)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def active(self):
        from django.utils import timezone

        return self.revoked_at is None and (
            self.expires_at is None or self.expires_at > timezone.now()
        )

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            original = type(self).objects.get(pk=self.pk)
            if any(
                getattr(original, field) != getattr(self, field)
                for field in (
                    "workspace_id",
                    "created_by_id",
                    "key_prefix",
                    "key_hash",
                    "scopes",
                    "workflow_ids",
                )
            ):
                raise ValidationError(
                    "Developer key identity and permissions are immutable; rotate it instead."
                )
        super().save(*args, **kwargs)


class WebhookSubscription(models.Model):
    EVENT_TYPES = ("run.status", "approval.status")
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="developer_webhooks",
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    url = models.URLField(max_length=2048)
    events = models.JSONField(default=list)
    secret_ciphertext = models.TextField()
    verified_at = models.DateTimeField(null=True, blank=True)
    challenge_hash = models.CharField(max_length=64)
    challenge_expires_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)


class WebhookDelivery(models.Model):
    STATUS = (
        ("queued", "Queued"),
        ("delivered", "Delivered"),
        ("retrying", "Retrying"),
        ("failed", "Failed"),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subscription = models.ForeignKey(
        WebhookSubscription, on_delete=models.CASCADE, related_name="deliveries"
    )
    event_id = models.UUIDField()
    event_type = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=STATUS, default="queued")
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("subscription", "event_id"), name="uniq_public_webhook_event"
            )
        ]
        ordering = ("-created_at",)


class RunDispatchOutbox(models.Model):
    """Database-backed dispatch intent; Redis task delivery can be retried safely."""

    run = models.OneToOneField(
        "workflow_builder.WorkflowExecution",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="public_api_dispatch",
    )
    attempts = models.PositiveIntegerField(default=0)
    last_dispatched_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
