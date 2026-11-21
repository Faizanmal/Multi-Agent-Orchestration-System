# Baseline commands (Phase 02)

Run from repo root. Offline by default (empty provider keys).

## Backend

```powershell
.\scripts\run-backend-checks.ps1
.\scripts\run-backend-tests.ps1 -q
# or:
cd backend
$env:DJANGO_SETTINGS_MODULE='backend.ci_settings'
$env:SECRET_KEY='ci-test-secret-key-must-be-at-least-50-characters-long-12345'
$env:DEBUG='False'
.\.venv\Scripts\python.exe -m pytest -q
```

## Frontend

```powershell
.\scripts\run-frontend-checks.ps1
# typecheck (src only):
cd frontend
pnpm exec tsc --noEmit -p tsconfig.typecheck.json
```

## Known failures / soft gates

| Check | Expectation |
| --- | --- |
| `black --check` / `ruff` | May fail on legacy formatting — CI currently runs them; fix incrementally |
| `safety` / `pip-audit` | Soft (`\|\| true`) until allowlists curated |
| `performance-tests` | `continue-on-error: true`; validates Locust module import only |
| Playwright | **Not** introduced (Vitest + API tests cover baseline; E2E deferred) |
| Real provider smoke | Manual only; never default CI |

## Optional real-provider smoke (manual, secret-backed)

Do **not** run in CI. Requires real `GROQ_API_KEY` and human oversight. Not scripted in Phase 02.
