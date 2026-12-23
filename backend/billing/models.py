import uuid

from django.db import models


class ImmutableUsageQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError("UsageLedger rows are immutable.")

    def delete(self):
        raise ValueError("UsageLedger rows are immutable.")

    def _raw_delete(self, using):
        raise ValueError("UsageLedger rows are immutable.")


class ImmutableUsageManager(models.Manager.from_queryset(ImmutableUsageQuerySet)):
    pass


class ImmutableUsageQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError("UsageLedger rows are immutable.")

    def delete(self):
        raise ValueError("UsageLedger rows are immutable.")

    def _raw_delete(self, using):
        raise ValueError("UsageLedger rows are immutable.")


class ImmutableUsageManager(models.Manager.from_queryset(ImmutableUsageQuerySet)):
    pass


class MonthlyUsage(models.Model):
    """Durable monthly message usage for a workspace."""

    workspace = models.ForeignKey(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="monthly_usage",
    )
    period = models.DateField(help_text="First day of the metered month")
    message_count = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["workspace", "period"],
                name="unique_workspace_usage_period",
            ),
        ]
        ordering = ["-period"]  # noqa: RUF012

    def __str__(self):
        return f"{self.workspace.name} - {self.period:%Y-%m}: {self.message_count}"


class Subscription(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.OneToOneField(
        "authentication.Workspace",
        on_delete=models.CASCADE,
        related_name="subscription",
    )
    stripe_subscription_id = models.CharField(
        max_length=255, blank=True, null=True, unique=True
    )
    status = models.CharField(
        max_length=50, default="inactive"
    )  # e.g. active, past_due, canceled
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    trial_end = models.DateTimeField(null=True, blank=True)
    grace_until = models.DateTimeField(null=True, blank=True)
    last_event_created = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Subscription for {self.workspace.name} - {self.status}"


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "authentication.Workspace", on_delete=models.CASCADE, related_name="invoices"
    )
    stripe_invoice_id = models.CharField(max_length=255, unique=True)
    amount_due = models.DecimalField(max_digits=10, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=50)  # paid, open, uncollectible
    currency = models.CharField(max_length=3, default="usd")
    last_event_created = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Invoice {self.stripe_invoice_id} - {self.status}"


class UsageCounter(models.Model):
    """Mutable atomic quota projection; UsageLedger remains the audit source."""

    workspace = models.ForeignKey("authentication.Workspace", on_delete=models.CASCADE, related_name="usage_counters")
    period = models.DateField()
    run_count = models.PositiveBigIntegerField(default=0)
    tool_invocations = models.PositiveBigIntegerField(default=0)
    ai_tokens = models.PositiveBigIntegerField(default=0)
    reserved_ai_tokens = models.PositiveBigIntegerField(default=0)
    storage_bytes = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "period"], name="unique_usage_counter_period")]


class WorkspaceQuota(models.Model):
    workspace = models.OneToOneField("authentication.Workspace", on_delete=models.CASCADE, related_name="quota_state")
    active_runs = models.PositiveIntegerField(default=0)
    storage_bytes = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class ActiveRunReservation(models.Model):
    workspace = models.ForeignKey("authentication.Workspace", on_delete=models.CASCADE, related_name="active_run_reservations")
    run_id = models.UUIDField()
    status = models.CharField(max_length=16, default="active")
    created_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "run_id"], name="unique_workspace_run_reservation")]


class UsageReservation(models.Model):
    workspace = models.ForeignKey("authentication.Workspace", on_delete=models.CASCADE, related_name="usage_reservations")
    reservation_key = models.CharField(max_length=255, unique=True)
    quantity = models.PositiveBigIntegerField()
    period = models.DateField()
    status = models.CharField(max_length=16, default="reserved")
    actual_quantity = models.PositiveBigIntegerField(null=True, blank=True)
    run_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)


class UsageLedger(models.Model):
    """Append-only, idempotent measured usage event."""

    UNITS = [(value, value.replace("_", " ").title()) for value in (
        "run", "tool_invocation", "ai_token", "storage_byte", "seat", "message", "replay", "comparison"
    )]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("authentication.Workspace", on_delete=models.PROTECT, related_name="usage_ledger")
    event_key = models.CharField(max_length=255)
    run_id = models.UUIDField(null=True, blank=True, db_index=True)
    step_id = models.CharField(max_length=255, blank=True)
    provider = models.CharField(max_length=100, blank=True)
    tool = models.CharField(max_length=160, blank=True)
    unit = models.CharField(max_length=32, choices=UNITS)
    quantity = models.PositiveBigIntegerField()
    measured = models.BooleanField(default=True)
    source = models.CharField(max_length=80)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    objects = ImmutableUsageManager()
    objects = ImmutableUsageManager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "event_key"], name="unique_usage_event_key")]
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValueError("UsageLedger rows are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("UsageLedger rows are immutable.")


class StripeEventReceipt(models.Model):
    """Auditable Stripe webhook receipt; never stores raw billing payloads."""

    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=160)
    stripe_created = models.PositiveBigIntegerField(default=0)
    payload_sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=20, default="received")
    attempts = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=80, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]
