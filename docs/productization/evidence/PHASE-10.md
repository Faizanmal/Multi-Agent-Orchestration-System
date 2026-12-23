# PHASE: 10 / Approvals Inbox

**STATUS: IMPLEMENTED, ACCEPTANCE GATE NOT VERIFIED.** The inbox, approval-gated integration gateway, durable pause/resume path, and execution action are implemented. Automated backend tests, end-to-end scenarios, production database concurrency, and accessibility/device checks could not be completed in this environment, so mandatory PASS is not claimed.

## BASELINE

- commit: not captured.
- runtime: Windows, Python 3.13 and frontend dependencies present; backend `.venv` available.
- selected paths: `backend/orchestration_contracts/{models.py,views.py,effects.py,migrations/0002_approval_inbox.py,tests_approvals.py}`, `backend/api_integrations/{registry.py,views.py}`, `backend/agents/services/workflow_executor.py`, `backend/workflow_builder/{views.py,urls.py}`, `backend/notifications/{views.py,urls.py}`, `frontend/src/app/(dashboard)/approvals/page.tsx`, `frontend/src/lib/approvals-adapter.ts`, `frontend/src/lib/api.ts`.
- assumptions: stored `EffectIntent` rows are the trusted source for canonical action payload, connector, risk, scope, and digest. Approver eligibility derives from workspace membership and assignment.

## CHANGES

- files: approval inbox with workflow/risk/workspace/requester/deadline/connector/status filters, reviewer-only list scope, detail drawer, proposed action vs pre-action snapshot, high-risk confirmation, comments, assignment, revoke, audit history, safe homogeneous bulk approval, and deep-linked notifications. API decisions lock rows, require revision and digest, recalculate canonical SHA-256, enforce expiry/current state/single-intent/no-wildcard scope, and atomically persist decision, audit, effect status, and notification. Effect identity fields are immutable through model saves.
- migrations: `backend/orchestration_contracts/migrations/0002_approval_inbox.py` adds requester/risk/reason/snapshot/scope/connection/policy metadata, assignee/revision/comment, audit model, nullable system audit actor, and explicit approval statuses.
- API contracts: `GET /workflow-builder/api/approvals/` and `/{id}/`; `POST /open_for_review/` accepts only a persisted `effect_id`; `/{id}/decide|assign|revoke|comment|execute_approved/`; `/bulk_approve/`. Notifications use `/notifications/api/approval-inbox/` and `/{id}/read/`.
- execution gateway: `IntegrationToolRegistry.execute` allows explicitly read-like provider tool names and requires a durable owned workflow run for all other provider tools. Write calls persist immutable `EffectIntent` and approval rows and return `awaiting_approval` without contacting the provider. The run stores a pause checkpoint. A separately authorized reviewer can execute the exact approved connector/tool/payload once; duplicate calls fail after execution starts, and uncertain provider outcomes are marked `reconcile_needed` without automatic retry. Successful execution resumes after the paused node. Direct integration execution rejects write-capable tools.
- direct approved execution is separately confirmed in the inbox UI and records execution start/outcome in the append-only approval audit.
- UI routes: `/approvals`; notification links use `/approvals?approval={id}`.
- flags: none.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `\.venv\Scripts\python.exe -m compileall -q orchestration_contracts notifications` (from `backend`) | PASS | Syntax compilation exit code 0. |
| `\.venv\Scripts\python.exe -m compileall -q orchestration_contracts api_integrations agents\services\workflow_executor.py workflow_builder notifications` (from `backend`) | PASS | Latest syntax compilation exit code 0, including the approval execution gateway and run resume path. |
| `git diff --check` | PASS | No whitespace errors. Git reports expected LF-to-CRLF normalization warnings for the two new frontend files. |
| `frontend/node_modules/.bin/tsc.cmd --noEmit` (from `frontend`) | PASS | A pre-existing empty-array generic inference error in `SideDrawer.keyboard.test.tsx` was fixed by specifying the table row type; rerun exited 0. |
| `node eslint/bin/eslint.js --no-cache -- 'src/app/(dashboard)/approvals/page.tsx' src/lib/api.ts` (from `frontend`) | PASS | Exit 0, no warnings after moving initial inbox refresh to a timer callback. |
| Django test runner with an in-memory `ci_settings` module that omits only the `daphne` app, then runs `orchestration_contracts.tests_approvals`, `workflow_builder.tests_validation`, and `workflow_builder.tests_execution_filters` | PASS | 21 tests passed, including durable run pause, separate review, exactly-once effect execution, resume after the effect node, direct-route write blocking, and duplicate execution rejection. Standard startup hangs while importing Daphne's asyncio socketpair on this Windows host. |
| Django `makemigrations orchestration_contracts workflow_builder --check --dry-run --skip-checks` with regular settings and `daphne` omitted for setup | PASS | “No changes detected” for both apps. |

- browser proof: not run; no mobile or screen-reader review completed. The execution button is offered only for granted approvals and has a separate confirmation prompt.
- test executed vs suggested: Python compilation, diff check, lint, TypeScript, 21 backend tests across approval, workflow validation, and run filtering, and migration drift check executed. Browser E2E scenarios remain unverified.

## SECURITY

- authz/tenant tests: inbox scopes by eligible `admin`/`member` workspace memberships; assigned requests are limited to assignee or workspace admin; foreign users receive no object. Decision endpoints recheck membership/assignment, expiry, revision, digest, effect state, and live mode. The related API tests passed in the in-memory backend suite.
- threat mitigations: clients submit only persisted intent IDs and decision metadata; action payload is read from immutable server records. Canonical SHA-256 is recomputed before approval. High-risk/destructive approvals require explicit confirmation. Bulk approval independently checks each intent is low-risk, live, single-intent, homogeneous by workspace/connector/method, unexpired, digest-valid, and non-wildcard. Audit records actor, decision, time, digest, policy version, connection reference, revision, and comment. Display redacts credential-like keys, email, bearer token, phone, and SSN fields.
- remaining risks: read-only classification uses provider tool name prefixes and must be reviewed when new provider tools are added; unknown names fail closed as writes. Tool calls made by separate scheduled-automation paths should be reviewed to ensure they do not bypass `IntegrationToolRegistry`. In-app notifications are stored durably and deep-linked; email/push delivery is not implemented. `EffectIntent.save()` immutability can be bypassed by direct queryset updates or database administration. Policy version is recorded but not re-evaluated against a live policy service. A process crash after marking an effect `executing` requires manual reconciliation; no automatic retry is allowed.

## OPERATIONS

- deployment: deploy backend and frontend together; ensure notification and orchestration apps are installed and migrations are applied.
- migration: run `python manage.py migrate` in staging; verify migration 0002 and notification deep links.
- rollback: roll back UI/API code first. Reverse orchestration migration 0002 only after preserving approval/audit history; export or back up those rows before dropping fields/tables.
- monitoring: track stale-digest/revision conflicts, expired intents, notification creation failures, bulk-approval rejection reasons, and requests without an eligible reviewer.

## UNVERIFIED

- environmental restrictions: normal Django startup stalls inside Daphne's import of asyncio socketpair on this Windows host. Tests and migration drift check passed with Daphne omitted from a transient settings module; no project settings were changed for the workaround. An initial test attempt correctly failed because no strong `SECRET_KEY` was set; successful test runs used an ephemeral local-only key.
- dependencies: deployment DB must support transaction row locks for true concurrent approver races; SQLite test backend cannot establish production locking semantics.
- manual checks: live E2E for successful, provider failure, approval pause/execute/resume, unauthorized roles, refresh/reconnect, concurrent approver race on production DB, unauthorized/expired stale UI, mobile and screen-reader flow, baseline-unavailable comparison, notification consumption, external notification delivery, and connector-specific policy validation.

## NEXT

Do not mark the mandatory acceptance gate PASS until the E2E scenarios, migration check, production database concurrency behavior, and accessibility review pass. The inbox distinguishes approved from verified/consumed by effect status and audit trail; ambiguous provider outcomes remain `reconcile_needed`.
