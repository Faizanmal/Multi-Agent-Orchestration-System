# PHASE: 04 / Information Architecture

**STATUS:** PASS

## BASELINE

- commit: `fc563b4` base + dirty tree after Phases 00–03 / Phase 04 IA work
- runtime: Windows, pnpm 10, Next 16.2.11, Vitest 5, Django 6.1.3 / pytest
- selected paths: `frontend/src/lib/navigation.ts`, `Sidebar.tsx`, `Topbar.tsx`, `CommandPalette.tsx`, `WorkspaceContext.tsx`, `WorkspaceSwitcher.tsx`, `RequireRole.tsx`, `next.config.ts`, `/runs`, `/artifacts`, `/comparisons`, `/getting-started`, `settings/*` aliases, `authentication/workspace_views.py`, `workflow_builder` execution filters
- assumptions: Playwright still not in repo; browser E2E listed as UNVERIFIED with API + Vitest covering redirects/authz contracts

## CHANGES

- docs: `docs/productization/INFORMATION_ARCHITECTURE.md`, this evidence file
- IA source of truth: `frontend/src/lib/navigation.ts` (`PRIMARY_NAV`, `SECONDARY_NAV`, `SETTINGS_TOOLS_NAV`, `LEGACY_REDIRECTS`)
- redirects: `frontend/next.config.ts` (synced with `LEGACY_REDIRECTS`); client `LegacyRedirectTracker` + `resolveLegacyPath`
- settings aliases (re-export old modules):  
  `frontend/src/app/(dashboard)/settings/agents/page.tsx`,  
  `settings/agents/builder/page.tsx`,  
  `settings/integrations|mcp|plugins|webhooks|pipelines|coordination|intelligence|automations|chat|analytics|reports|notifications/page.tsx`
- new routes: `artifacts/page.tsx`, `comparisons/page.tsx`, `getting-started/page.tsx`
- shell: Sidebar primary = Workflows/Runs/Approvals; secondary Artifacts/Comparisons; tools under Settings; Topbar workspace switcher + breadcrumbs + recent + global search; CommandPalette driven by IA config; skip link + `role="main"` / `role="banner"` / nav landmarks
- workspace: `WorkspaceContext` + `GET/POST /api/auth/workspaces/` + `admin-gate` — localStorage is hint-only, membership-validated
- route guard: `RequireRole` wraps `settings/team` (UI only; backend admin-gate authoritative)
- runs: server filters (`status`, `workflow`, `initiator`, `created_after/before`, `approval_required`) + UI filters/saved views/pagination in `runs/page.tsx` / `runs-adapter.ts` / `api.getWorkflowExecutions(params)`
- tests: `navigation.test.ts`, `recent-items.test.ts`, `authentication/tests_workspaces.py`, `workflow_builder/tests_execution_filters.py`
- migrations: none
- flags: none

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `pnpm exec tsc --noEmit -p tsconfig.typecheck.json` | **pass** | exit 0 (re-run with lint/test/build chain) |
| `pnpm run lint` | **pass** | exit 0 |
| `pnpm test` | **pass** | **37 passed** / 11 files |
| `pnpm run build` | **pass** | includes `/artifacts`, `/comparisons`, `/getting-started`, `/settings/*` aliases |
| `pytest authentication/tests_workspaces.py workflow_builder/tests_execution_filters.py -q` | **pass** | **6 passed** (list/select fail-closed, viewer 403 admin-gate, execution filters) |
| Vitest IA redirect regression | **pass** | `navigation.test.ts` — primary trio, legacy map, nested `/agents/*` |
| Browser E2E (signup → workspace → workflow → run → approval; old link redirects) | **UNVERIFIED** | no Playwright harness this phase |
| Screen-reader landmark walk | **suggested / UNVERIFIED** | landmarks present in markup (`banner`, `navigation`, `main`, skip link); not axe-scanned live |
| Direct URL admin denial (UI) | **partial** | API admin-gate **pass**; `RequireRole` on `/settings/team` — full browser negative path UNVERIFIED |

- browser proof: not executed
- test executed vs suggested: Vitest + Django API executed; full browser journey suggested only

## SECURITY

- authz/tenant tests: workspace list/select fail-closed; foreign workspace select → 404; viewer admin-gate → 403; executions scoped to workflow owner + filters
- threat mitigations: tenant selection not trusted from unchecked localStorage; role-aware nav does not replace backend checks (documented on RequireRole + IA doc)
- remaining risks: pages that never call workspace-scoped APIs still rely on existing per-resource authz; UI `RequireRole` can be bypassed by calling APIs directly (expected — backend must enforce)

## OPERATIONS

- deployment: frontend + auth workspace endpoints; no DB migrations
- migration: n/a
- rollback: revert nav/`next.config` redirects/settings aliases; old path page modules remain so rollback restores prior URLs without data loss
- monitoring: none new; watch 403 rate on `/api/auth/workspaces/admin-gate/` and 404 on `/workspaces/select/`

## UNVERIFIED

- Authenticated Playwright: logged-out → signup/onboarding, workspace switching UI, run inspector, pending approval click-path
- Physical screen-reader landmark audit
- That every legacy deep link outside `LEGACY_REDIRECTS` (unknown query/hash variants) recovers
- Environmental: no authenticated browser session available this run

## NEXT

- next phase only if mandatory gate satisfied: **yes for Phase 04 contracts** (primary tasks locatable in IA + tests, paths recoverable via redirects/aliases, unauthorized admin-gate enforced on API). Proceed when productization program queues the next phase.
