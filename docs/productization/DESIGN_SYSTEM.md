# Design System — Phase 03

## Tokens (CSS variables)

Defined in `frontend/src/app/globals.css`:

- **Surfaces:** `--background`, `--surface`, `--surface-muted`, `--border`
- **Semantic (restrained):** `--status-pending`, `--status-proposed`, `--status-approved`, `--status-executed`, `--status-failed`, `--status-denied`
- **Cost provenance:** `--cost-estimate`, `--cost-recorded`
- **Density:** `--space-1`…`--space-6`, `--radius`
- **Typography:** `--font-sans` (Source Sans 3), `--font-mono` (Source Code Pro)
- **Timeline:** `--timeline-rail`, `--timeline-marker`
- **Code panels:** `--code-bg`, `--code-fg`
- **Motion:** `@media (prefers-reduced-motion: reduce)` disables blob/aurora/transition-heavy motion

Light + `.dark` themes supported via existing ThemeProvider.

## Primitives (`frontend/src/components/primitives/`)

| Primitive | Role |
| --- | --- |
| `StatusPill` | pending / proposed / approved / executed / failed / denied |
| `CostLabel` | estimate vs recorded |
| `ErrorPanel` | recoverable errors |
| `EmptyState` | no-data with optional action |
| `InlineRetry` | compact retry control |
| `Skeleton` | loading placeholders |
| `SideDrawer` | accessible sheet drawer |
| `ApprovalDrawer` | approval review chrome |
| `DiffPanel` | left/right text/json diff |
| `TraceRow` | run timeline row |
| `PageHeader` | title + breadcrumb |
| `DataTable` | accessible table wrapper |
| `AppShell` notes | existing `AppLayout` + quieter chrome |

## Gallery

In-app gallery (no Storybook in deps): `/settings/design-system`  
Docs alias: this file.

## Microcopy

- Loading: “Loading…”
- Empty: “Nothing here yet.”
- Error: “Something went wrong.” + retry
- Undo: only for reversible local actions (toast action)
