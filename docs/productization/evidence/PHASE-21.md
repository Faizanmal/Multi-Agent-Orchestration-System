# PHASE: 21 / Security Regression Tests

**STATUS:** PARTIAL — mandatory acceptance gate: **BLOCKER**

## BASELINE

- commit: working tree baseline; repository has extensive pre-existing Phase 08–20 changes and no clean baseline commit was established for this phase.
- runtime: Windows, Python 3.13, Django test runner with in-memory SQLite; frontend Vitest 5.0.4 / Node.
- selected paths: tenant authorization, websocket group authorization predicates, approval/replay/release gates, SSRF/input handling, OAuth/token lifecycle, billing webhooks, upload/document handling and safe Markdown.
- assumptions: tests use generated local users/workspaces and fake provider credentials/payloads. No production connector or third-party endpoint was intentionally called.

## CHANGES

- files:
  - `backend/agents/consumers.py` — session websocket membership now binds the session to both the authenticated user and selected workspace.
  - `backend/agents/tests_websocket_tenant_security.py` — static authorization predicate checks for registered websocket groups and owner/workspace scoping.
  - `backend/api_integrations/tests/test_tenant_access.py` — unrelated workspace connection-list/revoke isolation regression.
  - `backend/authentication/tests_token_lifecycle.py` — expired access/refresh and refresh-token reuse/revocation regressions.
  - `backend/billing/tests/test_webhook_signatures.py` — forged signature rejection and idempotent fake signed webhook regression.
  - `backend/security/tests_phase21.py` — escaped URL, IDNA, nested unexpected schema values and oversized input regressions.
  - `backend/workflow_builder/tests_document_workflow.py` — foreign-workspace document case hidden regression.
  - `docs/productization/security/PHASE-21-COVERAGE-MATRIX.md` — surface and privilege coverage matrix with known gaps.
- migrations: none added in Phase 21.
- API contracts: no new public API; websocket session authorization tightened to require user + workspace ownership.
- UI routes: none added.
- flags: none.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| Django test runner from `backend/` with temporary in-memory SQLite settings and temporary URLConf, modules `agents.tests_websocket_tenant_security`, `security.tests_phase12`, `security.tests_phase21`, `security.tests_injection_documents`, `authentication.tests_workspaces`, `authentication.tests_oauth_state`, `authentication.tests_token_lifecycle`, `authentication.tests_audit_stream`, `billing.tests.test_webhook_signatures`, `api_integrations.tests.test_tenant_access`, `workflow_builder.tests_validation`, `workflow_builder.tests_document_workflow`, `orchestration_contracts.tests_approvals`, `orchestration_contracts.tests_release_gates`, `orchestration_contracts.tests_replay_jobs`, `orchestration_contracts.tests_effect_diff`, `orchestration_contracts.tests_provenance` | PASS | 103 tests ran in 99.358s; 1 skipped; system checks clean. The first run had three logging assertions fail because the harness disabled warning logs; rerun without log suppression passed. Redis was inaccessible locally and logged as unavailable; tests did not rely on Redis. |
| `python -m py_compile agents/consumers.py agents/tests_websocket_tenant_security.py api_integrations/tests/test_tenant_access.py authentication/tests_token_lifecycle.py billing/tests/test_webhook_signatures.py security/tests_phase21.py workflow_builder/tests_document_workflow.py` (cwd `backend/`) | PASS | All changed Python modules compile. |
| `node node_modules/vitest/vitest.mjs run src/components/chat/SafeMarkdown.test.tsx` (cwd `frontend/`) | PASS | 1 file, 2 tests. |
| `npm audit --offline --omit=dev` (cwd `frontend/`) | PASS | 0 production dependency vulnerabilities reported from the checked lockfile. Development dependencies are outside this scan. |
| `rg -l --hidden -g '!node_modules/**' -g '!frontend/.next/**' -g '!*.lock' -g '!*.map' -g '!docs/productization/evidence/**' '(-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----|AKIA[0-9A-Z]{16}|sk_live_[A-Za-z0-9]{12,}|ghp_[A-Za-z0-9]{20,})' ..` (cwd `frontend/`) | PASS | Exit 1 means no matching high-confidence secret literals were found; this is a pattern scan, not a secret scanner. |
| `git diff --check` | PASS | No whitespace errors; Git printed line-ending conversion warnings for existing modified files. |
| `npm audit --offline --omit=dev` (cwd repository root) | FAIL / invalid invocation | Root has no lockfile. Re-run from `frontend/` passed as above. |
| Live Channels `WebsocketCommunicator` execution | UNAVAILABLE | Attempts hung during consumer/database setup in this environment. The executable test file currently checks source authorization predicates statically; live group join/isolation remains unproven. |
| Full project test suite / full Python dependency or SAST scans | NOT RUN | The focused security suite was selected; local scanner binaries (`gitleaks`, `bandit`, `pip-audit`, `semgrep`, `trivy`) were unavailable. |

- browser proof: none; no browser UI changes in this phase.
- test executed vs suggested: focused cross-surface security/regression tests plus existing effect, approval, replay, release-gate and provenance suites executed. Full all-route authorization inventory, staging network restriction proof, live websocket checks and full CI scans remain suggested and required before public signup.

## SECURITY

- authz/tenant tests: the detailed matrix is [PHASE-21-COVERAGE-MATRIX.md](../security/PHASE-21-COVERAGE-MATRIX.md). It records both tested privileges and gaps rather than a single coverage percentage. Document and connector foreign-workspace access, workspace membership/admin checks, audit isolation, approval/replay/release gates, OAuth state/token lifecycle, fake billing webhooks and input restrictions have regression coverage.
- threat mitigations: websocket session lookup binds user, selected workspace and active status; tenant endpoints return scoped results/404s; signature tests reject forged callbacks before receipt processing; replay tests enforce no-write behavior; security schema tests fail closed; existing tests cover SSRF, prompt injection, archive/upload and Markdown attack cases. Test payloads and provider callbacks are fake/local.
- residual risks (severity / owner / shipping decision):
  - **Critical / platform security / BLOCK public signup:** route-by-route two-tenant coverage is incomplete for agents, MCP, coordination, plugins, reports, analytics, pipeline and other tenant-owned endpoints.
  - **High / realtime platform / BLOCK public signup:** websocket group isolation has static source assertions, not successful live ASGI tests.
  - **High / infrastructure / BLOCK public signup:** no executed proof that tool sandboxes cannot reach secrets or third-party networks; local outbound access restrictions could not be validated.
  - **High / platform reliability / BLOCK public signup:** no dedicated durable notification outbox/idempotency contract was established in inspected code; see coverage matrix.
  - **High / AppSec / BLOCK public signup:** Python dependency, SAST and comprehensive secret scans unavailable; npm audit covered production frontend dependencies only.
  - **Medium / QA / BLOCK public signup until resolved:** tests used SQLite rather than deployment PostgreSQL; race-sensitive tests need execution against deployment-equivalent DB and CI workers.
  - **Low / QA:** one test is skipped in the focused suite; its skip reason must be reviewed in the CI environment.

## OPERATIONS

- deployment: ship only behind internal/staging access while the listed launch blockers are closed. No production service or external write was used in verification.
- migration: none for Phase 21.
- rollback: revert the Phase 21 websocket scoping change and added tests/docs if a regression is found; retain unrelated earlier phase changes. Reverting authorization tightening should only occur with public signup disabled and an incident ticket.
- monitoring: run CI cross-tenant tests on every protected branch; alert on authz regressions and denied cross-workspace websocket joins; retain fake-provider signature tests. Add scanner findings to owned tickets and block build on new Critical vulnerabilities and cross-tenant failures.

## UNVERIFIED

- exhaustive endpoint-by-endpoint authn/authz coverage across all routers and privilege levels.
- live websocket multi-workspace joins, unauthorized group rejection and disconnect behavior.
- actual sandbox network egress/secret isolation and upload limits in staging-owned infrastructure.
- race tests under production-equivalent database isolation and concurrent role changes.
- full backend/frontend test suites, Python lockfile dependency scan, static analysis and development-dependency audit.
- manual business-logic/network-restriction inspection on staging; no third-party probing was performed.

## NEXT

- Do not mark the mandatory gate PASS or enable public signup. Close the Critical/High blockers, add live ASGI and exhaustive endpoint coverage, run deployment-equivalent races and scanners, then regenerate evidence with a clear pass/fail record.
