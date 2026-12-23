"""Short-lived context for decrypting a credential only during authorized provider execution."""

from contextlib import contextmanager
from contextvars import ContextVar

_authorized_credentials = ContextVar("authorized_integration_credentials", default=None)


@contextmanager
def provide_authorized_credentials(
    integration,
    connection,
    run_workspace_id,
    tool_name,
    action,
    mode="live",
    estimated_cost=None,
    resource=None,
    fields=None,
    risk_level="low",
    run_id=None,
    actor=None,
):
    from .credential_store import authorized_credentials

    _, values = authorized_credentials(
        connection_id=connection.pk,
        run_workspace_id=run_workspace_id,
        tool_name=tool_name,
        action=action,
        mode=mode,
        estimated_cost=estimated_cost,
        resource=resource,
        fields=fields,
        risk_level=risk_level,
        run_id=run_id,
        actor=actor,
    )
    mapping = dict(_authorized_credentials.get() or {})
    mapping[str(integration.pk)] = values
    token = _authorized_credentials.set(mapping)
    try:
        yield
    finally:
        _authorized_credentials.reset(token)


def credentials_for(integration_id):
    mapping = _authorized_credentials.get() or {}
    return mapping.get(str(integration_id))
