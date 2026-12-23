# PHASE: 08 / Workflow Builder

**STATUS: PARTIAL — implementation substantially delivered; mandatory gate awaits full backend and browser E2E evidence.**

## BASELINE

- commit: not captured.
- runtime: Windows, Python 3.13, Node frontend dependencies present; `backend/.venv` is available.
- selected paths: `backend/workflow_builder/`, `backend/agents/services/workflow_executor.py`, `frontend/src/components/workflows/WorkflowDraftStudio.tsx`, `frontend/src/lib/api.ts`, `frontend/src/components/project/ProjectOverview.tsx`.
- assumptions: the existing `VisualWorkflowExecutor` remains execution authority. Only its supported node types are enabled; requested node categories without engine implementations remain disabled.

## CHANGES

- files: owner-scoped create/import/clone/edit workflow UI; drag graph and keyboard node list/inspector; autosave, revision conflict, undo/redo, validation, preview, publish, version history/reopen/branch, and published-version run controls. Inspector includes prompt/model metadata, retry/timeout, mappings/schema, tool refs, and risk. Backend validates executor node types, handles, cycles, schemas, credentials/tool availability, and estimated cost budget. Preview blocks integrations. Runs use and record an immutable selected `WorkflowVersion`.
- migrations: `backend/workflow_builder/migrations/0004_workflow_publication_revision.py` adds draft revision, pinned published version, execution version FK, and `schema_version` for versioned snapshots.
- API contracts: `POST /workflow-builder/api/workflows/{id}/validate|publish|preview/`; update requires `expected_revision` and locks the row, returning 409 on stale edits. Execute requires a published version or an owned immutable `version_id`.
- UI routes: project workflow area now mounts `WorkflowDraftStudio` in place of the local-only prototype.
- flags: none.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `backend/.venv/Scripts/python.exe -m compileall -q backend/workflow_builder backend/agents/services/workflow_executor.py` | PASS | Syntax compilation exit code 0. |
| Direct validator smoke using `backend/.venv/Scripts/python.exe -c ...` | PASS | Confirmed output schema and cost budget errors. |
| `frontend/node_modules/.bin/tsc.cmd --noEmit` (from `frontend`) | PASS | Cleared the prior empty-array generic inference error in `SideDrawer.keyboard.test.tsx`; full frontend typecheck now exits 0. |
| `frontend/node_modules/.bin/eslint.cmd src/components/workflows/WorkflowDraftStudio.tsx src/lib/api.ts src/components/project/ProjectOverview.tsx` | PASS | Exit 0; builder reports React hook warnings that should be cleaned up. |
| Django tests for `workflow_builder.tests_validation` and `workflow_builder.tests_execution_filters` with in-memory CI settings omitting only Daphne | PASS | Run together with approval tests: 21 tests passed, including a durable workflow pause/resume integration scenario. Standard startup hangs in Daphne's Windows asyncio socketpair import; transient settings workaround did not modify project configuration. |
| `makemigrations orchestration_contracts workflow_builder --check --dry-run --skip-checks` with Daphne omitted from transient setup | PASS | No changes detected in either app. |

- browser proof: not run; no browser E2E harness/server was started.
- test executed vs suggested: validator smoke, Python compilation, full TypeScript, backend validation/run-filter tests and approval-gated workflow resume integration, and migration drift check executed. Specified drag/edit/save/reload/run/publish browser suite remains outstanding.

## SECURITY

- authz/tenant tests: workflow queries remain owner-scoped. Mutations, clone, publish, preview, and run require editor access; `viewer` role is rejected. No workflow workspace relation exists, so shared workspace editor permissions cannot be inferred; cross-owner access is denied.
- threat mitigations: stable IDs and revision-locked draft updates; published version snapshots are separate rows; execution pins the exact version; integration tools are checked against the user's active tool definitions; preview denies integrations; secret values are never returned by the builder.
- remaining risks: preview agent calls use the configured model and external inference service, though the executor's agent call has no tool executor. There is no complete generic side-effect gateway. Retry/timeout/model inspector fields are saved as node metadata; the current engine does not apply all of them. Human approval, document intake, extraction, transform, and export remain visibly disabled until engine support is added.

## OPERATIONS

- deployment: deploy API and UI together after migration review; backend declared dependencies include `jsonschema`.
- migration: run `python manage.py migrate` in staging and verify `WorkflowVersion.schema_version=1` for new snapshots.
- rollback: roll back app release; reverse migration 0004 only after confirming no execution or publication references require the new columns. Back up database first.
- monitoring: track stale-edit 409s, validation 400s, preview failures, publish failures, and execution-to-version references.

## UNVERIFIED

- environmental restrictions: standard Django setup hangs importing Daphne's asyncio socketpair on this Windows host. Relevant tests and migration drift checks pass with a transient settings module omitting only Daphne.
- dependencies: active backend venv lacks `jsonschema` although it is declared; validator has a limited schema-shape fallback. Run a full dependency install before release.
- manual checks: E2E drag/edit/autosave/reload/preview/publish/version reopen/run, stale concurrent edit, unauthorized editor, migration forward/reverse, accessibility with keyboard/screen reader, cost/tool authorization route tests, and visual review.

## NEXT

Do not mark PASS until backend unit/integration tests, migration verification, and browser E2E acceptance pass in a responsive test environment. The user-facing and persistence implementation is in place; remaining work is verification and the full write-blocked gateway if future preview nodes acquire effectful tools.
