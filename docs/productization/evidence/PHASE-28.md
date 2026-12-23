# PHASE: 28 / Policy as Code

**STATUS:** PARTIAL

## BASELINE

- commit: not recorded in this workspace snapshot
- runtime: Django backend; Next.js workflow editor; local SQLite test database
- selected paths: `backend/orchestration_contracts/`, `backend/api_integrations/`, `frontend/src/components/workflows/`, `frontend/src/lib/api.ts`
- assumptions: existing workspace authorization helpers are the tenant boundary; providers use the integration credential gateway; Redis was configured at `127.0.0.1:6382` as requested in the preceding setup.

## CHANGES

- files: added deterministic policy engine and API (`backend/orchestration_contracts/policy.py`, `policy_views.py`, `policy_urls.py`); added policy/version/evaluation/template persistence in `backend/orchestration_contracts/models.py`; added `IntegrationConnection.region` and policy-aware credential authorization in `backend/api_integrations/models.py`, `connection_policy.py`, `credential_context.py`, `credential_store.py`, `registry.py`, and integration views; enforced policy at proposal and pre-provider execution in `backend/orchestration_contracts/effects.py`, replay in `replay_gateway.py`, and approval role handling in `views.py`; added policy assertions in `release_gates.py`; added UI at `frontend/src/components/workflows/PolicyPreflightPanel.tsx`, integrated in `WorkflowDraftStudio.tsx`, API methods in `frontend/src/lib/api.ts`; tests in `backend/orchestration_contracts/tests_policy.py` and updates to integration/approval/replay fixtures; user guide `docs/productization/POLICY-AS-CODE-PHASE-28.md`.
- migrations: `backend/api_integrations/migrations/0008_integrationconnection_region.py`; `backend/orchestration_contracts/migrations/0006_effectintent_policy_decision_policytemplate_and_more.py`.
- API contracts: workspace policy list/create, test, review, activate, diff, preflight, templates, and evaluation-to-regression-case endpoints under `/policy/api/`.
- UI routes: policy preflight panel embedded in workflow draft studio; policy control operations are workspace-admin-only and actions are labeled as proposals/preflight.
- flags: no runtime flag. Legacy workspaces without an active policy are default-deny; operators must intentionally create, test, review, and activate a policy.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| Django focused policy + connection-policy test suite (`orchestration_contracts.tests_policy api_integrations.tests.test_connection_policy`, SQLite in-memory, Redis URL `redis://127.0.0.1:6382/0`) | PASS | 10 tests passed, including default deny, destructive deny, independent review, preflight counts, regression case generation, and tenant denial. Redis socket was blocked by the execution sandbox; tests did not require Redis. |
| Django approval + replay suite (`orchestration_contracts.tests_approvals orchestration_contracts.tests_replay_jobs`, SQLite in-memory, restricted test URLConf mounting `api-integrations/api/`) | PASS | 25 tests passed after correcting the credential-helper signature. An earlier run also used an incorrect temporary URL prefix and produced one harness 404; rerun used the application’s actual route prefix. |
| `python -m compileall -q backend/orchestration_contracts backend/api_integrations` | PASS | Python compilation completed without errors. |
| Django `makemigrations --check --dry-run --skip-checks api_integrations orchestration_contracts` | PASS | “No changes detected” after generated migrations. |
| ESLint on `PolicyPreflightPanel.tsx` and `src/lib/api.ts` | PASS | Focused ESLint completed with exit code 0. |

- browser proof: not run; no E2E browser evidence for policy diff/preflight or admin lifecycle.
- test executed vs suggested: deterministic policy unit/API checks and relevant approval/replay regression tests were executed locally. Staging, multi-tenant concurrency, full workflow publish suite, and provider sandbox verification were not executed.

## SECURITY

- authz/tenant tests: policy API endpoints require workspace membership; cross-tenant policy access denial is covered. The test suite verifies default-deny and a policy change denying an already approved action before provider execution.
- threat mitigations: deterministic backend-only policy evaluator; immutable policy versions and append-only evaluation evidence; draft/test/review/activate lifecycle with a distinct reviewer; atomic activation; deny rules override allows; fail-closed behavior when no active policy exists or action facts do not match; re-evaluation at proposal, replay and live execution; region and spend/provider constraints; approval roles checked at action approval/execution boundary.
- remaining risks: agency-wide inheritance cannot be implemented safely because there is no organization model; workspace templates are not organization templates. Full concurrent race tests for role changes and policy activation are absent. Detailed target/resource typing and robust monetary spend accounting need review. All supported provider adapters must be audited to prove none bypass `provide_authorized_credentials`. A privileged database operator can alter records; append-only model enforcement is application-level, not external immutable storage.

## OPERATIONS

- deployment: not deployed. Apply both migrations before enabling policy UI/API. Existing workspaces intentionally deny effects until admins configure policy.
- migration: migrations are additive (`region`, policy version/template/evaluation, effect decision evidence). Back up first and apply in staging, then production; validate no active policies are created implicitly.
- rollback: disable policy routes/panel through deployment rollback and restore previous application image. Keep migration tables/columns in place during application rollback; do not delete policy evidence. Any emergency policy relaxation requires a new reviewed policy version, not direct mutation.
- monitoring: inspect `PolicyEvaluation` outcomes grouped by decision and policy version; alert on repeated denials and sudden policy-denial increase. No dashboard or alert wiring was verified in this phase.

## UNVERIFIED

- environmental restrictions: Redis at 6382 could not be reached from the sandbox despite configuration; no staging or deployed environment was available.
- dependencies: full backend root URLconf check is affected by an unrelated missing optional `speech_recognition` package; tests used a restricted URLConf. Focused frontend lint outcome is pending. Browser tests, full suite and live connectors were not run.
- manual checks: agency inheritance, policy diff rendering, second-admin browser review, publish blocking on required evaluation suite, in-flight policy revocation under concurrent database transactions, and all provider paths remain unverified. No external writes were made.

## NEXT

- Do not mark the mandatory acceptance gate PASS. First establish agency/org constraints, run the complete approval/replay rerun and lint, add browser and concurrency tests, prove every connector passes through the policy gateway, and verify the workflow evaluation suite is required for activation/publish in staging.
