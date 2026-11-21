# 01_ENGINEERING_RULES

Non-negotiable engineering standards

## Repository conventions

Inspect frontend/package.json, lockfiles, Django settings, migrations, Celery config, ASGI routing and CI before selecting commands. The inspected package declares pnpm 10; use Corepack/pnpm if lockfile confirms it. Verify minimum supported Node/Python versions in current source and CI; do not rely on stale README examples.

## Domain & database

PostgreSQL is the production transactional source of truth for runs, approvals, effects, audit and usage. Redis can be cache/pub-sub/broker, never the only source for business-critical state.

Every tenant-owned row has a valid tenant/workspace scope. Foreign keys and unique constraints prevent cross-tenant references; service-layer queries must include workspace filters. Determine whether existing tables need backfill; supply rehearsed migrations and a rollback path.

Use versioned immutable workflow snapshots for runs; use explicit state machines and atomic transitions. Never delete authoritative run history when an async task retries.

Exactly-once network side effects are not generally guaranteed; ensure at-least-once execution is safe via unique idempotency keys, durable effect status, provider reconciliation, and an outbox/inbox strategy.

All timestamps UTC at rest; timezone formatting at UI boundaries.

## API & permissions

DRF authentication/authorization: object-level checks; negative tests for IDs from other tenants. Verify role membership fresh or via short-lived invalidatable grants.

WebSocket scopes, event subscriptions, file download URLs, tool callbacks, task triggers and cached lookups require independent authorization, not trust in browser-supplied workspace IDs.

Use explicit schemas (DRF serializers/OpenAPI + frontend types). Validate in both backend and UI, with backend authoritative.

Cursor-based pagination on potentially large lists; consistent error envelopes, request IDs, bounded rate limits.

## Agent/tool safety

The model can request actions; an authenticated policy layer authorizes and validates typed tool inputs. Require approval for consequential effects, add per-workspace connection allowlists and least-privilege scopes.

Detect prompt injection by trust boundaries and restrict execution, not just by asking an LLM to ignore malicious text. Prevent SSRF, command execution abuse, zip bombs, path traversal, malicious file types and uncontrolled egress.

Replay/simulation must never invoke a live write tool as fallback. Unsupported effect types fail closed with visible reasons.

Keep secrets server-side, encrypted with key management/rotation, scoped to integration and workspace. Never expose to LLMs unless the tool gateway necessarily injects a credential into a narrowly authorized call.

## Frontend & product

Accessible keyboard and screen-reader behavior; WCAG 2.2 AA target, color contrast, reduced motion, focus states, loading/empty/error/retry states.

Primary navigation: Workflows, Runs, Approvals. Secondary: Artifacts, Evaluations/Comparisons; provider settings/MCP/plugins belong under workspace configuration. Preserve legacy deep links with redirects/aliases.

Each run explains what happened, why, which tool was involved, what it cost, where it stopped, how to recover. No raw JSON-only UX.

Render cost as estimates or confirmed billed usage with clear provenance. Do not fabricate savings or reliability percentages.

## QA/operations

Expand existing pytest/pytest-django, Vitest, and browser E2E if present; add Playwright E2E deliberately if absent. Test concurrent runs, retries, failures, process restarts and tenant segregation.

CI required: formatting/lint, typecheck, migrations check, unit, integration, frontend build, dependency/security scan, browser smoke, infrastructure config validation.

Mask PII and tokens in logs and Sentry. Structured audit is distinct from debug logging. Sanitize public error messages.

Feature flags + staged rollout for risky features, rollback instructions, and observability before general release.
