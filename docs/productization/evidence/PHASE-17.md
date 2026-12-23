# PHASE: 17 / Sandbox Replay

**STATUS:** BLOCKED

## BASELINE

- commit: `5af492b0a8ba6d9b3df3c8a3ab511734dc298d65` (shared working tree includes prior phase work)
- runtime: Python 3.13 / Django 6.0.10, React/Next.js, test database SQLite. Celery broker/worker and production container were not available for deployment verification.
- selected paths: `backend/orchestration_contracts/models.py`, `backend/orchestration_contracts/replay_jobs.py`, `backend/orchestration_contracts/replay_gateway.py`, `backend/orchestration_contracts/replay_views.py`, `backend/orchestration_contracts/tasks.py`, `backend/orchestration_contracts/migrations/0004_replayjob.py`, `backend/orchestration_contracts/tests_replay_jobs.py`, `backend/agents/services/workflow_executor.py`, `backend/api_integrations/registry.py`, `backend/backend/settings.py`, `frontend/src/app/(dashboard)/runs/[runId]/page.tsx`, `frontend/src/lib/api.ts`, `docs/productization/adr/ADR-004-replay-capture.md`
- assumptions: replay forbids all live external reads as well as writes. Reads require a fixture; only local deterministic `calculate` runs without one. Model/agent nodes require a fixture. This is stricter than allowing live reads and avoids upstream drift.

## CHANGES

- files: added `ReplayJob` records with immutable source/candidate/input/settings/fixture identity, workspace idempotency, queued/running/final states, cancellation request, result manifest and SHA-256; each job creates an independent `WorkflowExecution` with mode `replay` and hash-chained lifecycle/step events.
- migration: `orchestration_contracts.0004_replayjob` adds the workspace-scoped job table and idempotency constraint. Existing baseline runs and workflow versions are referenced, never modified.
- API: `POST /workflow-builder/api/replays/` queues a job; `GET /workflow-builder/api/replays/{id}/` reads status; `POST .../{id}/cancel/` requests cancellation. Role and workspace membership are checked server-side. Idempotency-key reuse with changed request contents is rejected.
- gateway: replay-mode integration nodes route to `replay_gateway` before provider resolution. Writes become `proposed_effect` records in the replay output/manifest and never create/execute approved effects. Read tools require consented, unexpired fixtures whose tool is present in server configuration `REPLAY_FIXTURE_TOOL_ALLOWLIST`; client-supplied `allowlisted` is insufficient. Fixture values are scrubbed and encrypted at rest using the configured document Fernet key. MCP/plugin-like tool names follow the same deny/propose adapter. Agent/model nodes never call model services; they require a fixture.
- resource bounds: 1–120 second service timeout, Celery soft/hard limits 150/180 seconds, maximum 200 candidate nodes, max parallelism four, 4 MB input snapshot, 1 MB per fixture and 4 MB fixture aggregate, fixture TTL at most 24 hours. Celery workers are required for API-created jobs.
- UI: the run inspector can load candidate versions, configure bounded settings and fixture JSON with explicit consent, submit replay, poll/cancel jobs, and inspect the comparison-ready manifest/hash. It labels the forced-deny policy and completed-job proof: “NO EXTERNAL WRITES EXECUTED”.
- replay policy: no read-only live calls are enabled. Missing/expired/unapproved fixtures lead to `blocked`; no adapter falls back to live credentials. Approval status, roles, tool descriptions, and frontend state do not override replay mode.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m compileall -q orchestration_contracts agents/services workflow_builder` (from `backend/`) | PASS | Replay service, gateway, views, task, and executor compiled. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend/`) | PASS | Run inspector replay controls type checked. |
| `python -c "... call_command('makemigrations','orchestration_contracts','--check','--dry-run')"` (from `backend/`, Daphne omitted in-process) | PASS | `No changes detected in app 'orchestration_contracts'`. |
| Focused Django runner: `orchestration_contracts.tests_replay_jobs`, direct connected-account replay test, and `orchestration_contracts.tests_provenance` (in-memory SQLite, execution/replay-only URLConf) | PASS | 16 tests passed; suite covers proposed writes, no live registry calls, missing/expired fixtures, server allowlist enforcement, encrypted fixtures, input hash match, idempotency conflict, API authorization/cancel, timeout/crash, agent/MCP/plugin paths, approval denial, manifest hash and prior provenance tenant tests. The final expanded suite completed successfully. |
| Celery worker execution against configured broker / Cloud Run container isolation | BLOCKED | No broker/worker or deployment environment was available. |
| `git diff --check` | PASS | No whitespace errors; only existing LF/CRLF warnings. |

- browser proof: no browser walkthrough was available; TypeScript checking passed
- test executed vs suggested: adapter calls were spied in application-level tests; no live provider credentials were present in the isolated test database. Hard process kill and production container limits were not tested.

## SECURITY

- authz/tenant tests: replay create requires an editor/admin workspace membership and same-workspace source run/candidate version. Detail/cancel queries filter through authorized workspace IDs; foreign workspace access returns 404. Idempotency is unique by workspace.
- threat mitigations: mode is set server-side on the new execution; tool nodes check replay mode before built-ins or provider registry. The provider registry independently denies replay calls without an authorized ReplayJob. Agent nodes are fixture-only. Effect policy denies replay writes even when approval is present; connections are never resolved in the replay gateway. Fixtures require server allowlisting, explicit consent, fidelity label, bounded TTL/size, scrub, and encryption. Event and result manifest hashes support tamper detection, not truth claims.
- remaining risks: **mandatory acceptance gate BLOCKED.** The application-level write-deny behavior passed spies for integration, MCP/plugin-shaped nodes, agent nodes, timeout/crash, missing fixtures, and approval policy. However, the worker has no separate OS/container sandbox; CPU/memory/disk isolation is not established. Celery worker deployment and hard-kill recovery were not exercised. Other independently reachable APIs are outside ReplayJob and were not exhaustively instrumented under a production process. Do not claim complete infrastructure isolation or production proof.

## OPERATIONS

- deployment: apply `orchestration_contracts.0004_replayjob`; deploy the API, frontend, and Celery worker together. Keep `REPLAY_FIXTURE_TOOL_ALLOWLIST` empty until exact tools have been reviewed. Set `DOCUMENT_WORKFLOW_FERNET_KEYS` through the managed secret store before accepting fixture payloads; no fixtures are stored when absent. Route replay tasks to bounded workers.
- migration: additive and applied in the focused ephemeral SQLite test run. PostgreSQL/Cloud SQL locking and worker/database interaction were not tested.
- rollback: hide replay UI and disable `/replays/` routes; stop queueing new jobs. Let running jobs reach cancellation/timeout, retain job/run/event records and encryption keys through retention, and keep migration tables. Never convert replay runs to live mode.
- monitoring: alert on queued-job age, worker dispatch failures, timeout/cancel rate, fixture denial/expiry, manifest hash mismatch, unexpected `EffectIntent` creation for replay runs, and any provider adapter invocation carrying replay mode.

## UNVERIFIED

- environment: sandbox tests omit Daphne because it blocks startup in this Windows runtime and use SQLite/restricted URLConf; Redis is unavailable. Celery dispatch was mocked in tests, not connected to a worker.
- deployment: no process-level CPU/memory/disk isolation, worker kill recovery, production DB concurrency, Cloud Run service account separation, or network egress policy was proven.
- behavior: no live provider fixture capture is implemented; fixtures are caller-supplied only when the server allowlist and encryption keys are configured. Repeated samples are not implemented, so no statistical confidence is reported. Stochastic model paths block unless fixture-backed. The replay request is application-bounded; an in-flight local CPU operation is not preempted until it returns.
- audit: API-created queued jobs cancelled before worker start receive a final cancellation manifest when the worker observes the request; broker failure marks the job failed through an internal update, but does not currently produce a signed audit receipt.

## NEXT

- before PASS: run adversarial zero-write tests in a deployed staging worker with connected production-like credentials and spies at every adapter boundary; move execution into a disposable OS/container sandbox with hard resource and egress limits; test worker hard-kill/recovery and PostgreSQL race behavior; verify managed fixture-key rotation, retention and scrub policy. Keep live reads disabled until a separate explicit read-only policy is approved and tested.
