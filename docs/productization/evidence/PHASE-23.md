# PHASE: 23 / Public Demo Onboarding

**STATUS:** PARTIAL — local implementation and demo verified; public-host acceptance gate BLOCKED because the deployed hostname and deployment access are not present in this workspace.

## BASELINE

- commit: not recorded; workspace contains ongoing changes from earlier productization phases.
- runtime: Next.js 16.2.11, Django/DRF; local Windows development environment.
- selected paths: `frontend/src/app/page.tsx`, `frontend/src/app/demo/page.tsx`, `frontend/src/components/demo/PublicDocumentDemo.tsx`, `frontend/src/components/onboarding/FirstRunWizard.tsx`, `backend/workflow_builder/public_demo.py`, deployment docs/configuration.
- assumptions: the only safe unauthenticated demo is a stateless bundled synthetic invoice preview. The deployment provider is Vercel for the frontend and the repo's GCP Cloud Build path for the backend.

## CHANGES

- files: buyer landing page; public demo page; standalone documentation route; first-run wizard; opt-in funnel helper/tests; DRF public demo endpoint/tests; frontend deployment config; deployment instructions. Global Plausible injection removed to avoid unconsented tracking; system fonts avoid build-time remote font fetching. Run inspector source received an invalid UTF-8 correction encountered during build.
- migrations: none for Phase 23.
- API contracts: `GET /workflow-builder/public-demo/invoice/` only. Accepts no document or connector input. Calls the real deterministic document parser with the bundled synthetic fixture; returns structured parser result and source evidence. Demo response is non-cacheable, request-throttled, and not persisted. Disabled/unavailable/error responses remain failures; they are not represented as successful runs.
- UI routes: `/` landing, `/demo` public synthetic demo, `/documentation`, `/getting-started` authenticated onboarding wizard.
- flags: backend `PUBLIC_DOCUMENT_DEMO_ENABLED` (default true); DRF anonymous throttle `public_document_demo` set to 20/hour. Client funnel counters are off by default and require explicit opt-in.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `node node_modules/vitest/vitest.mjs run src/lib/demo-funnel.test.ts` (frontend) | PASS | 3 tests: opt-in behavior, minimal event payload/no credential or content fields, opt-out clears session data. |
| `node node_modules/typescript/bin/tsc --noEmit` (frontend) | PASS | No TypeScript errors. |
| `node .next/standalone/server.js` with `HOSTNAME=127.0.0.1 PORT=3001` (frontend) | PASS | Next standalone server started and reported ready. Route HTTP checks were attempted but local socket access was denied by the sandbox in this verification context. Earlier dev/production server check on port 3000 returned HTTP 200 for `/`, `/demo`, and `/documentation`. |
| `python ... manage.py test workflow_builder.tests_public_demo --verbosity 2 --noinput` with temporary in-memory SQLite and configured `REDIS_URL=redis://127.0.0.1:6382/0` (backend) | PASS | 3 tests passed: real fixture extraction, no database/effect persistence, feature-off/unavailable behavior and rejection of uploaded input. `daphne` was omitted from the temporary test settings due to a Windows socketpair import hang. |
| `Invoke-WebRequest` to local `/`, `/demo`, `/documentation` (port 3000) | PASS | HTTP 200 for all three in the earlier local route check. Not a public-host check. |
| Browser walkthrough at `http://127.0.0.1:3000/demo` | PASS | Clicked run; browser showed the actual parser result for bundled synthetic invoice, source text, SHA-256 fixture fingerprint, `needs_review`, measured duration, source-backed extracted fields, and zero proposed/zero executed external effects. Review and export controls explicitly state they are local preview only. |
| `npm run build` (Turbopack) | FAIL then corrected | Initial run found remote Google Font dependency and invalid UTF-8 in existing run inspector. Font import was removed and invalid characters repaired. |
| `node node_modules/next/dist/bin/next build --webpack` (frontend; elevated local build required for Windows worker spawn) | PASS | Production compilation and type check succeeded; static generation completed (59/59), with `/`, `/demo`, `/documentation`, `/getting-started` in route output. |
| Actual deployment HTTP/asset checks and clean-browser/mobile E2E | BLOCKED / NOT RUN | No real deployed hostname is defined in checked-in environment/deployment config and no deployment credentials/access were available. A desktop local-browser smoke check is not evidence for the public URL or mobile behavior. |

- browser proof: local browser result above. The result is the real local parser response, not a hard-coded success. This demo has no anonymous account workspace: it is intentionally a stateless public preview, and the UI says so. The onboarding wizard is account-facing and guides workspace/sample/fixture/inspection/review/export/replay/diff/invite. Its completion is not represented as backend-persisted progress.
- test executed vs suggested: backend and client funnel tests executed. The route assets were included in the production build; the public CDN asset check, mobile viewport, real signup/SSO callback, anonymous cross-session reset, rate limit boundary, and end-to-end authenticated workspace wizard were not run.

## SECURITY

- authz/tenant tests: the public endpoint requires no account credentials and exposes only the hard-coded synthetic fixture. It accepts no uploads, target IDs, provider selection, or write-capable operation. Authenticated tenant isolation is outside this anonymous endpoint and must be rechecked in deployed onboarding routes.
- threat mitigations: `AllowAny` is scoped to one GET endpoint with authentication disabled; anonymous rate throttle; non-cache response; no connector credentials, external writes, user input, server-side demo workspace, or stored anonymous session. UI marks demo and write-denied states and distinguishes proposal from execution. Analytics is opt-in, session-only, and sends only event name/timestamp to an explicitly configured endpoint; global hidden pageview script was removed.
- remaining risks: anonymous throttling keys on request source address and can affect users behind shared NAT; verify reverse-proxy IP handling before production. Public feature flag defaults on. Ensure production CORS permits the frontend origin only. The deployed demo's backend uptime/latency has not been measured. Funnel events are deliberately coarse and do not yet prove completed paid conversion unless a backend billing event is integrated.

## OPERATIONS

- deployment: `frontend/vercel.json` sets the Next framework and npm install/build commands. In Vercel, set **Root Directory** to `frontend`, use Next.js framework preset, and deploy; root directory is a project setting and cannot be set by this repository's JSON file. Ensure backend deploy sets `PUBLIC_DOCUMENT_DEMO_ENABLED=true` only after CORS and throttling are configured. `deploy/gcp/README.md` now documents exact settings and smoke URLs. Deploy/redeploy was not performed.
- migration: none.
- rollback: disable `PUBLIC_DOCUMENT_DEMO_ENABLED` to make the public API return unavailable without implying a successful run; revert the frontend deployment to the prior Vercel deployment. No anonymous demo data requires cleanup.
- monitoring: watch public endpoint status, 429s, response duration, and parser errors through existing service metrics/logging. Do not log fixture payload or add stable anonymous identifiers. In-app funnel counters are optional and default off.

## UNVERIFIED

- environmental restrictions: no deployed hostname or production deployment credentials were found; public HTTP status, static asset delivery, and actual 404 remediation are unverified. Exact deploy instructions are recorded in `deploy/gcp/README.md`; Vercel requires the `frontend` root directory setting.
- dependencies: full Django URL-server stack was not launched because the local Python environment lacks an installed `speech_recognition` dependency declared by the project; endpoint behavior was exercised through DRF tests and a local adapter calling the actual view. Production dependency installation must include the complete backend requirements.
- manual checks: clean browser and mobile responsive layout, failed-provider UI against a deliberately disabled backend, real sign-up/SSO callback, invite, paid-trial event, and anonymous-session isolation across separate browsers.
- buyer-requested anonymous isolated “workspace” is implemented as a stateless isolated preview rather than a persisted workspace. It is clearly disclosed; whether a true ephemeral workspace is required remains a product decision and should not be implied by the public page.

## NEXT

- Mandatory acceptance gate: **BLOCKED** until `/`, `/demo`, and their JS/CSS assets return successfully on the actual public host and a clean-browser tester completes the synthetic document flow there. No claim of deployment success is made.
- next action: configure Vercel Root Directory as `frontend`, deploy frontend/backend, record the exact public hostname, run HTTP/status/asset and desktop/mobile checks, and capture the successful safe demo result. Keep anonymous demo enabled only after deployed backend throttling and CORS are confirmed.
