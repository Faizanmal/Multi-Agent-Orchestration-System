# PHASE: 18 / Real World Impact Diff

**STATUS:** PARTIAL

## BASELINE

- commit: current checkout `HEAD` (worktree has extensive unrelated uncommitted changes; no baseline commit hash captured)
- runtime: Python 3.13, Django project; frontend npm scripts / Next.js 16, React 19
- selected paths: `backend/orchestration_contracts/effect_diff.py`, `backend/orchestration_contracts/provenance.py`, `backend/workflow_builder/views.py`, `backend/orchestration_contracts/tests_effect_diff.py`, `backend/orchestration_contracts/tests_replay_jobs.py`, `frontend/src/lib/api.ts`, `frontend/src/app/(dashboard)/runs/[runId]/page.tsx`
- assumptions: persisted effect intents and replay proposals are evidence of proposed actions only. Replay remains write-denied. Unsupported or incomplete effect identities remain unknown.

## CHANGES

- files:
  - `backend/orchestration_contracts/effect_diff.py`: deterministic, schema-versioned comparison keyed by provider/account/target/action; reordered arrays canonicalize; idempotency keys do not participate; masked and incomplete values become UNKNOWN; field before/after, counts, risk and approval labels returned.
  - `backend/orchestration_contracts/provenance.py`: effect intent payloads and output hash included in immutable scrubbed manifests.
  - `backend/workflow_builder/views.py`: workspace/run-scoped comparison endpoint verifies baseline and replay result hashes; returns proposed vs actually executed separately, output/schema, elapsed, cost/token and contract evidence states, plus evidence links.
  - `backend/orchestration_contracts/tests_effect_diff.py`: golden cases for add/remove/update/delete/send, array reordering, masking, same intent with different idempotency key, missing targets, and unsupported providers.
  - `backend/orchestration_contracts/tests_replay_jobs.py`: API rejection cases for tampered candidate replay manifests and cross-workspace candidates.
  - `frontend/src/lib/api.ts`, `frontend/src/app/(dashboard)/runs/[runId]/page.tsx`: impact panel with proposed labels, side-by-side counts, filters, risk/approval, before/after and run/artifact links; executed effects shown separately.
- migrations: none
- API contracts: `POST /workflow-builder/api/executions/{run_id}/compare_effects/` with `{ "candidate_replay_id": "..." }`; requires authenticated access to baseline run and a completed replay bound to that run/workspace.
- UI routes: run inspector (`/runs/{runId}`); compare action appears after a completed sandbox replay.
- flags: none

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m py_compile orchestration_contracts/effect_diff.py orchestration_contracts/provenance.py workflow_builder/views.py orchestration_contracts/tests_effect_diff.py orchestration_contracts/tests_replay_jobs.py` | pass | Python syntax checks completed. |
| Direct Python semantic fixture assertions | pass | Five checks passed for add/remove/update/delete/send, idempotency independence, reordered arrays, masked values, unsupported providers, and missing account ambiguity. |
| `python manage.py test orchestration_contracts.tests_effect_diff orchestration_contracts.tests_provenance orchestration_contracts.tests_replay_jobs` | blocked | First attempt failed because `SECRET_KEY` was not configured with `DEBUG=False`. Retry with a test key stalled during test database startup without output and was interrupted; test assertions did not execute. The isolated golden test module had the same startup stall. |
| `npx tsc --noEmit -p tsconfig.typecheck.json` | pass | Frontend typecheck completed. |
| `npm test -- --run` | fail | 11 test files / 38 tests passed; existing `src/lib/navigation.test.ts` case “exposes exactly three primary tasks” failed because `Document intake` is an unexpected extra primary nav item. |
| `npx eslint 'src/app/(dashboard)/runs/[runId]/page.tsx' src/lib/api.ts` | unverified | Process did not return within the verification window. |
| Browser E2E: document workflow and mock CRM proposal comparison | unverified | No browser run evidence captured. |

- browser proof: none captured.
- test executed vs suggested: backend golden/security cases were added but not executed; frontend typecheck ran. No visual E2E was executed.

## SECURITY

- authz/tenant tests: compare endpoint uses the run viewset's authorized queryset, requires the replay's source run and workspace to match, and returns 404 across workspaces. Tests for cross-workspace and tampered replay hashes are added but unexecuted.
- threat mitigations: immutable manifests are SHA-256 verified before comparison; replay result hash is checked; server performs normalization; run and artifact links remain behind existing authorized endpoints; scrubbed intent fields are used; replay write gateway remains deny-all; proposals are explicitly separated from execution records.
- remaining risks: manifest hashes prove captured bytes, not truth of model output. Text-derived replay proposals are marked inferred. Provider/account identity may be unavailable for simulated proposals. Known-provider classification is a static list and needs registry-backed evolution. Evidence links point to the baseline run inspector/evidence bundle and do not deep-link to an individual artifact row yet.

## OPERATIONS

- deployment: deploy backend and frontend together; no database migration required.
- migration: none.
- rollback: revert the comparison endpoint/UI and `effect_diff.py`; prior manifest readers tolerate additive manifest fields. Keep existing manifests immutable.
- monitoring: log comparison integrity failures and 404s; review UNKNOWN rates, unsupported provider counts, and completed replay comparisons before broad rollout.

## UNVERIFIED

- environmental restrictions: backend test database startup did not complete; no authenticated browser session or E2E environment was exercised.
- dependencies: runtime DB behavior and lint completion remain unverified.
- manual checks: buyer-under-one-minute acceptance gate, document workflow visual diff, mock CRM update visual diff, and actual executed-action labeling require browser proof.
- explicit unknowns: current token/spend telemetry is not present in both manifests; response contract assertions are not captured; cost and broken-contract outcomes therefore return UNKNOWN. Candidate replay proposals often lack provider account and stable target identity, so these must remain UNKNOWN rather than treated as no change.

## NEXT

- next phase only if mandatory gate satisfied: blocked on backend auth/integrity tests and browser E2E proof for document workflow and mock CRM update. Current acceptance gate is not claimed as passed.
