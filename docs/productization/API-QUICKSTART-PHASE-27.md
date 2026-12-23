# Public API v1 quickstart

The Public API provides versioned access to selected workflows in one workspace. It does not execute a run in the HTTP request: run creation returns `202 Accepted` with a durable run ID, and status/events are fetched separately.

## 1. Prepare a sandbox workflow and key

1. Create a workspace and a workflow with the web app. Publish an immutable version. Keep its nodes limited to sandbox fixtures or read-only actions for this first integration.
2. As a workspace admin, create a developer key through the workspace-scoped endpoint. Grant only the capabilities needed, select only the workflow IDs required, and set an expiry. Copy the returned value once; it cannot be retrieved later. The legacy account-wide key endpoint returns `410 legacy_api_keys_retired`; its old stored values are deactivated and overwritten during migration.

```sh
curl -X POST "$MAOS_API_URL/api/auth/workspaces/$WORKSPACE_ID/developer-keys/" \
  -H "Authorization: Bearer $SESSION_JWT" -H 'Content-Type: application/json' \
  -d '{"name":"sandbox quickstart","scopes":["workflows:read","runs:write","runs:read"],"workflow_ids":["'"$WORKFLOW_ID"'"]}'
```

The management endpoints require the existing authenticated workspace-admin session. Use the returned `key` as `MAOS_API_KEY`; it is not included in subsequent list responses.
3. The API key is bound to its creator, workspace, listed workflow IDs, scopes, current membership role and expiry. A workspace membership change can remove a permission even when the key has that scope.

## 2. Install/run the lightweight Python client

The client uses only the Python standard library. From this repository checkout:

```sh
PYTHONPATH=sdk/python python - <<'PY'
import os
from maos_sdk import Client

client = Client(os.environ["MAOS_API_URL"], os.environ["MAOS_API_KEY"], timeout=10)
workflows = client.workflows(page=1, page_size=20)
workflow_id = workflows["data"][0]["id"]

# The fixture is synthetic. The workflow version must already be published.
accepted = client.trigger_run(
    workflow_id,
    {"fixture": "synthetic_invoice", "sandbox": True},
    idempotency_key="integration-demo-run-001",
)
print(accepted.id, accepted.status)  # normally queued; not completion
run = client.run(accepted.id)
events = client.events(accepted.id, after=0)
print(run["status"], events["last_sequence"])
PY
```

Set `MAOS_API_URL` to the deployed API origin (no `/api/v1` suffix) and `MAOS_API_KEY` through a local secret manager. Never commit the value or paste it into a fixture. On retry, reuse the same idempotency key only for the exact same workflow version and input. Reusing the key for a different request returns `409 idempotency_conflict`.

## 3. Lifecycle endpoints

OpenAPI JSON is served at `/api/schema/v1/`; interactive docs at `/api/docs/v1/`. The checked-in contract snapshot is `docs/productization/openapi-v1.yaml`.

- `GET /api/v1/workflows/` and `/workflows/{workflow_id}/versions/` list only the key’s allowlisted workflows.
- `POST /api/v1/runs/` requires `runs:write` plus `Idempotency-Key`; returns `202` and status/events URLs.
- `GET /api/v1/runs/{run_id}/` and `/events?after={sequence}` read persisted state. Events are ordered and dedupable by UUID/sequence; `snapshot_status` is authoritative.
- `GET /api/v1/approvals/` and `POST /approvals/{approval_id}/decide/` require reviewer role and key scopes. Decisions must carry `expected_revision` and `expected_digest` from the current approval. Self-approval, stale digest, expiry and high-risk explicit-confirmation rules still apply.
- `GET /api/v1/runs/{run_id}/artifacts/` and `/api/v1/artifacts/{artifact_id}/` return authorized metadata/checksums. Current Artifact storage does not provide a generic binary fetch API; responses set `content_available: false`.
- `POST /api/v1/runs/compare/` compares two authorized run manifests and labels proposals/effects using the product’s evidence semantics.

All list endpoints are paginated; `page_size` is bounded to 100. Per-key rate defaults to 60 requests/minute (configurable 1–600 at key creation/server policy). Client timeout defaults to 10 seconds and is bounded to 30 seconds. Errors use `{ "error": { "code": "...", "message": "..." } }`.

## 4. Webhooks

An admin creates a workspace endpoint for `run.status` and/or `approval.status`, stores the one-time `whsec_...` secret, and verifies the URL by returning the one-time challenge in a JSON response. Outbound URLs must use HTTPS and pass deployment egress allowlisting. Events contain only event ID/type/time, workspace ID and resource ID/status; fetch full details with an API key.

Headers are `X-Webhook-Id`, `X-Webhook-Timestamp` (Unix seconds), `X-Webhook-Event`, and `X-Webhook-Signature: v1=<hex HMAC-SHA256>`. The HMAC input is `timestamp + "." + raw_request_body`. Verify signature in constant time, reject timestamps outside a five-minute window, and persist/deduplicate the event ID before processing. Delivery attempts and next retry time are available from the authenticated delivery-log endpoint. Retries may duplicate delivery; consumers must be idempotent.

## Limits / known gaps

The Public API v1 cannot create or edit workflows, run arbitrary drafts, fetch binary artifacts, change integration credentials/policy, or bypass the existing approval path. The API key CRUD endpoints and webhook configuration require the existing authenticated workspace-admin session. A connector’s availability and write behavior remain subject to workspace tool policy and explicit approval. Do not use production write targets for a quickstart.
