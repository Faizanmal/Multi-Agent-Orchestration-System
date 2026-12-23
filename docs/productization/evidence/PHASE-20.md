# PHASE: 20 / Threat model and audit trail

**STATUS:** PARTIAL

## BASELINE

- commit: `5af492b` (workspace already contained uncommitted Phase 8–19 work; changes were preserved)
- runtime: Python 3.13.11, Node v26.13.1; verification used an in-memory SQLite test database
- selected paths: authentication audit model/service and workspace access; approval/effect execution; connector policy and key lifecycle; replay; workflow publish; Stripe refund processing; settings UI
- assumptions: deployment provides Django migrations and PostgreSQL-like transactional row locks for production. Test-only settings excluded Daphne because interpreter startup hangs while importing its selector event loop in this sandbox.

## CHANGES

- files:
  - `backend/authentication/models.py` — sequenced integrity fields, application append-only guards, stable pseudonymous actor/workspace refs, chain head and workspace retention policy.
  - `backend/authentication/audit_stream.py` — recursive sensitive-key/text masking, canonical JSON, transaction-locked writer, SHA-256 hash chain, full-chain verifier.
  - `backend/authentication/audit_views.py`, `backend/authentication/urls.py` — workspace-admin-only explorer API, bounded filters/export, verification status and retention/legal-hold controls; unauthorized tenant probes are recorded.
  - `backend/authentication/services/audit_service.py`, `backend/authentication/workspace_views.py` — centralized auth event writer and workspace selection/access evidence.
  - `backend/authentication/management/commands/verify_audit_chain.py` — operator verification command.
  - `backend/api_integrations/connection_policy.py`, `backend/api_integrations/views.py` — tool denial/repetition alerts, policy/credential lifecycle audit events.
  - `backend/orchestration_contracts/effects.py`, `views.py`, `replay_views.py` — linked proposal, approval, execution decision/outcome and replay evidence; suspicious bypass attempts recorded.
  - `backend/workflow_builder/views.py`, `backend/billing/webhooks.py` — publish allowed/blocked events and Stripe refund adjustment events.
  - `backend/authentication/tests_audit_stream.py`, `backend/orchestration_contracts/tests_approvals.py` — integrity, masking, tenant isolation, alert, rollback and actor→intent→approval→effect regression coverage. The two stale approval/run test requests were updated to send the API’s existing high-risk confirmation and idempotency requirements.
  - `frontend/src/app/(dashboard)/settings/audit/page.tsx`, `frontend/src/lib/api.ts`, `frontend/src/lib/navigation.ts`, `frontend/src/components/layout/Sidebar.tsx` — workspace-scoped explorer, filters, alerts, integrity status, export and retention controls.
  - `docs/productization/security/PHASE-20-THREAT-MODEL.md`; `docs/runbooks/SECURITY-INCIDENT-TRIAGE.md`, `ACCESS-REVOCATION.md`, `CREDENTIAL-ROTATION.md`, `BACKUP-RESTORE.md`, `SECURITY-DISCLOSURE.md`.
- migrations: `backend/authentication/migrations/0007_audit_integrity_stream.py`; adds audit fields, chain head (seeded at sequence 0) and per-workspace retention policy. Historical audit rows remain unsequenced and are not retroactively certified.
- API contracts: `GET /api/auth/audit-log/?workspace_id=…` returns the latest 200 authorized workspace events, alerts, chain result and retention policy. Supported filters: event type, provider, entity, severity, outcome, target ID and high-risk. `?export=csv` is bounded at 5,000 rows. `PUT /api/auth/audit-log/` accepts `retention_days` (30–3650) and boolean `legal_hold`; workspace admin or staff only.
- UI routes: `/settings/audit`.
- flags: none. Application enforces append-only writes; raw SQL and database superusers remain outside this boundary.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| Python Django test bootstrap: `call_command('test', 'authentication.tests_audit_stream', 'orchestration_contracts.tests_approvals', 'orchestration_contracts.tests_release_gates', 'orchestration_contracts.tests_replay_jobs', verbosity=1)` | pass | 42 tests, 60s, OK. Bootstrap used in-memory SQLite and a temporary URLConf mounting workflow-builder, integration and auth routes. Django system checks clean. |
| Targeted retest after final access-denial and publish audit wiring: audit stream tests, real approved Slack effect test, and `ReleaseGatePublishAPITests` | pass | 14 tests, 18.6s, OK. |
| Final authentication audit reliability retest: `authentication.tests_audit_stream` | pass | 9 tests, 10.1s, OK, including fail-closed auth event write. |
| Django `makemigrations authentication --check --dry-run` via the same settings bootstrap | pass | No changes detected in `authentication`. |
| `python -m py_compile authentication/models.py authentication/audit_stream.py authentication/audit_views.py authentication/services/audit_service.py authentication/workspace_views.py api_integrations/views.py api_integrations/connection_policy.py orchestration_contracts/effects.py orchestration_contracts/views.py orchestration_contracts/replay_views.py billing/webhooks.py` | pass | Completed with no syntax errors. |
| `node node_modules/eslint/bin/eslint.js 'src/app/(dashboard)/settings/audit/page.tsx' src/lib/api.ts src/lib/navigation.ts src/components/layout/Sidebar.tsx` | pass | No lint errors or warnings. |
| `node node_modules/typescript/bin/tsc --noEmit --pretty false -p tsconfig.typecheck.json` | pass | Exit 0. |
| `git diff --check` | pass | No whitespace errors; Git emitted existing LF→CRLF working-copy warnings. |
| Direct `python manage.py test authentication.tests_audit_stream --verbosity 2` | environment failure | Startup remained blocked while importing Daphne; interrupted after 60 seconds. The successful test command used the isolated Django bootstrap noted above. |
| `pnpm exec eslint …` | environment failure | The pnpm shim attempted a registry fetch; direct local ESLint and TypeScript binaries passed. |

- browser proof: not run. UI was checked by ESLint and TypeScript only; no visual E2E screenshot or browser interaction was performed.
- test executed vs suggested: tamper/edit and delete detection, secret masking, tenant/viewer denial, repeated-denial alert, role-change rollback on audit failure, and actual approval/effect correlation were executed. The full Django production URL tree, PostgreSQL concurrency/load, external connector writes, refund webhook regression, and browser E2E remain unverified.

## SECURITY

- authz/tenant tests: workspace-admin scoping returns the same 404 for non-members/viewers; staff access is global by design. The audit API never returns another tenant’s rows. Tampering tests use raw manager paths to simulate privileged database changes.
- threat mitigations: append-only ORM/model guards; serialized chain head updates; SHA-256 hash linked by sequence; verification reports gaps, altered hashes and stale heads; sensitive metadata keys and bearer/email patterns are masked; approvals and execution share effect IDs and intent digest; security alerts cover approval-bypass attempts, repeated tool denials (5 within 10 minutes), and observed cross-tenant probes.
- remaining risks: the event rows and chain head share one database. Hash chains detect accidental edits/deletes, not coordinated rewriting by a privileged operator. A separately administered WORM/checkpoint sink is not configured. Auth event writes now fail closed, which can make login/logout unavailable during an audit database outage. Some model-driven membership role changes have no actor supplied. Retention is recorded/configurable but does not automatically purge or redact audit rows. Full legacy events are unsequenced and may retain prior email/IP/user-agent fields; they are not exposed by the new workspace explorer but need privacy-retention review. Sensitive text masking is heuristic. PostgreSQL row-lock behavior and missing-event behavior under concurrent production load were not tested. A billing refund audit integration test is missing. IDOR events from actors with no workspace membership have no workspace scope and are not visible in the workspace-admin explorer; a global security-admin explorer is not implemented.

## OPERATIONS

- deployment: deploy migration first, then backend code, then frontend. Confirm `/api/auth/audit-log/` is reachable only after JWT/session auth and workspace-admin authorization. Run `python manage.py verify_audit_chain` on the migrated database. Export and independently preserve the resulting sequence/hash in a WORM service before claiming operator-resistant immutability.
- migration: apply `python manage.py migrate authentication`; migration is additive. Verify chain head starts at sequence zero and no historical rows were assigned new sequence numbers.
- rollback: roll back application code while retaining the additive schema and audit rows. Do not delete chain records or migration state. Re-enable compatible old UI only after confirming it does not expose global rows; schema removal requires a separately reviewed data-retention plan.
- monitoring: alert on `security.approval_bypass_attempt`, `security.repeated_tool_denials`, `security.cross_tenant_idor`, `effect.execution_outcome` with `reconcile_needed`, and failed `verify_audit_chain`. Track append failures, head sequence lag and audit volume. Set workspace retention/legal hold after privacy/legal review.

## UNVERIFIED

- environmental restrictions: no successful run against the configured PostgreSQL database; tests used SQLite. Native Django startup hangs in this sandbox with Daphne enabled. A full global URL check imports missing `speech_recognition`; network package installation was unavailable. `pnpm` attempted blocked registry access, while installed local node binaries worked.
- dependencies: no independently administered WORM service, signed checkpoint export, alert delivery service or retention purge/redaction worker is configured here. There is no visual E2E test.
- manual checks: validate real role-limited browser access, export filtering, retention/legal-hold UX, provider credential rotation, Stripe refund event, external checkpoint comparison, and recovery procedure in nonproduction. Confirm workspace admins and legal owners approve privacy retention policy.
- explicitly unknown: audit event completeness under production concurrency, exact legal retention/deletion obligations by customer jurisdiction, whether all deployment roles use the audited membership-save path, whether historical PII should be redacted or retained, and whether operational backup/restore preserves independent checkpoints.

## NEXT

Do not treat the mandatory gate as PASS yet. Close the auth best-effort logging gap, add refund and role-change actor tests, run concurrency and tamper/delete drills against nonproduction PostgreSQL, configure external immutable checkpoints, and complete browser E2E plus backup/restore validation before declaring **PASS**.
