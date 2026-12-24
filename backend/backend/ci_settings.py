"""Fast, isolated settings for automated checks."""

from django.apps import apps
from django.db.models.signals import post_migrate

from .settings import *


def _seed_test_audit_chain_head(sender, **kwargs):
    # The isolated CI profile disables legacy migrations; preserve the same
    # singleton invariant that authentication.0007 seeds in deployed databases.
    head = apps.get_model("authentication", "AuditChainHead")
    head.objects.get_or_create(pk=1)


post_migrate.connect(
    _seed_test_audit_chain_head, dispatch_uid="ci_seed_audit_chain_head"
)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels.layers.InMemoryChannelLayer",
    }
}

# Automated tests use Django's test client over HTTP; disable SSL redirect
SECURE_SSL_REDIRECT = False

# Several legacy apps predate a consistent migration history. Checks create
# their current model state directly while production continues to use the
# checked-in migrations.
MIGRATION_MODULES = {
    app_label: None
    for app_label in (
        "agents",
        "Mcp_Integration",
        "models",
        "Multi_agents_cordination",
        "Multi_model_Intelligence",
        "real_time_performance",
        "use_case",
        "authentication",
        "api_integrations",
        "reporting",
        "notifications",
        "data_pipelines",
        "agent_learning",
        "plugin_system",
        "webhooks",
        "analytics",
        "workflow_builder",
        "integrations",
        "feedback",
        "billing",
        "orchestration_contracts",
        "public_api",
    )
}
