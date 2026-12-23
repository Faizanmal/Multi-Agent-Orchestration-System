# PHASE: 09 / Run Inspector

**STATUS: PARTIAL — inspector and recovery surfaces are implemented, but mandatory E2E and durable worker coverage remain unverified.**

## BASELINE

- commit: not captured.
- runtime: Windows, Python 3.13, Node dependencies present; backend `.venv` available.
- selected paths: `backend/workflow_builder/`, `backend/agents/services/workflow_executor.py`, `backend/orchestration_contracts/models.py`, `frontend/src/app/(dashboard)/runs/`, `frontend/src/lib/runs-adapter.ts`, `frontend/src/lib/api.ts`.
- assumptions: existing owner-scoped workflows define current run tenancy. Satellite run events/attempts require a workspace membership; the run model has no workspace FK.

## CHANGES

- files: added run inspector API for sanitized detail/trace, paged timeline and event replay, approval/effect/artifact references, stop reason/next action, and risk/error status. Execution now writes ordered durable `RunEvent` and `StepAttempt` rows for users with a workspace membership. Executor cancellation checks between node batches. Runs list filters status/risk/approval and refreshes periodically; detail screen reconciles duplicate events by sequence, polls on visibility/reconnect, pages timeline by 100, and offers cancellation, workflow clone, sanitized trace, approval view, and comparison link. Step retry is visibly disabled with the idempotency limitation.
- migrations: `backend/workflow_builder/migrations/0005_run_inspector_metadata.py` adds risk, error category, stop reason, approved/executed action manifests, and waiting-approval/stalled status values.
- API contracts: `GET /workflow-builder/api/executions/{id}/inspector/?after=&timeline_offset=&page_size=`; `GET .../{id}/trace/`; `POST .../{id}/cancel/`; `POST .../{id}/clone_workflow/`. All detail operations use the owner-filtered execution queryset.
- UI routes: `/runs` list; `/runs/[runId]` inspector page.
- flags: none.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `backend/.venv/Scripts/python.exe -m compileall -q workflow_builder orchestration_contracts agents/services/workflow_executor.py` (from `backend`) | PASS | Python syntax compilation exit code 0. |
| `frontend/node_modules/.bin/tsc.cmd --noEmit` (from `frontend`) | PASS | Prior generic inference issue in `SideDrawer.keyboard.test.tsx` is fixed; full frontend TypeScript check exits 0. |
| `node node_modules/eslint/bin/eslint.js -- "src/app/(dashboard)/runs/page.tsx" "src/app/(dashboard)/runs/[runId]/page.tsx" src/lib/runs-adapter.ts src/lib/api.ts` (from `frontend`) | PASS | Exit code 0. |
| Django tests for `workflow_builder.tests_execution_filters`, `workflow_builder.tests_validation`, and approval routes with in-memory CI settings omitting only Daphne | PASS | Combined run: 21 tests passed. This includes owner-scoped run filtering, workflow schema validation, and durable approval pause/resume integration. Standard Django setup hangs while Daphne initializes asyncio socketpair on Windows. |
| `makemigrations orchestration_contracts workflow_builder --check --dry-run --skip-checks` with Daphne omitted from transient setup | PASS | No migration drift detected. |

- browser proof: not run; no E2E harness/server was started.
- test executed vs suggested: Python compilation, ESLint, TypeScript, 21 related backend tests, and migration drift check executed. Browser E2E success/provider failure/approval pause/cancellation/recovery and mid-run refresh scenarios remain unverified.

## SECURITY

- authz/tenant tests: list/detail/trace inherit `workflow__user=request.user`; foreign IDs return 404. Added API tests for foreign run detail/trace and secret/email redaction. Cancel and clone reject the viewer role. Tests could not be executed in this environment.
- threat mitigations: serializer recursively redacts secret-like keys, emails, and bearer tokens; trace uses that serializer; UI renders data as escaped text and caps in-memory event history at 500 while fetching by monotonic sequence. Events are sorted and deduplicated. Cancellation is cooperative between executor batches.
- remaining risks: event/attempt persistence selects the user's first workspace membership because workflows do not identify a workspace; users without membership retain the legacy output log but do not get satellite event rows. Cancel cannot interrupt a node/tool call already in progress. No idempotent single-step retry worker exists. Approval pause and stalled status are represented and inspected but this execution route does not transition into approval/stalled states. Provider/model/token/cost provenance is only shown when present in engine event payloads; the current executor does not reliably emit it. Secret reveal is not provided.

## OPERATIONS

- deployment: deploy backend and frontend together after migration verification; verify Channels/database settings and workspace memberships in staging.
- migration: apply `python manage.py migrate`; migration 0005 is additive.
- rollback: roll back code first; reverse migration 0005 only after checking the new status/metadata columns are unused. Back up database first.
- monitoring: track run detail 404/403s, event sequence gaps, event callback persistence errors, cancellation outcomes, and runs with no workspace-backed events.

## UNVERIFIED

- environmental restrictions: normal Django setup stalls in Daphne's Windows asyncio socketpair import. Relevant backend tests and migration check passed with Daphne omitted from transient local settings.
- dependencies: test runner/backend database initialization needs diagnosis in a responsive CI environment.
- manual checks: cross-tenant export/artifact check; sensitive trace inspection; live list/detail polling; reconnect replay; cancellation during slow provider calls; approval pause; transient/policy failures; thousands-of-event performance; workspace assignment semantics; migration forward/reverse.

## NEXT

Do not mark PASS until backend tests and the requested E2E scenarios pass. Complete workspace-to-run association, approval/stalled transitions, provider/cost telemetry, and an idempotency-aware step retry worker before enabling those recovery states as actionable controls.
