"""Integration provider registry and tool router."""

import hashlib
import uuid
from typing import Any

from .models import APIIntegration
from .providers import (
    AirtableProvider,
    AnthropicProvider,
    DiscordProvider,
    DropboxProvider,
    GitHubProvider,
    GmailProvider,
    GoogleCalendarProvider,
    GoogleDriveProvider,
    HubSpotProvider,
    InstagramProvider,
    IntegrationProvider,
    JiraProvider,
    LinearProvider,
    MicrosoftTeamsProvider,
    NotionProvider,
    OneDriveProvider,
    OpenAIProvider,
    OutlookProvider,
    S3Provider,
    ShopifyProvider,
    SlackProvider,
    StripeProvider,
    SupabaseProvider,
    TelegramProvider,
    TrelloProvider,
    TwilioProvider,
    WebhookProvider,
    WhatsAppProvider,
)

ALL_PROVIDERS: list[type[IntegrationProvider]] = [
    GmailProvider,
    SlackProvider,
    GitHubProvider,
    OpenAIProvider,
    AnthropicProvider,
    NotionProvider,
    JiraProvider,
    DiscordProvider,
    S3Provider,
    TelegramProvider,
    TrelloProvider,
    LinearProvider,
    HubSpotProvider,
    TwilioProvider,
    AirtableProvider,
    GoogleCalendarProvider,
    WebhookProvider,
    WhatsAppProvider,
    InstagramProvider,
    GoogleDriveProvider,
    DropboxProvider,
    OutlookProvider,
    MicrosoftTeamsProvider,
    OneDriveProvider,
    StripeProvider,
    SupabaseProvider,
    ShopifyProvider,
]

# These provider SDKs still use requests with customer-controlled hostnames;
# validation followed by a second DNS lookup is insufficient against rebinding.
UNPINNED_CUSTOM_HOST_PROVIDERS = frozenset({"jira", "shopify", "supabase"})


def _valid_tool_arguments(definition: dict[str, Any], params: dict[str, Any]) -> bool:
    """Apply a server-owned per-provider argument shape before adapter dispatch."""
    import json

    if not isinstance(params, dict) or len(params) > 32:
        return False
    schema = definition.get("parameters") or {}
    if not isinstance(schema, dict) or set(params) - set(schema):
        return False
    required = {
        name
        for name, hint in schema.items()
        if not any(marker in str(hint).lower() for marker in ("optional", "default"))
    }
    if required - set(params):
        return False
    try:
        if len(json.dumps(params, ensure_ascii=False, default=str).encode()) > 64_000:
            return False
    except (TypeError, ValueError):
        return False
    for name, value in params.items():
        type_hint = str(schema[name]).lower()
        if "int" in type_hint and (
            not isinstance(value, int) or isinstance(value, bool)
        ):
            return False
        if "string" in type_hint and not isinstance(value, str):
            return False
        if "object" in type_hint and not isinstance(value, dict):
            return False
        if "array" in type_hint and not isinstance(value, list):
            return False
        if isinstance(value, str) and (len(value) > 10_000 or "\x00" in value):
            return False
        if name.lower() in {"path", "file_path", "directory"} and isinstance(
            value, str
        ):
            normalized = value.replace("\\", "/")
            if any(part == ".." for part in normalized.split("/")):
                return False
    return True


class IntegrationToolRegistry:
    """Resolve integrations to providers and execute tools for agents."""

    @classmethod
    def get_provider(
        cls, integration: APIIntegration
    ) -> type[IntegrationProvider] | None:
        for provider in ALL_PROVIDERS:
            if provider.detect(integration):
                return provider
        return None

    @classmethod
    def get_provider_key(cls, integration: APIIntegration) -> str | None:
        provider = cls.get_provider(integration)
        return provider.provider_key if provider else None

    @classmethod
    def list_integrations(cls, user=None) -> list[APIIntegration]:
        if not user or not getattr(user, "is_authenticated", False):
            return []
        qs = APIIntegration.objects.filter(status="active")
        qs = qs.filter(created_by=user)
        return list(qs)

    @classmethod
    def all_tool_definitions(cls, user=None) -> list[dict[str, Any]]:
        tools = []
        if not user or not getattr(user, "is_authenticated", False):
            return tools
        for integration in APIIntegration.objects.filter(created_by=user):
            provider = cls.get_provider(integration)
            if not provider:
                continue
            for tool in provider.tool_definitions():
                tools.append(
                    {
                        **tool,
                        "integration_id": str(integration.id),
                        "integration_name": integration.name,
                        "provider": provider.provider_key,
                    }
                )
        return tools

    @classmethod
    def tools_prompt(cls, user=None) -> str:
        lines = []
        for tool in cls.all_tool_definitions(user):
            params = tool.get("parameters", {})
            param_str = (
                ", ".join(f"{k}: {v}" for k, v in params.items()) if params else "none"
            )
            lines.append(
                f"  {tool['name']}({param_str}) — {tool['description']} [{tool['integration_name']}]"
            )
        return "\n".join(lines) if lines else "  (no integrations connected)"

    @classmethod
    def execute(
        cls,
        tool_name: str,
        params: dict[str, Any],
        user=None,
        run_id=None,
        node_id: str = "",
        workspace_id=None,
        mode="live",
        estimated_cost=None,
    ) -> dict[str, Any]:
        """Execute a namespaced tool against the matching connected integration."""
        aliases = {"read_gmail": "gmail.read_inbox"}
        tool_name = aliases.get(tool_name, tool_name)

        provider_key = tool_name.split(".")[0] if "." in tool_name else None
        if not provider_key:
            return {
                "status": "error",
                "message": "Invalid or unavailable integration tool.",
            }

        # Resolve the run's immutable workspace (or a single explicitly scoped workspace).
        from authentication.models import WorkspaceMembership

        if run_id:
            from workflow_builder.models import WorkflowExecution

            run = WorkflowExecution.objects.filter(
                pk=run_id, workflow__user=user
            ).first()
            if (
                not run
                or not run.workspace_id
                or (workspace_id and str(run.workspace_id) != str(workspace_id))
            ):
                return {
                    "status": "error",
                    "message": "Workflow run has no authorized workspace.",
                }
            workspace_id = run.workspace_id
            mode = run.execution_mode
            if mode != "live":
                if mode == "replay":
                    from orchestration_contracts.replay_gateway import (
                        replay_tool_result_for_run,
                    )

                    return replay_tool_result_for_run(run, tool_name, params, node_id)
                return {
                    "status": "error",
                    "message": "Connected provider tools are disabled outside live execution.",
                }
        elif workspace_id:
            if not WorkspaceMembership.objects.filter(
                user=user, workspace_id=workspace_id, role__in=("admin", "member")
            ).exists():
                return {"status": "error", "message": "Workspace is unavailable."}
        else:
            workspaces = list(
                WorkspaceMembership.objects.filter(
                    user=user, role__in=("admin", "member")
                ).values_list("workspace_id", flat=True)[:2]
            )
            if len(workspaces) != 1:
                return {
                    "status": "error",
                    "message": "Select one workspace before using an integration.",
                }
            workspace_id = workspaces[0]

        # Support compound keys like google_drive / microsoft_teams
        for integration in cls.list_integrations(user):
            provider = cls.get_provider(integration)
            if not provider:
                continue
            if tool_name.startswith(provider.provider_key + "."):
                if provider.provider_key in UNPINNED_CUSTOM_HOST_PROVIDERS:
                    return {
                        "status": "error",
                        "message": "This provider is disabled until its adapter uses pinned egress.",
                    }
                definitions = {
                    item.get("name"): item for item in provider.tool_definitions()
                }
                if tool_name not in definitions:
                    return {
                        "status": "error",
                        "message": "Tool is not available on this provider.",
                    }
                if not _valid_tool_arguments(definitions[tool_name], params):
                    return {
                        "status": "error",
                        "message": "Tool arguments do not match the server schema.",
                    }
                from .models import IntegrationConnection

                connections = [
                    row
                    for row in IntegrationConnection.objects.filter(
                        integration=integration, workspace_id=workspace_id
                    )
                    if tool_name in row.allowed_tools
                ]
                if len(connections) != 1:
                    return {
                        "status": "error",
                        "message": "An unambiguous workspace connection with this tool permission is required.",
                    }
                connection = connections[0]
                if not cls._read_only(tool_name):
                    if not run_id:
                        return {
                            "status": "error",
                            "message": "Write-capable integration tools require a durable workflow run and approval.",
                        }
                    if (
                        connection.status != "active"
                        or connection.revoked_at is not None
                        or f"{provider.provider_key}.write" not in connection.scopes
                    ):
                        return {
                            "status": "error",
                            "message": "Connection does not authorize this write action.",
                        }
                    from orchestration_contracts.effects import propose_effect

                    return propose_effect(
                        run=run,
                        integration=integration,
                        tool_name=tool_name,
                        params=params,
                        requester=user,
                        node_id=node_id,
                    )
                from .credential_context import provide_authorized_credentials

                try:
                    from billing.usage import QuotaExceeded, admit_usage

                    event_key = (
                        f"tool:{hashlib.sha256(f'{run_id}:{node_id}:{tool_name}'.encode()).hexdigest()}"
                        if run_id and node_id
                        else f"tool:{uuid.uuid4()}"
                    )
                    try:
                        admit_usage(
                            workspace_id,
                            "tool_invocations",
                            event_key=event_key,
                            run_id=run_id,
                            step_id=node_id or "",
                            provider=provider.provider_key,
                            tool=tool_name,
                            source="integration_registry",
                        )
                    except QuotaExceeded as exc:
                        return {
                            "status": "quota_exceeded",
                            "message": str(exc),
                            "metric": exc.metric,
                        }

                    with provide_authorized_credentials(
                        integration,
                        connection,
                        workspace_id,
                        tool_name,
                        "read",
                        mode,
                        estimated_cost,
                        resource=params.get(
                            "target", params.get("id", params.get("record_id"))
                        ),
                        fields=[
                            key
                            for key in params
                            if key
                            not in {
                                "target",
                                "id",
                                "record_id",
                                "estimated_cost",
                                "region",
                            }
                        ],
                        run_id=run_id,
                        actor=user,
                    ):
                        return provider.timed_execute(integration, tool_name, params)
                except PermissionError:
                    return {
                        "status": "error",
                        "message": "Connection policy denied this tool invocation.",
                    }

        return {
            "status": "error",
            "message": "No authorized connection is available for this tool.",
        }

    @staticmethod
    def _read_only(tool_name: str) -> bool:
        from orchestration_contracts.effects import tool_is_read_only

        return tool_is_read_only(tool_name)

    @classmethod
    def test_integration(
        cls, integration: APIIntegration, user=None, workspace_id=None
    ) -> dict[str, Any]:
        provider = cls.get_provider(integration)
        if not provider or not user or integration.created_by_id != user.pk:
            return {"status": "error", "message": "Connection test is unavailable."}
        if provider.provider_key in UNPINNED_CUSTOM_HOST_PROVIDERS:
            return {
                "status": "error",
                "message": "This provider is disabled until its adapter uses pinned egress.",
            }
        from authentication.models import WorkspaceMembership

        from .credential_context import provide_authorized_credentials
        from .models import IntegrationConnection

        if workspace_id is None:
            workspaces = list(
                WorkspaceMembership.objects.filter(
                    user=user, role__in=("admin", "member")
                ).values_list("workspace_id", flat=True)[:2]
            )
            if len(workspaces) != 1:
                return {
                    "status": "error",
                    "message": "Select one workspace before testing this integration.",
                }
            workspace_id = workspaces[0]
        connection = IntegrationConnection.objects.filter(
            integration=integration, workspace_id=workspace_id
        ).first()
        if not connection:
            return {
                "status": "error",
                "message": "Workspace connection is unavailable.",
            }
        from orchestration_contracts.effects import tool_is_read_only

        tool_name = next(
            (
                item.get("name")
                for item in provider.tool_definitions()
                if tool_is_read_only(item.get("name", ""))
                and item.get("name") in connection.allowed_tools
            ),
            None,
        )
        if not tool_name:
            return {
                "status": "error",
                "message": "No permitted read action is available for testing.",
            }
        try:
            with provide_authorized_credentials(
                integration, connection, workspace_id, tool_name, "read"
            ):
                result = provider.test_connection(integration)
            return {
                "status": "success" if result.get("status") == "success" else "error",
                "message": (
                    "Connection test succeeded."
                    if result.get("status") == "success"
                    else "Connection test failed."
                ),
            }
        except PermissionError:
            return {"status": "error", "message": "Connection policy denied the test."}

    @classmethod
    def detect_intent(cls, content: str) -> str | None:
        """Map user message to likely provider key."""
        c = content.lower()
        if (
            any(w in c for w in ("email", "gmail", "inbox", "mail"))
            and "outlook" not in c
        ):
            return "gmail"
        if "outlook" in c:
            return "outlook"
        if "google drive" in c or ("drive" in c and "onedrive" not in c):
            return "google_drive"
        if "dropbox" in c:
            return "dropbox"
        if "onedrive" in c or "one drive" in c:
            return "onedrive"
        if "teams" in c and ("microsoft" in c or "ms " in c or "channel" in c):
            return "microsoft_teams"
        if "telegram" in c:
            return "telegram"
        if "whatsapp" in c or "wa message" in c:
            return "whatsapp"
        if "instagram" in c or "insta" in c:
            return "instagram"
        if "shopify" in c or "store order" in c:
            return "shopify"
        if "supabase" in c or "postgres" in c:
            return "supabase"
        if "stripe" in c or "invoice" in c or "subscription" in c:
            return "stripe"
        if "slack" in c:
            return "slack"
        if "discord" in c:
            return "discord"
        if "twilio" in c or "sms" in c:
            return "twilio"
        if "trello" in c:
            return "trello"
        if "linear" in c:
            return "linear"
        if "jira" in c:
            return "jira"
        if "hubspot" in c or "crm" in c:
            return "hubspot"
        if "airtable" in c:
            return "airtable"
        if "calendar" in c or "schedule" in c or "meeting" in c:
            return "calendar"
        if "webhook" in c:
            return "webhook"
        if "github" in c or "repository" in c or "repo" in c:
            return "github"
        if "openai" in c or "gpt" in c:
            return "openai"
        if "claude" in c or "anthropic" in c:
            return "anthropic"
        if "notion" in c:
            return "notion"
        if "s3" in c or "bucket" in c:
            return "s3"
        return None
