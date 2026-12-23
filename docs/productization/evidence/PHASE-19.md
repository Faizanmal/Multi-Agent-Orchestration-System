# PHASE: 19 / Regression Cases and Release Gates

**STATUS:** PARTIAL

## BASELINE

- commit: current checkout `HEAD`; worktree contains extensive unrelated uncommitted work, so a clean commit baseline is unavailable.
- runtime: Python 3.13 / Django; Next.js 16, React 19, TypeScript.
- selected paths: `backend/orchestration_contracts/models.py`, `backend/orchestration_contracts/release_gates.py`, `backend/orchestration_contracts/regression_views.py`, `backend/orchestration_contracts/migrations/0005_regression_release_gates.py`, `backend/orchestration_contracts/replay_gateway.py`, `backend/workflow_builder/models.py`, `backend/workflow_builder/views.py`, `backend/workflow_builder/urls.py`, `frontend/src/components/workflows/WorkflowReleaseGatePanel.tsx`, `frontend/src/components/workflows/WorkflowDraftStudio.tsx`, `frontend/src/lib/api.ts`.
- assumptions: replay is an isolated, no-write candidate execution; missing fixture or telemetry is unknown evidence; only active workspace admins can edit gate policy or authorize an expiring override.

## CHANGES

- files:
  - `backend/orchestration_contracts/models.py`: typed RegressionCase inputs/assertions, fixtures and case versions; immutable case revision snapshots; per-workspace/workflow ReleaseGate; immutable evaluation records; expiring override audit records.
  - `backend/orchestration_contracts/release_gates.py`: deterministic assertions for must/must-not propose, effect allowlist, protected IDs, approval policy, JSON Schema, cost/latency; fail/unknown/pass matrix; replay evidence integrity; exact snapshot and case-version release decision.
  - `backend/orchestration_contracts/regression_views.py`: scoped APIs to promote a baseline run, version and update a test with required reason, inspect revisions, configure policy, run cases across immutable candidate versions, and authorize/view overrides.
  - `backend/orchestration_contracts/replay_gateway.py`: replay proposals carry `approval_required: true`; writes remain denied.
  - `backend/workflow_builder/views.py`: publish locks the workflow and active membership, checks `expected_revision`, validates exact draft evidence and gate policy, then publishes the exact evaluated immutable version or blocks with explainable failures.
  - `backend/workflow_builder/models.py`: immutable workflow version snapshots.
  - `backend/workflow_builder/urls.py`: registers regression case and release gate APIs.
  - `backend/orchestration_contracts/tests_release_gates.py`: stable/unsafe/unknown/cost assertion cases; publish blocks missing evidence; override visibility/use; stale draft, case edit, and role revocation checks.
  - `frontend/src/components/workflows/WorkflowReleaseGatePanel.tsx`: baseline promotion form, mandatory case selection, pass threshold, unknown policy, expiring override visibility/request, and evaluation matrix with failure and replay links.
  - `frontend/src/components/workflows/WorkflowDraftStudio.tsx`, `frontend/src/lib/api.ts`: editor integration and expected draft revision on publish.
- migrations: `backend/orchestration_contracts/migrations/0005_regression_release_gates.py`; backfills existing cases from their immutable workflow version and creator.
- API contracts: `/workflow-builder/api/regression-cases/`; `/workflow-builder/api/regression-cases/{id}/revisions/`; `/workflow-builder/api/release-gates/{workflow_id}/policy/`; `/workflow-builder/api/release-gates/{workflow_id}/evaluate/`; `/workflow-builder/api/release-gates/{workflow_id}/override/`; publish requires `expected_revision` and workspace context.
- UI routes: workflow editor Release Gate panel.
- flags: `ReleaseGate.enabled`; when enabled, missing cases/evidence block publishing.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m py_compile orchestration_contracts/models.py orchestration_contracts/release_gates.py orchestration_contracts/regression_views.py orchestration_contracts/replay_gateway.py orchestration_contracts/tests_release_gates.py workflow_builder/models.py workflow_builder/views.py workflow_builder/urls.py orchestration_contracts/migrations/0005_regression_release_gates.py` | pass | Python syntax checks passed. |
| Direct Python deterministic assertion harness | pass | Stable candidate passed; unsafe delete/protected-ID proposal failed; blocked replay and missing cost evidence returned unknown. Four checks passed. |
| `npx tsc --noEmit -p tsconfig.typecheck.json` | pass | Frontend typechecking completed after editor panel integration. |
| `manage.py test orchestration_contracts.tests_release_gates` via Django bootstrap excluding Daphne, scoped workflow URLs, and in-memory SQLite | pass | 9 tests passed: missing proof blocked, override audited and honored, stale draft blocked, case edit invalidated evidence, role revocation blocked, stable/unsafe/unknown/cost assertions. Migration 0005 applied successfully to the temporary test DB. |
| `manage.py test orchestration_contracts.tests_effect_diff orchestration_contracts.tests_provenance orchestration_contracts.tests_release_gates` via the same isolated bootstrap | pass | 18 tests passed. One stale Phase 18 golden expectation for an unknown provider was corrected from `added` to `unknown` before this successful run. |
| `manage.py makemigrations --check --dry-run --skip-checks orchestration_contracts workflow_builder` via Django bootstrap and scoped workflow URLs | pass | No changes detected for either app. |
| PostgreSQL-backed `manage.py test orchestration_contracts.tests_release_gates` | fail | Elevated connection reached PostgreSQL, but Django test DB setup failed while synchronizing an unmigrated app: deferred SQL referenced `authentication_customuser` before its migration-created table. The test suite then passed on isolated in-memory SQLite; PostgreSQL locking is still unverified. |
| Browser E2E: unsafe candidate, stable candidate, missing fixture, override and publish block | unverified | No browser session was exercised. |

- browser proof: none captured.
- test executed vs suggested: 18 API/service tests and migration-state checks ran on in-memory SQLite; TypeScript and Python syntax checks passed. PostgreSQL transaction-lock behavior and visual E2E remain unverified.

## SECURITY

- authz/tenant tests: API scoping checks workspace memberships; gate cases are constrained to the same workflow/workspace; publish locks and rechecks the caller membership; overrides require an active admin membership both when granted and when used. Database-backed checks were added but could not execute.
- threat mitigations: exact draft snapshot hash and expected revision prevent stale green evidence; case edits increment the version and preserve immutable revision history; candidate workflow versions are immutable; replay uses deny-all write adapters; schema/effect checks are deterministic; unknown fixture, telemetry, runner, or evidence states fail closed by default; override requires admin, reason, expiry within 24 hours, and immutable audit visibility.
- remaining risks: no live PostgreSQL concurrency/race test ran. Override is reusable until expiry and can permit repeated publishes during that window. LLM output quality is not proven; no LLM grader is used. Cost caps return UNKNOWN where provider cost telemetry is missing.

## OPERATIONS

- deployment: deploy migration and backend before enabling gates; deploy frontend with the backend API. Start with selected low-risk workflows and an admin-reviewed case set.
- migration: apply `orchestration_contracts.0005_regression_release_gates`; verify RegressionCase workflow and creator backfill before enabling policy.
- rollback: disable ReleaseGate policy per workflow or revert the API/editor code. Do not delete immutable evaluation, case revision, or override audit records. Migration rollback drops gate/revision tables and added case fields; export evidence first if rollback is required.
- monitoring: track blocked publish counts/reasons, UNKNOWN rates, runner failures, expired/used overrides, stale draft conflicts, replay durations, and missing cost evidence.

## UNVERIFIED

- environmental restrictions: the configured PostgreSQL test DB was reachable only with elevation but failed setup due existing unmigrated-app deferred SQL order. Daphne import also blocks on a selector socketpair in this shell; targeted checks excluded Daphne. The global URL check imports missing `SpeechRecognition`, listed in requirements but absent from this Python install; package installation was blocked by sandbox DNS/network access.
- dependencies: migration 0005 applied in the isolated SQLite test DB; applying it to the configured PostgreSQL database, full frontend lint, and actual replay worker integration remain unverified.
- manual checks: verify a document workflow, mock CRM update, unsafe delete, missing fixture, and admin override in the browser; confirm a case edit or role revocation racing publish blocks until reevaluation/re-authorized access.
- explicit unknowns: configured database engine and lock semantics were not established; cost telemetry may be absent; output schema is checked against the replay run output envelope; override usage is visible as an audit grant but does not have a separate per-publish consumption row.

## NEXT

- next phase only if mandatory gate satisfied: not yet. Run the database-backed API/transaction tests and browser scenarios; confirm a high-risk failure never publishes and missing evidence cannot appear green before declaring PASS.
