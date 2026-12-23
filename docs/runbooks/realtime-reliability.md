# Realtime run reliability runbook

## What is authoritative

`WorkflowExecution` and its immutable `RunEvent` rows are authoritative. Websocket frames carry only a run ID, event ID and sequence wakeup. A missing frame is recovered through the run inspector REST cursor; never infer completion from a socket frame alone.

## Diagnose a stale or stuck run

1. Open the run inspector and use **Refresh snapshot**. Confirm run status, last durable event sequence and event freshness.
2. Query `GET /health/operations/runs/` as an authorized Django staff operator. Compare observed run duration, queue wait, completion integrity, failure ratio and event freshness to the deployment's approved SLO. The endpoint reports measured samples and deliberately has no built-in target.
   - After collecting representative baseline data, set `RUN_STUCK_AFTER_SECONDS` to the approved operational threshold. The operations page then raises a visible alert with affected run links. The default is disabled (`0`) until an operator chooses a threshold.
3. If status is `queued`, inspect worker health and queue depth in the configured broker. This repository currently runs workflow execution synchronously; queue depth may not exist for that path.
4. If `running` has no new step event, inspect worker/process logs using `correlation_id` (the UUID run ID). Logs must not include prompts, outputs, credentials or customer identifiers.
5. Check the persisted step timeline, approval backlog and effect state. Never retry a step that can produce an external effect until its intent/receipt is reconciled and its idempotency contract is verified.
6. For failed provider calls, inspect error category and sanitized step evidence. The shared cache-backed breaker reports Groq state and protects calls through the Groq service and API integration provider registry. It opens immediately on 429 and observes a bounded `Retry-After`; do not loop retries manually. The dashboard reports integration category latency, not vendor/account detail.
7. After worker/browser restart or disconnect, reconnect and fetch the authoritative snapshot and all available events from the last cursor. If the server indicates cursor reset, treat the snapshot as authoritative and record the missing-history incident.

## Recovery and escalation

- Preserve run ID, workspace ID, timestamp window, last event sequence and sanitized error category in the incident ticket. Keep workspace IDs and run IDs in access-controlled logs only.
- A stale run may be cancelled through the authorized run endpoint. Before resubmission, confirm there is no pending/verified effect and use a new idempotency key only when the previous outcome is known.
- Escalate missing or invalid event integrity hashes, unexplained sequence regression, cross-workspace notification, repeated provider failures or lost effect receipts to platform security/on-call.
- Restore from the database backup and validate event hash chains before reopening writes if durable run history is corrupted.

## Known operational limits

- No vendor APM was added. Correlation and basic JSON-friendly log fields use the existing Django logging stack.
- The new run notification consumer and event append path are best-effort over Channels; REST/database recovery remains required.
- Agent tasks use eight deterministic workspace queue shards, Celery prefetch 1, and a configurable per-workspace pending cap. This reduces one tenant's ability to occupy every queue but is best-effort fairness, not strict weighted scheduling; workflows still execute synchronously.
- Stuck-run alerts appear in the staff operations dashboard when `RUN_STUCK_AFTER_SECONDS` is configured. Alerts are not delivered to an on-call system. Dashboard metrics are sampled from database records and require operators to define thresholds from real baselines.
- Provider call records exist only for APIs executed through the integration registry. Groq latency is recorded as sanitized structured logs and circuit state; it is not included in the persisted provider latency distribution.
- Operator metrics are capped to recent run samples and have no configured SLO threshold until representative deployment measurements are approved.
