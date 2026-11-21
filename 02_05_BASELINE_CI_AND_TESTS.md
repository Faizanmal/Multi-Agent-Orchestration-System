# 02_05_BASELINE_CI_AND_TESTS

Identify existing flaky suites, external-provider dependencies, brittle time usage, and untested endpoints.

## Implementation requirements

Normalize scripts for backend checks, migrations, unit/integration tests, formatting and type analysis; frontend lint/typecheck/unit/build; introduce Playwright test runner only if helpful.

Implement deterministic isolated fixtures for model providers, Redis/Celery tasks, mock webhooks, storage and tool adapters. Keep real keys out of CI.

Add CI jobs for lint/typecheck, Django system checks, migration drift, pytest, Vitest, frontend production build, secret scan, dependency audit and smoke environment when feasible.

Provide sample seed/demo data as fixtures, no personal or sensitive info; keep integration tests fully offline by default.

Add regression test framework for cross-tenant API and WebSocket controls to fill in later phases.

## Contracts and technical decisions

Tests must be runnable in a clean checkout with documented commands.

Mark optional real-provider smoke tests separate and manual/secret-backed.

Version pinning must be consistent with repo policy, not artificially upgraded without compatibility checks.

## Tests and verification evidence

Run baseline in a clean or CI-like environment, capture exact exit codes and time.

Prove no tests contact live providers or spend money by default.

Fail CI intentionally once (safe test change) to verify guard operates, then revert.

## Mandatory acceptance gate

PASS when any teammate can reproduce the baseline locally/CI with explicit known failures; no unexplained green statuses. Complete working CI not merely a YAML file.

## Deliverables

Update actual source/tests/migrations/docs as appropriate, and create `docs/productization/evidence/PHASE-02.md` using `templates/PHASE_REPORT_TEMPLATE.md`. Name exact file paths, run real commands, record pass/fail outcomes, threat considerations, rollout and rollback. Report unknowns explicitly.
