# UI Debt Inventory (Phase 03)

| Debt | Evidence | Mitigation in Phase 03 |
| --- | --- | --- |
| Oversized flat sidebar (20+ top-level items) | `Sidebar.tsx` `navigationItems` | Grouped: Primary / Secondary / Workspace config |
| Purple/indigo gradient chrome vs restrained product UI | `AppLayout` blobs, active nav gradients | Neutral shell; semantic status tokens only |
| Duplicated card/dashboard patterns | Multiple `*Dashboard.tsx`, animated-card | Shared primitives; no new card skins |
| Blank / heuristic charts | Analytics pages with empty datasets | EmptyState + typed empty reason (no fake series) |
| Inconsistent error/empty/loading | Per-page ad hoc copy | `ErrorPanel`, `EmptyState`, `InlineRetry`, `Skeleton` |
| Skeleton import typo path | `ui/skeloton.tsx` | Canonical `ui/skeleton.tsx` re-export |
| Page hierarchy unclear vs engineering nav rules | Primary should be Workflows/Runs/Approvals | Primary nav reordered; legacy deep links kept |
| Keyboard: mobile nav trap exists; drawers uneven | Sidebar focus trap OK | SideDrawer/ApprovalDrawer use Radix Sheet focus scope |
| Dual toast stacks | sonner + shadcn toast | Document sonner as canonical; gallery shows pattern |
| Inter/system stack in CSS | `globals.css` body font | Source Sans 3 + Source Code Pro via `layout.tsx` |
