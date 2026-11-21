# PHASE: 03 / Design System

**STATUS:** PASS

## BASELINE

- commit: dirty tree after Phases 00–02
- runtime: Windows, pnpm 10.34.7, Next 16.2.11, Vitest 5
- selected paths: `frontend/src/components/primitives/`, `frontend/src/app/globals.css`, `Sidebar.tsx`, `AppLayout.tsx`, `/runs`, `/approvals`, `/settings/design-system`
- assumptions: No Storybook in deps → in-app gallery; axe browser scan deferred without authenticated session

## CHANGES

- docs: `docs/productization/UI_DEBT.md`, `DESIGN_SYSTEM.md`
- tokens: `frontend/src/app/globals.css` (surfaces, status, cost, timeline, code, reduced-motion, focus-visible)
- fonts: Source Sans 3 + Source Code Pro in `frontend/src/app/layout.tsx`
- primitives: `frontend/src/components/primitives/*` (StatusPill, CostLabel, ErrorPanel, EmptyState, InlineRetry, SideDrawer, ApprovalDrawer, DiffPanel, TraceRow, PageHeader, DataTable)
- skeleton alias: `frontend/src/components/ui/skeleton.tsx`
- shell: quieter `AppLayout`; sidebar grouped Primary/Work/Workspace config; primary Workflows/Runs/Approvals
- routes: `/runs`, `/approvals`, `/settings/design-system` (legacy routes preserved)
- adapters: `frontend/src/lib/runs-adapter.ts`, `approvals-adapter.ts` (typed empty/error — no fake data)
- toast: `sooner.tsx` uses app `ThemeContext` (not next-themes); mounted in AppLayout
- tests: `StatusPill.test.tsx`, `SideDrawer.keyboard.test.tsx`
- command palette: Runs + Approvals entries

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `pnpm exec tsc --noEmit -p tsconfig.typecheck.json` | **pass** | exit 0 |
| `pnpm run lint` | **pass** | exit 0 (warnings cleared on new pages) |
| `pnpm test` | **pass** | **30 passed** / 9 files (was 26) |
| `pnpm run build` | **pass** | exit 0; includes `/runs`, `/approvals`, `/settings/design-system` |
| Keyboard Escape closes SideDrawer | **pass** | Vitest `SideDrawer.keyboard.test.tsx` |
| DataTable empty state | **pass** | Vitest |
| Status/cost provenance attrs | **pass** | Vitest |
| axe / full-page a11y scan | **suggested / UNVERIFIED** | no authenticated browser session this phase |
| Visual snapshots desktop/tablet/mobile × themes | **UNVERIFIED** | no Playwright; gallery route exists for manual capture |
| Workflow node selection keyboard | **suggested** | existing builder unchanged; not re-tested here |

## SECURITY

- No new API surfaces requiring authz beyond existing dashboard layout gate
- Approvals/Runs adapters do not fabricate privileged data
- Remaining: wire ApprovalDrawer to server policy gateway in later phase

## OPERATIONS

- Rollout: frontend-only; no migrations
- Rollback: revert primitives/nav/CSS/font changes; keep deep links to old routes
- Monitoring: none new

## UNVERIFIED

- Live authenticated gallery/screenshots both themes
- axe-core CI job
- Mobile inspection on physical device

## NEXT

- Later phases may implement durable run UI on `/runs` and live approvals; design tokens/primitives are reusable now
