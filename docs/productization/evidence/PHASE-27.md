# PHASE: 27 / API SDK Developer Experience

**STATUS:** PARTIAL

## BASELINE

- commit: Not recorded; workspace contains ongoing Phase 18–26 changes.
- runtime: Windows PowerShell, Python 3.13, Django, SQLite in-memory test database; Redis configured as `127.0.0.1:6382`.
- selected paths: `backend/public_api/`, `backend/authentication/`, `backend/orchestration_contracts/`, `sdk/python/`, `docs/productization/`, `frontend/src/app/(dashboard)/settings/page.tsx`.
- assumptions: Public API v1 uses bearer workspace developer keys; authenticated workspace-admin session manages keys and webhook subscriptions. Workflow ownership remains user-scoped, so keys also hold an explicit workflow ID allowlist.

## CHANGES

- files:
  - `backend/public_api/__init__.py`
  - `backend/public_api/apps.py`
  - `backend/public_api/models.py`
  - `backend/public_api/authentication.py`
  - `backend/public_api/permissions.py`
  - `backend/public_api/throttling.py`
  - `backend/public_api/errors.py`
  - `backend/public_api/keys.py`
  - `backend/public_api/views.py`
  - `backend/public_api/api_urls.py`
  - `backend/public_api/urls.py`
  - `backend/public_api/webhooks.py`
  - `backend/public_api/webhook_service.py`
  - `backend/public_api/tasks.py`
  - `backend/public_api/tests.py`
  - `backend/public_api/migrations/0001_public_api_credentials_and_webhooks.py`
  - `backend/backend/settings.py`
  - `backend/backend/urls.py`
  - `backend/authentication/views.py`
  - `backend/authentication/migrations/0008_retire_raw_legacy_api_keys.py`
  - `backend/orchestration_contracts/run_events.py`
  - `backend/orchestration_contracts/views.py`
  - `sdk/python/maos_sdk/__init__.py`
  - `sdk/python/maos_sdk/client.py`
  - `sdk/python/tests/test_client.py`
  - `docs/productization/openapi-v1.yaml`
  - `docs/productization/API-QUICKSTART-PHASE-27.md`
  - `frontend/src/app/(dashboard)/settings/page.tsx`
- migrations: Adds hash-only scoped developer credentials, webhook subscription/delivery state, and durable run dispatch outbox. A data migration deactivates old account-wide keys and overwrites their raw key strings with non-secret tombstones. The raw values are intentionally not recoverable.
- API contracts: `/api/v1/` supports allowlisted workflow/version listing, paginated run/event inspection, async run submission, authorized approvals and decisions, artifact metadata, and authorized run comparison. Requests use stable idempotency keys; async creation returns `202` and a durable run ID. Errors use `{error:{code,message}}`. `X-API-Version` is returned and configurable deprecation/sunset headers are supported.
- UI routes: Retired the legacy raw-key create/list UI and replaced it with workspace-scoped developer-key guidance linking to the API quickstart.
- flags: `PUBLIC_API_V1_DEPRECATED_AT` and `PUBLIC_API_V1_SUNSET_AT`; rate limit default 60 requests/min/key and ceiling 600.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m compileall -q backend/public_api backend/backend/settings.py backend/backend/urls.py backend/authentication/views.py backend/authentication/migrations/0008_retire_raw_legacy_api_keys.py backend/orchestration_contracts/run_events.py backend/orchestration_contracts/views.py sdk/python/maos_sdk sdk/python/tests` | PASS | Python syntax compilation completed after final edits. |
| Isolated Django test command (11 `public_api.tests` cases; see invocation in release notes below) | PASS | Migrations applied in disposable SQLite test DB; 11 tests passed. Includes scope, pagination, async/idempotency conflict/retry, cross-workspace hiding, membership removal, key hash/create/rotate/revoke, legacy route retirement, webhook intent isolation and OpenAPI snapshot checks. The runner uses actual Public API and authentication URL modules. |
| `$env:PYTHONPATH='sdk/python'; python -m unittest discover -s sdk/python/tests -v` | PASS | 4 standard-library SDK tests passed, including async acceptance, bounded timeout, stable errors, HMAC and replay-window validation. |
| `python manage.py makemigrations --check --dry-run --skip-checks public_api` | PASS | No changes detected for `public_api`; `--skip-checks` was required because the full project URL check imports an unrelated missing optional package. |
| `git diff --check -- backend/public_api backend/backend/settings.py backend/backend/urls.py backend/authentication/views.py backend/authentication/migrations/0008_retire_raw_legacy_api_keys.py backend/orchestration_contracts/run_events.py backend/orchestration_contracts/views.py 'frontend/src/app/(dashboard)/settings/page.tsx' docs/productization/API-QUICKSTART-PHASE-27.md docs/productization/evidence/PHASE-27.md sdk/python` | PASS | No whitespace errors in tracked Phase 27 changes. |
| `node 'node_modules/.pnpm/eslint@9.39.5_jiti@2.7.0/node_modules/eslint/bin/eslint.js' 'src/app/(dashboard)/settings/page.tsx'` | PASS | Local ESLint completed with no warnings after cleanup. `pnpm exec` was separately blocked because it tried to download `@pnpm/exe`. |
| `python manage.py test public_api.tests` with default project URLconf | BLOCKED | Full URL checks import `speech_recognition`, which is absent from this environment. The focused test run succeeded with an isolated URLconf containing the same API and authentication routes. |
| `call_command('spectacular', urlconf='public_api.api_urls', file='../docs/productization/openapi-v1.generated.yaml', validate=True)` | PARTIAL | Command exited successfully but schema generation logged 44 errors/12 warnings: APIViews lack serializer annotations and the custom bearer authenticator lacks an OpenAPI authentication extension. The checked-in hand-authored OpenAPI contract is the published snapshot; generated file was removed. Runtime generated schema is not yet a complete contract. |

- browser proof: Not run. No public deployment host or browser E2E was available for this API integration task.
- test executed vs suggested: Backend focused suite and SDK suite executed with fake users, workspaces, workflows, and payloads. No live connector writes, real webhook endpoint, provider, billing service, or production credential was used. Network restrictions prevented confirming Redis connectivity on 6382.

The backend suite used this PowerShell invocation from `backend/` to bypass unrelated optional URL imports while retaining the actual Public API and authentication routes:

```powershell
$env:REDIS_URL='redis://127.0.0.1:6382/0'
$env:DATABASE_URL='sqlite:///:memory:'
$env:DISABLE_AUTOMATION_SCHEDULER='1'
python -u -c "import sys,runpy,types; import backend.settings as s; s.INSTALLED_APPS=[app for app in s.INSTALLED_APPS if app!='daphne']; import django; django.setup(); from django.urls import include,path; from django.conf import settings; u=types.ModuleType('phase27_test_urls'); u.urlpatterns=[path('',include('public_api.urls')),path('api/auth/',include('authentication.urls'))]; sys.modules['phase27_test_urls']=u; settings.ROOT_URLCONF='phase27_test_urls'; sys.argv=['manage.py','test','public_api.tests','--verbosity','1','--noinput']; runpy.run_path('manage.py',run_name='__main__')"
```

## SECURITY

- authz/tenant tests: API keys are scoped to one workspace, explicit capabilities, and workflows owned by their creator. Each request rechecks active key, active creator, expiry, current workspace role, capability scope, and tenant/resource filtering. Admin-only endpoints create/list/rotate/revoke keys and manage webhooks. Approval decisions delegate to the existing approval gateway. Test covers cross-workspace run hiding and access removal after membership revocation.
- threat mitigations: Credentials use a prefix plus random secret and store only SHA-256 hash; raw value is returned once. Legacy account-wide route returns 410 and migration deactivates/overwrites old raw strings. Rate limiting keys on the server credential ID and fails closed on cache errors. Run idempotency is keyed by credential plus hashed request header; identical retries reuse the deterministic run ID while changed workflow/version/input returns 409. Durable run outbox retries broker dispatch. Webhook payload is minimal; endpoint verification uses a one-time challenge and outbound egress allowlist; deliveries use HMAC-SHA256, timestamp, event ID, deduplication key, bounded retries, and sanitized logs.
- remaining risks: The runtime OpenAPI generator still emits incomplete operation/auth schemas. Webhook delivery/endpoint verification has no live or end-to-end test; actual allowlist and signing-key rotation procedures need deployment validation. Cache-backed throttling is only distributed when the production Redis cache is configured and reachable. Artifact API provides authorized metadata/checksum only (`content_available: false`); there is no generic binary artifact retrieval. Rate behavior was not verified across multiple workers. API key management is an authenticated API, not a polished in-app workspace-key manager. Approval lifecycle and cross-tenant key isolation need staging integration coverage.

## OPERATIONS

- deployment: Not deployed. Configure Redis cache/broker with the provided deployment URL (the user's configured local port is 6382, not 6379), validate egress allowlists, run the migrations, then issue keys only in the intended workspace. Do not expose Redis publicly.
- migration: Apply `authentication.0008_retire_raw_legacy_api_keys` and `public_api.0001_public_api_credentials_and_webhooks` with the normal migration gate. The test database applied both migration sets successfully. The auth data cleanup intentionally invalidates legacy raw keys.
- rollback: Disable `/api/v1/` and developer-key/webhook management routes with a release rollback or routing flag. Do not restore legacy raw credentials from backup; users must issue replacements. Schema rollback is conventional only after new writers are disabled. The legacy key cleanup is irreversible by design; restore of the old DB would reintroduce credentials and must be followed by key retirement again.
- monitoring: Track API 401/403/409/429 rates, idempotency conflicts, run outbox age/attempts, webhook delivery attempt and failure counts, and endpoint verification denials. Audit records cover key create/rotate/revoke and webhook creation/verification; do not log raw keys, signing secrets, full input, or webhook response bodies.

## UNVERIFIED

- environmental restrictions: Redis at `127.0.0.1:6382` rejected test connections under the local sandbox; Django was configured for SQLite in-memory so data access remained local. npm registry was unreachable. No deployment credentials/host supplied for this phase.
- dependencies: Full test URL checks require missing optional `speech_recognition`; pnpm's package-manager shim attempted a network fetch. Django test logger also reported Redis unavailable. Browser lint/build, OpenAPI generation quality, production DB migration, and multi-worker throttle fairness remain unchecked.
- manual checks: Fresh-environment quickstart time-to-success, API deprecation behavior against a deployed server, session expiry/revocation, real signed webhook replay/dedup, approval gateway role matrix, binary artifact access (not implemented), and webhook retry recovery after worker restart.
- unknowns: Production key issuance inventory, Redis cache topology, egress allowlist values, webhook key rotation/retention policy, stable public artifact access strategy, SDK packaging/release destination, generated OpenAPI schema ownership, public API version support/deprecation calendar, and SLO thresholds are not established.

## NEXT

- mandatory acceptance gate: **NOT PASS**. The v1 API and Python SDK exist and the focused contract suites pass, but generated OpenAPI completeness, real staging webhook/retry checks, browser UI validation, deployment/Redis verification, and binary artifact retrieval remain incomplete. Do not claim a developer integration can be completed in under an hour until a fresh sandbox quickstart is timed and verified.
- next phase only if mandatory gate satisfied: No promotion. Resolve OpenAPI serializer/security extension warnings, validate Redis and migration in staging, add end-to-end webhook and approval contracts, and time the quickstart before marking PASS.
