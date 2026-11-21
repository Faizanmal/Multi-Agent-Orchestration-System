# 04_07_INFORMATION_ARCHITECTURE

## Implementation requirements

Refactor primary navigation to Workflows, Runs, Approvals; contextual secondary views include Artifacts and Comparisons/Evaluations; move agents/models/providers/MCP/plugins/integrations to settings or builder inspector as appropriate.

Create role-sensitive workspace switcher, global search, breadcrumbs, recent items, consistent route guards and deep-link redirects for old paths.

Design empty states with a real next action, surfaced error/actionability; hide unsupported features or label experimental honestly.

Implement filterable/saved run views by status, workflow, initiator, time and approval required; add proper pagination and backend filters.

Introduce simple getting-started journey and command surfaces without requiring users to learn every module.

## Contracts and technical decisions

Tenant selection must come from authorized backend context, not unchecked local storage.

Preserve existing URLs as aliases or redirects, with automated route regression coverage.

Role-aware navigation does not replace backend role checks.

## Tests and verification evidence

Browser E2E: logged-out → signup/onboarding, authorized workspace switching, workflow selection, run inspector, pending approval; old link redirects.

Negative test route URL for disallowed admin role; check screen-reader navigation landmarks.

Verify no hidden main-nav destination breaks due to move.

## Mandatory acceptance gate

PASS when test users can locate the three primary tasks, existing paths remain recoverable, and unauthorized pages cannot be accessed by direct URL.

## Deliverables

Update actual source/tests/migrations/docs as appropriate, and create `docs/productization/evidence/PHASE-04.md` using `templates/PHASE_REPORT_TEMPLATE.md`. Name exact file paths, run real commands, record pass/fail outcomes, threat considerations, rollout and rollback. Report unknowns explicitly.
