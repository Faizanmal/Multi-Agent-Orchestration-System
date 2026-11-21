# Risk Register — Phase 00

Priorities: **P0** authz / destructive tools / data integrity / billing / deploy · **P1** UX · **P2** optional.

| ID | Pri | Risk | Evidence | Mitigation status |
| --- | --- | --- | --- | --- |
| R-P0-01 | P0 | Workspace tenancy not fail-closed; most APIs scope by user/owner only | `Agent.workspace` / `Session.workspace` nullable; views filter `owner`/`user` | Open — needs membership checks + negative tests |
| R-P0-02 | P0 | `DEBUG=True` flips multiple apps to `AllowAny` | `permissions_util.public_or_authenticated`, workflow/MCP/multi-model views; compose sets `DEBUG=True` | Open — keep DEBUG false in shared envs |
| R-P0-03 | P0 | No Approval / EffectIntent / dry-run gate for tool side effects | Grep: no models; MCP/integration execute paths exist | Open — policy gateway required before consequential tools |
| R-P0-04 | P0 | WebSocket subscriptions may not independently re-authorize targets | Consumers + routing present; limited automated WS authz tests | Open |
| R-P0-05 | P0 | Billing checkout when Stripe configured without proven limit enforcement E2E | `/api/billing/*` + quota middleware exists; persona “expired subscription” untested | Open |
| R-P0-06 | P0 | SQLite migrate failed on `agents.0003` (index vs RemoveField) | Reproduced; fixed with RemoveIndex before RemoveField | **Mitigated** in tree; prefer PostgreSQL in prod |
| R-P0-07 | P0 | Port 8000 occupied by unrelated `nexus-titan-api` locally | Health body `{"status":"ok","service":"nexus-titan-api"}` | Operational — bind this app to free port; do not assume :8000 |
| R-P0-08 | P0 | Public/demo deploy status unknown | No deploy access used; cannot claim restored URL | **BLOCKED** for demo root-cause |
| R-P0-09 | P0 | CI performance job references missing `backend/tests/load_test.py` | `.github/workflows/ci-cd.yml` | Open — Phase 02 |
| R-P0-10 | P0 | In-memory workflow execution state lost on process restart | `WorkflowOrchestrator.active_workflows` | Open — durable Run model |
| R-P0-11 | P0 | MCP `file_system` tool can read/write host FS without Approval/EffectIntent | `Mcp_Integration` execute path (code) | Open — gate + sandbox before enabling |
| R-P0-12 | P0 | Advertised execute paths that hard-fail: pipeline execute **503**, plugin invoke **501** | `data_pipelines/views.py`, `plugin_system` invoke | Open — hide or implement before advertising |
| R-P1-05 | P1 | Legacy FE `getAgentPlugins()` → `/agents/api/plugins/` not mounted | `agents.urls` vs client | Open — remove or alias |
| R-P1-06 | P1 | Notification campaign “send” marks sent with no delivery provider | `notifications` send view | Open |
| R-P1-01 | P1 | Primary nav lacks Runs / Approvals; tools clutter top-level | `Sidebar.tsx` | Open — productization phases |
| R-P1-02 | P1 | `pnpm exec tsc --noEmit` fails on `.next` Prefetch/EnsureStatic types while `next build` TS passes | Executed Phase 00 | Open — align CI typecheck with Next 16 |
| R-P1-03 | P1 | Corepack not on PATH; pnpm available via other install | `corepack` missing; `pnpm 10.34.7` worked | Documented |
| R-P1-04 | P1 | Duplicate WorkflowTemplate models (agents vs workflow_builder) | Two `models.py` definitions | Open |
| R-P2-01 | P2 | ffmpeg missing warning from pydub on backend boot | RuntimeWarning during check/pytest | Optional |
| R-P2-02 | P2 | Most app tests are stubs | collect-only: 10 real tests | Phase 02 |
