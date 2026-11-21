# 00_03_DISCOVERY_AUDIT

## Implementation requirements

Produce `docs/productization/CAPABILITY_INVENTORY.md` with each visible module labeled WORKING/PARTIAL/STUB/BROKEN/UNVERIFIED and concrete file/test evidence.

Produce `docs/productization/ARCHITECTURE_CURRENT.md` diagrams for request and async execution, data isolation, WebSockets, tool actions, payment webhooks, and deploy topology.

Run all available build/lint/test/check commands; identify reproducible failures and exact dependencies. Add safe smoke commands, environment example corrections and a reproducible local boot recipe.

Create a prioritized risk register (P0 authz, destructive tools, data integrity, billing, deploy; P1 UX; P2 optional). Fix low-risk deterministic startup errors only if independently verifiable.

## Contracts and technical decisions

List current APIs/routes rather than inventing new endpoints.

Preserve all existing business data and migrations; never wipe database to make tests pass.

Record evidence of demo status without asserting root cause unless demonstrated.

## Tests and verification evidence

Execute backend Django check/migrations check/test discovery, frontend package-manager install in CI-safe mode, typecheck, lint, tests and build where dependencies permit.

Probe health routes and capture responses locally; if publicly accessible, verify demo URL HTTP status.

Create a test persona matrix: anonymous, member, admin, superuser, two workspace accounts, expired subscription, denied approval.

## Mandatory acceptance gate

PASS only when the team can reproduce startup and a documented truthful capability/risk matrix exists. 404 root cause must be proven or explicitly BLOCKED by missing deploy access; never claim restored deployment merely by changing a URL.

## Deliverables

Update actual source/tests/migrations/docs as appropriate, and create `docs/productization/evidence/PHASE-00.md` using `templates/PHASE_REPORT_TEMPLATE.md`. Name exact file paths, run real commands, record pass/fail outcomes, threat considerations, rollout and rollback. Report unknowns explicitly.
