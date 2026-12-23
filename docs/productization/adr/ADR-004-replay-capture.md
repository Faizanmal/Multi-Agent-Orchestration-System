# ADR-004: Replay capture

**Status:** Accepted

## Decision

Run inspection stores a scrubbed immutable `RunManifest` with a canonical integrity hash, workflow snapshot hash, input digest, output/error snapshot, cost/token evidence when present, artifact hashes, effect intents, version availability, and explicit dependency fidelity labels. `RunEvent` rows are append-only and linked by integrity hashes. The run inspector exposes a manifest, a replay preflight, and an exportable scrubbed evidence bundle.

Replay preparation lists each dependency as an exact, redacted, synthetic, missing, expired, unsupported live dependency, or unavailable. Incomplete inventories stay `incomplete`; they cannot be presented as ready for exact replay. Live provider responses are not captured unless a future explicit fixture allowlist, consent, and TTL mechanism is implemented. Execution mode `replay` uses sandbox/dry-run adapters only. Unsupported effect types fail closed with visible reasons. No fallback to live write tools. A provenance hash verifies captured bytes and does not prove an LLM output is true.

Current limitation: policy, prompt/template, and tool registry versions are explicitly `unavailable` where the execution path does not record them, and the dependency inventory is marked incomplete. This prevents the current implementation from claiming deterministic replay.

Replay jobs use an independent `ReplayJob` and replay-mode `WorkflowExecution`. The replay gateway intercepts integration nodes before provider lookup; write calls become proposed effects and reads require an encrypted, unexpired fixture accepted by the server-side `REPLAY_FIXTURE_TOOL_ALLOWLIST`. Live read calls are disabled in replay. Agent/model nodes require an allowlisted model fixture. Jobs have idempotency, a maximum 120-second deadline, a 200-node cap, bounded parallelism, bounded fixture/input sizes, cancellation polling, and a comparison manifest. The API queues jobs to Celery; a worker must be deployed for execution.

The replay worker still runs inside the application container/process; these limits are application-level bounds, not OS-level CPU/memory or filesystem isolation. Until a disposable sandbox is deployed and verified, replay must not be described as fully isolated.

## Rollback

Disable the manifest/replay-preflight/evidence API routes and hide inspector controls. Existing manifests remain immutable and may be exported for audit; retain them through the configured run retention period. Do not remove the migration or hash fields while manifests/events still exist.
