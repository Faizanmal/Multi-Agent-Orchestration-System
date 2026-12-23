# PHASE: 30 / Final Launch Readiness

**Assessment date:** 2026-11-28

**STATUS:** NO-GO

## BASELINE

- commit: `5af492b`; working tree includes extensive pre-existing Phase 08–29 changes.
- runtime: Windows; Python 3.13; Django backend; Next.js frontend; in-memory SQLite for focused backend tests.
- selected paths: `backend/agents/models.py`; auth, document, orchestration, replay, billing and notification modules; `frontend/src/app/page.tsx`; `frontend/src/app/(dashboard)/getting-started/page.tsx`; `frontend/e2e/`; deployment, restore and legal runbooks; `docs/productization/LAUNCH_DECISION.md`.
- assumptions: only synthetic/local verification is authorized in this workspace. No staging URL, deployment identity, Stripe test session, or named risk approver was available. No secrets were read or printed.

## CHANGES

- files:
  - `backend/agents/models.py`: register the existing collaboration models in Django's app registry and add a default-false `Task.effect_reconciliation_required` safety latch.
  - `backend/agents/migrations/0007_task_effect_reconciliation_required.py`: additive migration for the safety latch.
  - `backend/agents/management/commands/reconcile_stale_tasks.py`: dry-run-first operator command; `--apply` fails and quarantines stale in-progress tasks, preserving prior output and marking ambiguous effect outcomes for reconciliation. It never retries work.
  - `backend/agents/serializers.py` and `backend/agents/views.py`: make the latch read-only to clients and reject transitions back to pending/in-progress.
  - `backend/agents/tests_stale_task_reconciliation.py`: cover dry run, quarantine, retry rejection, and read-only latch.
  - `frontend/src/components/tasks/AdvancedTaskManager.tsx`: show the uncertain-effect warning and disable ordinary retry for quarantined work.
  - `backend/agents/models.py`: register the existing collaboration models in Django's app registry. Before this fix, migration autodetection proposed dropping collaboration tables because their model module was not imported.
  - `frontend/src/app/page.tsx`: label the page as a limited beta, remove the unqualified “recover from failures” and “safely update” promise, state deployment limits, and label workspace creation as beta.
  - `frontend/src/app/(dashboard)/getting-started/page.tsx`: label onboarding as beta and describe recovery/integration limitations.
  - `docs/productization/LAUNCH_DECISION.md`: publish NO-GO, blockers with severity/owner/action, capability matrix, rollback protocol, and evidence-driven 30/60/90-day roadmap.
  - `docs/productization/evidence/PHASE-30.md`: this evidence report using `templates/PHASE_REPORT_TEMPLATE.md`.
- migrations: added a non-nullable boolean with default `false`; test database applied migration `agents.0007_task_effect_reconciliation_required`. Production/staging migration has not run.
- API contracts: task representation now includes a read-only `effect_reconciliation_required` boolean; updates attempting to reset quarantined tasks are rejected.
- UI routes: public landing page and authenticated getting-started page now carry beta and capability caveats.
- flags: no production flag changes; no deployment access was available.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `$env:DATABASE_URL='sqlite:///:memory:'; python -u -c "import sys,runpy; import backend.settings as s; s.INSTALLED_APPS=[app for app in s.INSTALLED_APPS if app!='daphne']; sys.argv=['manage.py','makemigrations','--check','--dry-run','--skip-checks']; runpy.run_path('manage.py',run_name='__main__')"` (cwd `backend/`, all apps) | PASS | After model registration: `No changes detected`. The earlier run proposed deletion of seven collaboration models/tables; no destructive migration was applied. |
| Focused Phase 29 safety rerun with `python -u -c` Django bootstrap and a restricted URLConf (cwd `backend/`) | PASS | 10 tests passed: all product-control tests plus pending-approval pause, in-flight replay cancellation, and replay zero-write proof. SQLite in-memory; configured Redis at port 6382 was inaccessible to the sandbox and not needed by these tests. |
| Broad local risk suites: `authentication.tests_token_lifecycle`, `authentication.tests_oauth_state`, `authentication.tests_audit_stream`, `orchestration_contracts.tests_policy`, `orchestration_contracts.tests_effect_diff`, `orchestration_contracts.tests_release_gates`, `workflow_builder.tests_document_workflow`, `workflow_builder.tests_public_demo` | PASS (1 skipped) | 44 tests executed: 43 passed, one document-PDF test skipped because `pypdf` is not installed in this runtime. First attempt had two harness 404 errors because the temporary URLConf omitted `/policy/api/`; corrected URLConf run passed. No live connectors or writes. |
| Same focused Django test command without `SECURE_SSL_REDIRECT=False` | FAIL / invalid harness | Four assertions received HTTP 301 from the environment's HTTPS redirect before reaching API views. Re-running with CI-style `SECURE_SSL_REDIRECT=False` passed; the initial result is not a product failure. |
| `node node_modules/vitest/vitest.mjs run` (cwd `frontend/`) | PASS | 15 files, 46 tests passed. |
| `node node_modules/@playwright/test/cli.js test --list` (cwd `frontend/`) | PASS | Discovers six desktop/mobile tests. Test discovery is not browser execution. |
| `node node_modules/.pnpm/eslint@9.39.5_jiti@2.7.0/node_modules/eslint/bin/eslint.js 'src/app/page.tsx' 'src/app/(dashboard)/getting-started/page.tsx'` (cwd `frontend/`) | PASS | Exit code 0 for edited pages. |
| `python -m compileall -q backend/agents/models.py` and repeated `python -m py_compile backend/agents/models.py` | PASS | Both syntax checks completed with exit code 0. |
| `git diff --check -- backend/agents/models.py frontend/src/app/page.tsx 'frontend/src/app/(dashboard)/getting-started/page.tsx'` | PASS | No whitespace errors; Git reports expected line-ending normalization warnings. |
| `python -u manage.py check` (cwd `backend/`) | FAIL / environment | Full root URL checks stop while importing `agents.services.audio_service`: `ModuleNotFoundError: speech_recognition`. The package is declared in `backend/requirements.txt` but is absent from this Python environment; install project dependencies in controlled CI/staging and rerun. |
| `python -u -c "... DiscoverRunner(...).run_tests(['agents.tests_stale_task_reconciliation'])"` with in-memory SQLite and empty test URLConf (cwd `backend/`) | PASS | 3 tests passed. Full test DB applied `agents.0007_task_effect_reconciliation_required`. Covers dry-run nonmutation, apply quarantine without retry, and serializer rejection of retry attempts and client latch clearing. |
| `$env:DATABASE_URL='sqlite:///:memory:'; python -u -c "import sys,runpy; import backend.settings as s; s.INSTALLED_APPS=[app for app in s.INSTALLED_APPS if app!='daphne']; sys.argv=['manage.py','makemigrations','--check','--dry-run','--skip-checks']; runpy.run_path('manage.py',run_name='__main__')"` (cwd `backend/`) | PASS | `No changes detected` after adding the safety latch migration. |
| `python -m py_compile agents/models.py agents/serializers.py agents/views.py agents/management/commands/reconcile_stale_tasks.py agents/tests_stale_task_reconciliation.py agents/migrations/0007_task_effect_reconciliation_required.py` (cwd `backend/`) | PASS | All changed Python files compile. |
| `node node_modules/eslint/bin/eslint.js src/components/tasks/AdvancedTaskManager.tsx` (cwd `frontend/`) | PASS | Exit code 0 for task recovery UI. |
| `./scripts/smoke-health.ps1` | FAIL / unavailable service | Cannot connect to `http://127.0.0.1:8001`; no backend was listening. |
| `Invoke-WebRequest http://127.0.0.1:8001/health/ready/ -TimeoutSec 4` | BLOCKED / no listener | Socket access was denied by the sandbox at `127.0.0.1:8001`; no local backend process was listening. No public/staging URL was configured. |
| `docker info --format 'DockerEngine={{.ServerVersion}}'` | BLOCKED | Docker client cannot access the Docker Engine named pipe in this environment. |
| `docker info --format 'DockerEngine={{.ServerVersion}}'` (repeat) | BLOCKED | Current check again returned permission denied for `npipe:////./pipe/dockerDesktopLinuxEngine`. |
| `Get-Command docker,gcloud,pnpm,node,python -ErrorAction SilentlyContinue | Select-Object Name,Source; Get-ChildItem Env: | Where-Object { $_.Name -match '^(E2E_|NEXT_PUBLIC_API_URL|DATABASE_URL|GOOGLE_CLOUD_PROJECT|CLOUD_RUN|STRIPE_)' } | Select-Object -ExpandProperty Name; Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 3000,3001,8000,8001,6382 } | Select-Object LocalAddress,LocalPort,OwningProcess` | BLOCKED / none configured | No app service listener, staging target, or public endpoint was available. `gcloud` was not found. No external API or webhook health probe was possible. |

The local Django test commands used these exact PowerShell invocations from `backend/`. Both used synthetic fixtures, SQLite in-memory, and a restricted temporary URLConf. The first run included all product-control tests and the explicit approval/replay kill-switch and zero-write checks; the broader run included the auth, policy, effect-diff, regression-gate, document, and public-demo suites.

```powershell
$env:REDIS_URL='redis://127.0.0.1:6382/0'; $env:DATABASE_URL='sqlite:///:memory:'; $env:DISABLE_AUTOMATION_SCHEDULER='1'; python -u -c "import sys,runpy,types; import backend.settings as s; s.INSTALLED_APPS=[app for app in s.INSTALLED_APPS if app!='daphne']; import django; django.setup(); from django.urls import include,path; from django.conf import settings; u=types.ModuleType('phase30_urls'); u.urlpatterns=[path('product/api/',include('orchestration_contracts.product_urls')),path('workflow-builder/',include('workflow_builder.urls')),path('api-integrations/api/',include('api_integrations.urls'))]; sys.modules['phase30_urls']=u; settings.ROOT_URLCONF='phase30_urls'; settings.APPEND_SLASH=False; settings.SECURE_SSL_REDIRECT=False; sys.argv=['manage.py','test','orchestration_contracts.tests_product_control','orchestration_contracts.tests_approvals.ApprovalInboxTests.test_policy_kill_switch_blocks_pending_approval','orchestration_contracts.tests_replay_jobs.ReplayJobTests.test_replay_kill_switch_cancels_inflight_job_safely','orchestration_contracts.tests_replay_jobs.ReplayJobTests.test_write_tool_is_proposed_and_zero_adapter_calls','--verbosity','1','--noinput']; runpy.run_path('manage.py',run_name='__main__')"
$env:REDIS_URL='redis://127.0.0.1:6382/0'; $env:DATABASE_URL='sqlite:///:memory:'; $env:DISABLE_AUTOMATION_SCHEDULER='1'; python -u -c "import sys,runpy,types; import backend.settings as s; s.INSTALLED_APPS=[app for app in s.INSTALLED_APPS if app!='daphne']; import django; django.setup(); from django.urls import include,path; from django.conf import settings; u=types.ModuleType('phase30_security_urls'); u.urlpatterns=[path('product/api/',include('orchestration_contracts.product_urls')),path('policy/api/',include('orchestration_contracts.policy_urls')),path('workflow-builder/',include('workflow_builder.urls')),path('api-integrations/api/',include('api_integrations.urls')),path('api/auth/',include('authentication.urls'))]; sys.modules['phase30_security_urls']=u; settings.ROOT_URLCONF='phase30_security_urls'; settings.APPEND_SLASH=False; settings.SECURE_SSL_REDIRECT=False; sys.argv=['manage.py','test','authentication.tests_token_lifecycle','authentication.tests_oauth_state','authentication.tests_audit_stream','orchestration_contracts.tests_policy','orchestration_contracts.tests_effect_diff','orchestration_contracts.tests_release_gates','workflow_builder.tests_document_workflow','workflow_builder.tests_public_demo','--verbosity','1','--noinput']; runpy.run_path('manage.py',run_name='__main__')"
$env:DATABASE_URL='sqlite:///:memory:'; $env:DJANGO_SETTINGS_MODULE='backend.settings'; python -u -c "import sys,types; from django.conf import settings; settings.INSTALLED_APPS=[app for app in settings.INSTALLED_APPS if app!='daphne']; import django; django.setup(); from django.urls import path; u=types.ModuleType('empty_test_urls'); u.urlpatterns=[]; sys.modules[u.__name__]=u; settings.ROOT_URLCONF=u.__name__; from django.test.runner import DiscoverRunner; raise SystemExit(bool(DiscoverRunner(verbosity=1,interactive=False).run_tests(['agents.tests_stale_task_reconciliation'])))"
node node_modules/vitest/vitest.mjs run
```

- browser proof: not run. Playwright discovers tests, but the frontend/backend are not running and no allowlisted staging target was supplied. Therefore no independent browser walkthrough, synthetic screenshots, or browser trace is claimed.
- test executed vs suggested: current local evidence includes a 10-test kill-switch/replay zero-write suite, a 44-test targeted auth/policy/diff/release-gate/document/demo suite (43 passed, one PDF test skipped because `pypdf` is absent), all 46 frontend unit tests, and 3 new stale-task quarantine tests. Did not run the persisted Playwright journeys, full route/security suite, live WebSocket, worker-kill recovery, test-Stripe lifecycle, notification delivery, or a public endpoint/webhook probe. Prior Phase 21 and Phase 25 evidence records broader local coverage and its remaining gaps; that historical evidence is not represented as a current staging pass.

## SECURITY

- authz/tenant tests: focused Phase 29 event attribution/flag tests pass locally. Phase 21's coverage matrix still marks exhaustive route-by-route tenant coverage incomplete and live WebSocket group isolation unverified. No two-tenant staging sweep was performed.
- threat mitigations: no external writes or charges were initiated; synthetic/local DB used; no secrets were opened; backend replay remains write-denied in existing tests; collaboration models are now registered so migration autodetection no longer proposes deleting their tables; stale in-progress tasks are quarantined and ordinary UI/API retry is blocked because an external effect may already have occurred; beta site copy no longer promises general automated recovery or safe deployment behavior.
- remaining risks: cross-tenant leakage on untested routes, live websocket auth, irreversible data loss due to untested backup/restore, duplicate external effects after worker loss, real billing anomalies, notification loss, support/privacy contact and retention facts, and unresolved legal review. Owners and concrete closure actions are in `docs/productization/LAUNCH_DECISION.md`.

## OPERATIONS

- deployment: **none**. Local checks do not establish secret IAM, log redaction in deployed CI, migration compatibility, request/websocket auth at the edge, notification delivery, support readiness, or external health.
- migration: local test DB successfully applied the additive task reconciliation migration; full local autodetection reports no drift. Run the candidate migration job on staging, inspect its plan, and compare schema state before traffic shift.
- rollback: do not deploy while NO-GO. If a later canary triggers a stop condition, disable risky backend features, revoke affected provider credentials, and route to the last healthy revision. Preserve additive schema and audit evidence. Restore only into a verified isolated database first; do not reverse migrations or overwrite production as a routine rollback.
- monitoring: before invite-only, schedule and monitor the stale-task dry run, review quarantine counts, configure queue age and stuck run reconciliation, provider errors, completion integrity, billing discrepancy, webhook delivery, auth denials, and external alert routing. The command is not scheduled automatically. Do not treat proposed SLOs as measured.

## UNVERIFIED

- environmental restrictions: no local service listeners, staging/public endpoint, Docker Engine access, or `gcloud`; root Django check cannot import the declared but not installed `speech_recognition` dependency in this Python environment.
- dependencies: browser binary/runtime and controlled account provisioning not used; real Stripe, mail/notification provider, secret manager, managed Postgres/Redis, backup bucket, and webhook signing environment were unavailable.
- manual checks: independent signup/auth/workspace-role browser walkthrough; document/approval/recovery/replay/diff/regression/limits/payment persisted flow; cross-tenant and live WebSocket sweep; worker termination and effect-ledger reconciliation; verify `reconcile_stale_tasks` against staging run/effect records; backup/PITR restore; secret rotation/IAM and log review; notification delivery; legal sign-off; deletion/backup expiry; support contact; outside-network API/webhook health.
- risk acceptance: no named person accepted residual risk or approved an exception. Role-based owners are listed in the launch decision and must be assigned before any staged release.

## NEXT

- Mandatory gate: **NO-GO**. Close all P0 blockers in `docs/productization/LAUNCH_DECISION.md`, attach independent staging evidence, then reassess for invite-only. Public launch remains blocked until every launch-blocking requirement passes and residual risk has a named, documented approver.

