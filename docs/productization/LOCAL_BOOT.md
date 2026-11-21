# Local boot recipe (reproducible)

Verified on Windows during Phase 00. Prefer **PostgreSQL** for production parity; SQLite works after the `agents.0003` index fix.

## Prerequisites

- Python 3.13 (CI) / 3.11+ supported by project
- Node.js `>=22.10` + **pnpm 10** (`packageManager: pnpm@10.34.7`)
- Optional: Docker Desktop (daemon was **down** during Phase 00)
- Free ports: if `:8000` returns `nexus-titan-api`, use another port (e.g. `8001`)

## Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Set SECRET_KEY (>=50 chars). Set DEBUG=True only for local.
# Leave DATABASE_URL empty for SQLite, or set postgresql://...

$env:DJANGO_SETTINGS_MODULE='backend.settings'
$env:SECRET_KEY='dev-only-insecure-secret-key-change-me-before-launch-50chars'
$env:DEBUG='True'

.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001
```

### Smoke (executed)

```powershell
Invoke-WebRequest http://127.0.0.1:8001/health/
# expect 200 {"status":"healthy",...,"database":"connected",...}
Invoke-WebRequest http://127.0.0.1:8001/health/live/
Invoke-WebRequest http://127.0.0.1:8001/health/ready/
```

### Tests (CI-like)

```powershell
$env:DJANGO_SETTINGS_MODULE='backend.ci_settings'
$env:SECRET_KEY='ci-test-secret-key-must-be-at-least-50-characters-long-12345'
$env:DEBUG='False'
.\.venv\Scripts\python.exe -m pytest agents Multi_agents_cordination -q
# Phase 00: 10 passed
```

## Frontend

```powershell
cd frontend
pnpm install --frozen-lockfile
# optional frontend/.env.local:
# NEXT_PUBLIC_API_URL=http://127.0.0.1:8001
# NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8001
pnpm run lint
pnpm test
pnpm run build
pnpm run dev
```

**Known:** `pnpm exec tsc --noEmit` failed in Phase 00 on generated `.next/types` Prefetch/EnsureStatic; `next build` TypeScript step passed.

## Compose (not exercised — Docker daemon unavailable)

```powershell
docker compose up --build
```

Note: root `docker-compose.yml` sets `DEBUG=True` — unsuitable for shared/prod-like use.
