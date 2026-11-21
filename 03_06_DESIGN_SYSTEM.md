# 03_06_DESIGN_SYSTEM

Identify UI debt: oversized sidebar, duplicated cards, blank charts, inconsistent states, keyboard traps, page hierarchy.

## Implementation requirements

Define design tokens: neutral surfaces, restrained semantic colors, spacing, typography, density, status, timeline markers, code panels; support dark/light and reduce motion.

Implement accessible shared primitives: app shell, breadcrumb, command palette/search, data table, status pill, error panel, empty state, inline retry, skeleton, side drawer, diff panel, approval drawer and trace row.

Unify toast/errors, forms/schema validation, success confirmation and actions with undo where safe. Adopt consistent loading/disabled states and microcopy.

Add responsive layouts, keyboard navigation, high-contrast focus and mobile-friendly inspection where practical. Create a small documented UI gallery/storybook only if existing tooling supports it.

## Contracts and technical decisions

Keep components server/client-compatible within current Next.js 16 patterns; no browser-only APIs in server components.

Visual affordances separate pending/proposed/approved/executed effects and estimate vs recorded cost.

Use real data adapters and typed states rather than fake happy-path screenshots.

## Tests and verification evidence

Run lint/typecheck/Vitest/build and accessibility scan of representative pages.

Keyboard-only acceptance for modal/drawer, table, command palette, forms and workflow node selection.

Capture real visual snapshots at desktop/tablet/mobile and both themes.

## Mandatory acceptance gate

PASS when core app shell and primitives are coherent, accessible, documented, and reusable; aesthetic refresh must not break existing routes.

## Deliverables

Update actual source/tests/migrations/docs as appropriate, and create `docs/productization/evidence/PHASE-03.md` using `templates/PHASE_REPORT_TEMPLATE.md`. Name exact file paths, run real commands, record pass/fail outcomes, threat considerations, rollout and rollback. Report unknowns explicitly.
