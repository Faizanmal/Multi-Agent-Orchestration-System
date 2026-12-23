# Weakness remediation notes

Updated 2026-12-10. This note records the changes made in response to the repository weakness review and the remaining limits.

## Authentication and browser tokens

- The frontend keeps the short-lived access JWT in page memory (`frontend/src/lib/access-token.ts`). Token reads do not fall back to browser storage.
- Browser login and OAuth callback exchanges request cookie transport. Refresh credentials are HttpOnly cookies; refresh endpoints validate the request origin and rotate the cookie without returning a refresh token in JSON.
- WebSockets now require an authenticated `POST /api/auth/websocket-ticket/` first. The returned random ticket expires in 30 seconds, is stored by SHA-256 digest in the cache, and is consumed once by the ASGI middleware. Raw access JWTs are no longer accepted in WebSocket query strings. Production must use the configured shared Redis cache; development's in-memory cache requires HTTP and ASGI to run in the same process.
- Cross-site deployments must set `AUTH_REFRESH_COOKIE_SAMESITE=None` only with HTTPS and explicit trusted origins. Same-site deployments should keep `Lax`.
- Residual risk: JavaScript executing in the page can still use the in-memory access token until it expires. XSS prevention and dependency hygiene remain necessary.

## Stale task recovery

First list candidates without changing rows:

```powershell
cd backend
python manage.py reconcile_stale_tasks --older-than-minutes 30
```

Inspect the worker state and effect ledger for one task before quarantining it. Bulk `--apply` is intentionally refused:

```powershell
python manage.py reconcile_stale_tasks --older-than-minutes 30 --apply --task-id <task-uuid>
```

Only a workspace admin (or superuser) can clear quarantine. Provide an incident, ticket, or ledger evidence reference. `no_effect` leaves the task failed for an explicit later retry; `effect_completed` marks it completed:

```powershell
python manage.py resolve_stale_task <task-uuid> --operator-email <admin-email> --evidence-ref <incident-or-ledger-reference> --resolution no_effect
```

Resolution writes an append-only audit event. An age threshold is only a candidate selector: it does not prove that a worker died or that an external effect did not occur.

## Artifact API

Authorized public API artifact metadata now reports whether the configured Django storage has bytes for that artifact. `GET /api/v1/artifacts/{id}/?content=1` returns only workspace/workflow-scoped stored content, caps downloads at 10 MiB, verifies the stored checksum when one is recorded, forces attachment download and `nosniff`, and disables caching. Artifacts without a storage key or backing bytes remain unavailable; no content is inferred from metadata.

## Build and local services

- The frontend Docker builder installs dev dependencies needed by Next/PostCSS; the standalone runtime stage still contains only the generated server output.
- CI now fails on `safety` or `pip-audit` errors rather than swallowing scanner failures.
- Root and dev Compose use the existing host Redis listener at `host.docker.internal:6382`; they do not create a competing Redis service. Root Compose defaults DEBUG off, requires secret/database values, and binds PostgreSQL to loopback.

## Verification

Commands run for these changes are recorded in the current completion note. Backend tests use `backend.ci_settings` (isolated SQLite and in-memory channels); they do not verify the configured production PostgreSQL/Redis topology. Docker Compose configuration was parsed with synthetic environment values. A Docker image build and production-network test remain deployment verification tasks.
