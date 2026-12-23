# PHASE: 25 / E2E, load, accessibility, and release QA

**STATUS:** BLOCKED

## BASELINE

- commit: working tree contains the implementation from productization phases 08–24; no clean commit hash was recorded for this run.
- runtime: Windows 11, Node from the existing frontend install; backend and frontend services were not available. Docker Engine access returned a permission-denied error.
- selected paths: browser QA in `frontend/e2e/`; keyboard component checks in `frontend/src/components/{onboarding,demo}/`; load harness in `backend/tests/locustfile.py`.
- assumptions: staging must use synthetic accounts/data, mock connectors, test Stripe mode, and an allowlisted host. The harness refuses production targets and live connector writes.

## CHANGES

- files: `frontend/playwright.config.ts`, `frontend/e2e/helpers.ts`, `frontend/e2e/public-demo.spec.ts`, `frontend/e2e/persisted-journeys.spec.ts`, `frontend/src/components/onboarding/FirstRunWizard.keyboard.test.tsx`, `frontend/src/components/demo/PublicDocumentDemo.keyboard.test.tsx`, `frontend/src/lib/navigation.test.ts`, `frontend/vitest.config.mts`, `backend/tests/locustfile.py`, `docs/productization/RELEASE-BUG-LEDGER-PHASE-25.md`, `docs/productization/qa-friction-log.md`.
- migrations: none.
- API contracts: E2E helpers use the existing auth, workspace, workflow, document, export, and release-gate APIs; no test-only product API was added.
- UI routes: browser cases cover public demo, signup/login/session reload, workspace invitation, document intake/review/export, workflow editor release gate, and billing state.
- flags: `E2E_ENV`, `E2E_BASE_URL`, `E2E_API_BASE_URL`, `E2E_ALLOWED_HOSTS`; load harness uses `LOADTEST_ENV`, `LOADTEST_ALLOWED_HOSTS`, fake `LOADTEST_TOKEN`, `LOADTEST_WORKSPACE_ID`, and optional test fault proxy settings.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `node node_modules/@playwright/test/cli.js test --list` (from `frontend`) | PASS | Discovered six browser tests: four desktop persisted-journey cases, desktop public demo, and mobile public demo. Discovery is not execution. |
| `node node_modules/vitest/vitest.mjs run src/components/onboarding/FirstRunWizard.keyboard.test.tsx src/components/demo/PublicDocumentDemo.keyboard.test.tsx` | PASS | Four keyboard/step and truthful-outage assertions passed in the initial focused run. |
| `node node_modules/vitest/vitest.mjs run src/components/onboarding/FirstRunWizard.keyboard.test.tsx src/components/demo/PublicDocumentDemo.keyboard.test.tsx src/lib/navigation.test.ts` | PASS | 3 files passed; 9 tests passed. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend`) | PASS | TypeScript completed with exit code 0. |
| `node node_modules/vitest/vitest.mjs run` (from `frontend`) | PASS | 15 test files passed; 46 tests passed. |
| `docker info --format '{{.ServerVersion}}'` | BLOCKED | Docker API pipe access denied; app services cannot be started here. |
| `E2E_ENV=local node node_modules/@playwright/test/cli.js test` | NOT RUN | Requires running frontend/backend and provisioned disposable database. No live services were present. |
| Locust load profile | NOT RUN | Locust is not installed; Docker/backend unavailable. No load numbers are claimed. |

- browser proof: no execution screenshots were generated because no real application server was available. Playwright retains screenshots, videos, and traces on future failures. The public demo case requires a real truthful result or explicit outage state; it does not manufacture success.
- test executed vs suggested: component keyboard checks were executed. Browser suite was discovery-checked only. Load, multi-browser/mobile runtime, screen-reader, full API negative, concurrency, recovery, Stripe cancellation, and end-to-end trace correlation checks remain unexecuted.

## SECURITY

- authz/tenant tests: E2E invitation flow asserts persisted membership. Cross-tenant isolation and full endpoint privilege matrix are not proven by this phase’s available runtime.
- threat mitigations: browser and load runners require explicit local/staging environment selection and allowlisted hostnames; local mode requires loopback. Synthetic identity/document data is used. The load fault profile targets only an explicitly configured test proxy. The scenarios do not send, delete, charge, or invoke production integrations.
- remaining risks: staging credentials, test Stripe mode, disposable tenant, mock connector and fault proxy were not supplied to a runnable service in this environment. Do not run the suites against production. High-risk regression risk remains a release blocker until the persisted journeys and failure recovery pass.

## OPERATIONS

- deployment: no deployment performed. Stage the frontend and backend against isolated staging services; keep connectors write-denied and use test Stripe.
- migration: none for this phase.
- rollback: remove the Playwright config/specs and keyboard QA files, revert the Locust profile and docs, and revert the test-only dependency/lockfile changes. No production schema changes were introduced here.
- monitoring: capture trace IDs from browser to API/worker/connector during staging runs; collect queue wait, provider throttle, reconnect recovery, run completion, and synthetic Stripe webhook lag. Do not log document contents, credentials, or raw tokens. See the release bug ledger and friction log.

## UNVERIFIED

- environmental restrictions: Docker engine unavailable (`permission denied` on the Docker named pipe); no running frontend/backend stack or staging URL available.
- dependencies: Locust not installed. Playwright package is installed and test discovery works, but browser execution requires service availability and an installed Chrome/Chromium runtime.
- manual checks: screen reader and keyboard-only testing across workflow designer, inspector, approvals, diff, and onboarding; mobile runtime; real persisted-state journey; reconnect/worker restart/provider outage/expired approval/quota recovery; Stripe test-mode cancellation; realistic load baselines; screenshots; time-to-first-run/failure recovery/pricing comprehension measurements.
- correctness note: an earlier backend test attempt used an empty temporary URL configuration and produced route 404s; it was an invalid harness and is not product verification or evidence of a product regression.

## NEXT

- mandatory acceptance gate: BLOCKED. Run the browser journey and fault/load profiles on isolated staging, capture synthetic screenshots and traces, complete assistive-technology checks, close P0/P1 entries in `docs/productization/RELEASE-BUG-LEDGER-PHASE-25.md`, then update this report with actual outcomes. No release PASS is claimed.
