"""Request-local billing attribution for measured provider usage."""

from contextvars import ContextVar
from contextlib import contextmanager

_workspace_id = ContextVar("billing_workspace_id", default=None)
_run_id = ContextVar("billing_run_id", default=None)


@contextmanager
def billing_scope(workspace_id=None, run_id=None):
    workspace_token = _workspace_id.set(str(workspace_id) if workspace_id else None)
    run_token = _run_id.set(str(run_id) if run_id else None)
    try:
        yield
    finally:
        _workspace_id.reset(workspace_token)
        _run_id.reset(run_token)


def current_billing_scope():
    return _workspace_id.get(), _run_id.get()
