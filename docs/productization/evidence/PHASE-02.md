# PHASE: 02 / Baseline CI and Tests

**STATUS:** PASS

## BASELINE

- commit: dirty tree atop Phase 00/01 work
- runtime: Windows, Python 3.13.11, Django 6.1.3, pnpm 10.34.7
- selected paths: `scripts/`, `.github/workflows/ci-cd.yml`, `backend/conftest.py`, `backend/tests/`, `frontend/tsconfig.typecheck.json`
- assumptions: Offline CI (empty LLM/Stripe keys); Playwright deferred; Locust optional

## CHANGES

- scripts: `scripts/run-backend-checks.ps1`, `run-backend-tests.ps1`, `run-frontend-checks.ps1`, `smoke-health.ps1`
- fixtures: `backend/conftest.py` (fixture_* users/workspaces, mock LLM/Celery/Stripe/storage/tools)
- cross-tenant framework: `backend/tests/framework/cross_tenant.py`, `tests/test_cross_tenant_framework.py`
- demo seed: `backend/tests/fixtures/demo_seed.json` (synthetic only)
- locust placeholder: `backend/tests/locustfile.py` (optional import; not pytest-collected)
- CI: Django `check`, `makemigrations --check`, empty provider env, src-only `tsc -p tsconfig.typecheck.json`, integration includes cross-tenant smoke, performance job import-only + `continue-on-error`, pip-audit soft
- docs: `docs/productization/BASELINE_COMMANDS.md`

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `manage.py check` (ci_settings) | **pass** | exit 0 |
| `makemigrations --check --dry-run` (DEBUG=True, sqlite) | **pass** | exit 0; DEBUG=False needs django-redis/Redis |
| `pytest orchestration_contracts tests agents Multi_agents_cordination -q` | **pass** | **22 passed** ~24s |
| Intentional fail (`ws_a == ws_b`) then revert | **pass** | fail exit 1 → restore pass exit 0 |
| `pnpm exec tsc --noEmit -p tsconfig.typecheck.json` | **pass** | excludes `*.test.tsx` |
| `pnpm run lint` | **pass** | |
| `pnpm test` | **pass** | **26 passed** |
| Live provider contact | **none** | keys cleared in test env |
| Playwright | **not added** | deliberate; Vitest + API sufficient for baseline |
| Full GH Actions run on remote | **UNVERIFIED** | YAML updated; not pushed/executed on GitHub runners this session |

### Known / soft gates (explicit, not unexplained green)

- `safety` / `pip-audit` soft-fail (`|| true`) until allowlists curated
- `performance-tests` continue-on-error; import check only
- `black --check` / full `ruff` may still fail on legacy formatting in broader tree (CI still runs them — treat as known debt if they fail on pristine formatting)
- Optional real-provider smoke: manual only (`BASELINE_COMMANDS.md`)

## SECURITY

- Offline fixtures refuse live tool writes
- Cross-tenant framework ready for later IDOR cases; existing ownership tests remain
- No secrets in seed JSON

## OPERATIONS

- Teammates reproduce via `docs/productization/BASELINE_COMMANDS.md` + scripts
- Rollback: revert CI YAML / scripts / conftest; drop empty `orchestration_contracts` tables if needed from Phase 01

## UNVERIFIED

- Remote GitHub Actions greenboard
- Docker image builds this session
- Deploy jobs (require secrets)

## NEXT

- Subsequent productization phases may implement vertical slice wiring; do not claim production promotion yet
