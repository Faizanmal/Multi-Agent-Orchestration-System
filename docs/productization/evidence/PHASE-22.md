# PHASE: 22 / Realtime Reliability and Observability

**STATUS:** PARTIAL — mandatory acceptance gate: **BLOCKER** (remaining items listed below)

## BASELINE

- commit: current working tree, which includes prior Phase 08–21 changes; no isolated baseline commit.
- runtime: Windows, Python 3.13 / Django with in-memory SQLite for focused tests; Node/Vitest/TypeScript for frontend.
- selected paths: durable run events, run inspector/resume, websocket notifications, run duration/queue wait, and low-cardinality operator metrics.
- assumptions: persisted `WorkflowExecution` and immutable `RunEvent` are authoritative. Websocket notification is only a wakeup. No production services or external APIs were invoked.

## CHANGES

- files:
  - `backend/orchestration_contracts/run_events.py` — DB-serialized event sequence allocation and best-effort post-commit workspace/run-scoped Channels wakeups.
  - `backend/workflow_builder/views.py` — run started/step/final/cancel events; inspector returns event UUID, cursor reset state, authoritative status snapshot, duration, queue wait, freshness and correlation fields.
  - `backend/agents/consumers.py`, `backend/agents/routing.py` — authorized run websocket wakeup consumer; frames expose only event ID and sequence, with owner and workspace membership checks.
  - `backend/agents/observability_views.py`, `backend/backend/urls.py` — admin-only aggregate run metrics endpoint at `GET /health/operations/runs/`.
  - `backend/agents/services/provider_circuit.py`, `backend/agents/services/groq_service.py`, `backend/api_integrations/providers/base.py` — shared-cache circuit breaker, bounded rate-limit cooldown and sanitized provider timing/result records.
  - `backend/agents/task_scheduling.py`, `backend/agents/tasks.py`, `backend/agents/views.py`, `backend/agents/models.py`, `backend/agents/migrations/0006_durable_fair_dispatch.py`, `backend/backend/settings.py` — database-cursor round-robin task dispatch across workspaces, periodic Celery beat recovery of pending tasks, eight bounded shard queues, prefetch 1, row-serialized per-workspace pending cap. `agents.tasks` defers importing the optional execution stack until a worker executes a job.
  - `backend/entrypoint.sh`, `docker-compose.yml`, `docker-compose.prod.yml` — workers subscribe to the default queue and all eight workspace queues.
  - `backend/agents/tests_task_scheduling.py` — round-robin order and broker-failure durability regression tests.
  - `backend/agents/logging_middleware.py`, `backend/agents/middleware.py`, `backend/authentication/security_middleware.py`, `backend/backend/monitoring.py`, `backend/backend/api_versioning.py`, `backend/backend/settings.py` — scrub request/error logs, use bounded route/model metric labels, disable Sentry default PII capture.
  - `backend/agents/tests_provider_circuit.py`, `backend/agents/tests_logging_middleware.py`, `backend/agents/tests_run_websocket.py` — local breaker/rate-limit, log-scrubbing and in-memory ASGI contract tests.
  - `frontend/src/app/(dashboard)/settings/operations/page.tsx`, `frontend/src/lib/api.ts`, `frontend/src/lib/navigation.ts`, `frontend/src/components/layout/Sidebar.tsx` — admin-facing metrics dashboard.
  - `backend/orchestration_contracts/replay_jobs.py`, `backend/orchestration_contracts/views.py` — route all durable run-event writes through the serialized append helper.
  - `backend/agents/tests_observability.py` — admin-only and low-cardinality metric tests.
  - `backend/agents/tests_websocket_tenant_security.py` — static predicate regression for run notification authorization.
  - `backend/orchestration_contracts/tests_provenance.py` — cursor pagination, durable event ID, and run health regression.
  - `frontend/src/app/(dashboard)/runs/[runId]/page.tsx` — run-health card, cursor catch-up/dedup on refresh, and websocket-triggered authoritative REST refresh. Existing four-second polling remains a recovery fallback.
  - `docs/runbooks/realtime-reliability.md` — stale run diagnosis, recovery and current operational limits.
- migrations: `agents.0006_durable_fair_dispatch` creates workspace dispatch cursors and seeds the singleton turn counter. The immutable `RunEvent` table and UUID event primary keys already existed.
- API contracts: inspector now returns event `id` and a `health` object; admin-only run metrics endpoint exposes observed aggregates with `targets: null` until real baselines are reviewed.
- UI routes: run inspector shows status, run time, queue wait, event sequence/freshness and correlation ID.
- flags: none.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `node node_modules/vitest/vitest.mjs run src/components/chat/SafeMarkdown.test.tsx` (cwd `frontend/`) | PASS | 1 file, 2 tests. |
| `node node_modules/typescript/bin/tsc --noEmit` (cwd `frontend/`) | PASS | Operations dashboard and run inspector type-check. |
| Focused Django suite for `agents.tests_websocket_tenant_security`, `agents.tests_observability`, `agents.tests_provider_circuit`, `agents.tests_logging_middleware`, `agents.tests_run_websocket`, `orchestration_contracts.tests_provenance` (temporary in-memory SQLite settings; `daphne` removed from test app startup; operations/workflow-builder routes wired) | PASS | 23 tests ran in 23.277s; 2 ASGI communicator tests skipped on Windows because the sandbox blocks asyncio socketpair creation. All executed tests passed, including configured stuck-run alert proof; system checks clean. |
| Elevated local-only in-memory ASGI test: `RUN_WINDOWS_ASGI_TESTS=1` direct `unittest` run of `agents.tests_run_websocket` | PASS | 2 tests passed in 0.012s; authenticates the snapshot and wakeup message contract and rejects a foreign run. No Redis, network provider, or external service was called. |
| Direct `unittest` run of `agents.tests_provider_circuit` and `agents.tests_logging_middleware` after final retry/log-label changes | PASS | 8 tests in 0.011s. |
| `python -m py_compile backend/settings.py backend/monitoring.py backend/api_versioning.py agents/logging_middleware.py agents/middleware.py authentication/security_middleware.py agents/observability_views.py agents/services/provider_circuit.py agents/services/groq_service.py api_integrations/providers/base.py agents/tasks.py agents/task_scheduling.py agents/views.py orchestration_contracts/run_events.py orchestration_contracts/replay_jobs.py orchestration_contracts/views.py workflow_builder/views.py` (cwd `backend/`) | PASS | Changed backend modules compile. |
| `git diff --check` | PASS | No whitespace errors; existing line-ending conversion warnings only. |
| `python -m py_compile backend/agents/models.py backend/agents/tasks.py backend/agents/task_scheduling.py backend/agents/views.py backend/backend/settings.py backend/agents/migrations/0006_durable_fair_dispatch.py backend/agents/tests_task_scheduling.py` (cwd `backend/`) | PASS | New scheduler, migration, endpoint and regression test syntax compile. |
| Isolated Django test invocation with in-memory SQLite, temporary URLConf, Daphne omitted, `REDIS_URL=redis://127.0.0.1:6382/0`, and `DISABLE_AUTOMATION_SCHEDULER=1`: `agents.tests_task_scheduling` | PASS | 2 tests passed in 0.082s; applied migration `agents.0006_durable_fair_dispatch`; round-robin alternation and broker-failure leaves work PENDING. |
| `docker inspect` / `docker exec redis redis-cli -p 6379 ping`; Redis Channels send/receive round-trip using prefix `codex-phase22-redis-check` at `127.0.0.1:6382` | PASS | Corrected mapping is `127.0.0.1:6382 -> container:6379`; container is running, reuses named `redis-data` volume with AOF enabled and `unless-stopped` restart policy. Both `redis-cli` and `channels_redis` round-trip return successfully. The previous container remains stopped as `redis_backup_9c416e980062`; do not start it while the replacement uses the shared volume. |
| Standard `python manage.py test` / `python manage.py --version` on Windows | ENVIRONMENT LIMITATION | Daphne import blocks in its asyncio socketpair fallback in the sandbox. The isolated test invocation omits Daphne for that process only; ASGI websocket behavior is tested separately. |
| Browser disconnect/restart, worker kill, queue overload, provider failure, and production Channels replay exercise | NOT RUN | No browser or deployment-equivalent worker/broker environment was available in the focused test harness. |

- browser proof: none; no automated browser run was available.
- test executed vs suggested: backend cursor/authorization/metrics/circuit/log-scrubbing tests and frontend typecheck/safe Markdown tests executed. In-memory ASGI contract tests passed with local socketpair access, and a standalone Redis Channels send/receive round-trip passed. Full application event publishing through Redis-backed Channels and the full frontend suite remain unverified.

Exact isolated scheduler test command (cwd `backend/`):

```powershell
$env:REDIS_URL='redis://127.0.0.1:6382/0'; $env:DATABASE_URL='sqlite:///:memory:'; $env:DISABLE_AUTOMATION_SCHEDULER='1'; python -u -c "import sys,runpy,types; import backend.settings as s; s.INSTALLED_APPS=[app for app in s.INSTALLED_APPS if app!='daphne']; u=types.ModuleType('phase22_test_urls'); u.urlpatterns=[]; sys.modules['phase22_test_urls']=u; s.ROOT_URLCONF='phase22_test_urls'; sys.argv=['manage.py','test','agents.tests_task_scheduling','--verbosity','2','--noinput']; runpy.run_path('manage.py',run_name='__main__')"
```

### Measured baseline

- Local test evidence: 23 focused backend tests ran in 23.277 seconds with 2 ASGI tests skipped. Separate direct circuit/logging checks also passed after the added bounded-label test. These are test harness durations, not service SLOs.
- The operator endpoint computes actual recent database sample counts, medians, min/max for run duration, queue wait, active-run event age, billing webhook lag, provider integration category latency/error, approval backlog, security denials, completion integrity, failed ratio and retry ratio. Its tests validate synthetic fixtures; the sample is not representative of production.
- **No production-like latency, queue, completion-integrity or retry baseline is available.** Therefore no SLO target or alert threshold is set. Vendor-specific model latency and estimated/reconciled/charged cost breakdown remain unavailable.

## SECURITY

- authz/tenant tests: run socket connection requires authenticated user, a workspace membership, workflow ownership and run/workspace matching. Wakeup frames contain identifiers/cursors only, no event payload. The diagnostic endpoint requires Django staff/admin permission and reports aggregates without tenant identifiers.
- threat mitigations: durable event insertion completes before post-commit notification. Websocket loss does not lose the event; run inspector fetches from a sequence cursor and returns a full status snapshot. Event records retain existing immutable/hash-chained behavior and payload scrubbing. Frontend merges by sequence to deduplicate. Groq and integration-registry provider calls use shared-cache circuit breakers; 429 failures apply bounded `Retry-After`. Agent tasks persist in PENDING until a database-serialized round-robin dispatcher claims them; beat rescans pending work after broker interruptions. Workers subscribe to all configured queues. In-progress tasks are not automatically re-run after worker death because an external effect may already have occurred. Request/error middleware no longer logs headers, query/path values, exception contents, usernames or origin; Sentry default PII capture and request body capture are disabled.
- remaining risks:
  - **High / Realtime platform / BLOCK:** the in-memory ASGI contract tests pass with local socketpair access, but Redis-backed Channels delivery and real disconnect/restart behavior are not proven.
  - **High / Platform reliability / BLOCK:** breakers cover GroqService and API calls through the integration registry only; other model SDK paths may bypass them. Database dispatch interleaves tenants at claim time but is not strict weighted fairness: shard collisions, provider latency and worker concurrency can skew service. Workflow runs remain synchronous. Queue backpressure applies to agent tasks only. A configurable stuck-run alert appears in the staff dashboard (selected route: in-app only; threshold disabled until baseline approval). Pending tasks are recovered by beat, but in-progress worker-kill recovery remains manual pending effect idempotency; the new scheduler tests have not run in this environment.
  - **High / SRE / BLOCK:** no production-like baseline; targets and alerts cannot be safely set from a one-run SQLite fixture.
  - **Medium / App observability / BLOCK pending validation:** common request/error/audit diagnostic middleware and Prometheus labels are scrubbed/bounded, but every application/domain audit logger was not exhaustively reviewed. Complete a full PII/credential logging audit before general release.
  - **Medium / Cost attribution / BLOCK pending data model:** estimated, reconciled and charged cost series are not distinguished in this endpoint because reliable provider charge reconciliation is not exposed here.

## OPERATIONS

- deployment: deploy only to internal/staging first. Apply `agents.0006_durable_fair_dispatch`, deploy worker and beat roles together, and confirm worker queue subscriptions include `celery` and `agents_ws_0..7`. Local Redis now maps `127.0.0.1:6382` to container port 6379; preserve the `redis-data` volume. Confirm the Channels layer supports run notifications. Clients continue REST polling if socket notifications fail.
- migration: the new migration creates dispatch cursors and seeds the singleton cursor. Task claim writes are transactional; monitor cursor lock contention as volume grows.
- rollback: revert the run websocket route/client use and event helper integration while retaining run history. To roll back task dispatch, stop beat, drain shard queues, then restore prior admission logic; do not reset in-progress tasks automatically. Preserve cursor rows until shard work is drained. For Redis container rollback, stop the replacement first (the old stopped container shares the same volume), then restore configuration; never run both containers against `redis-data` concurrently.
- monitoring: staff may query `/health/operations/runs/`; use the run inspector plus [realtime reliability runbook](../../runbooks/realtime-reliability.md). Define SLOs only after gathering representative deployment samples and approving targets.

## UNVERIFIED

- end-to-end client convergence after offline reconnect/browser restart, worker restart/kill, and socket event loss under a live Channels/Redis service.
- run websocket behavior when the client has multiple workspaces and selected-workspace query state is absent or stale.
- durable event hash-chain continuity and sequence allocation races under deployment PostgreSQL and multiple workers.
- live Redis-backed provider breaker behavior through the Django application, weighted fairness guarantees, workflow queueing/backpressure, and in-progress worker-kill recovery. The standalone Channels Redis round-trip and task dispatcher database tests are verified on the corrected local environment.
- alert rule delivery for a stuck run and verified recovery path.
- high-cardinality/log scrubbing audit for every provider and audit logger beyond the tested request/error middleware and provider call records.
- representative measured baseline and agreed SLO target values.

## NEXT

- Do not claim the mandatory gate PASS. Run scheduler tests and committed ASGI tests in Linux CI and against deployment Channels/Redis; add worker-kill/provider-outage and queue-cap race tests; review all logging paths; and collect representative baseline samples before setting targets. The user selected in-app alerts and disabled thresholds pending baseline; no external alert destination or invented threshold is configured.
