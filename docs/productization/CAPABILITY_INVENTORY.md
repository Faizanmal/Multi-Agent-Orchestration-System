# Capability Inventory

Capability inventory started during Phase 00. This snapshot predates the Phase 30 product-control, document-workflow, approval, replay, and release-gate work. Use `docs/productization/LAUNCH_DECISION.md` and its Phase 30 evidence for current launch readiness. Items below describe broad beta modules and must not be read as proof of a deployable customer journey.

**Labels:** `WORKING` | `PARTIAL` | `STUB` | `BROKEN` | `UNVERIFIED`

| Label | Meaning |
| --- | --- |
| WORKING | Substantial UI + API exist; core paths have some automated coverage or were exercised in Phase 00 |
| PARTIAL | Real code exists, but features are incomplete, env-gated, or have inactive controls |
| STUB | Mounted or scaffolded with empty/placeholder surfaces |
| BROKEN | Known failing path (may be fixed later in Phase 00) |
| UNVERIFIED | Implementation present; no meaningful E2E / few or no real tests |

**Cross-cutting facts**

- `Approval` and `EffectIntent` models now exist in `backend/orchestration_contracts/models.py`; local policy, approval, replay, and effect-diff tests exist. Their presence and local tests do not establish deployed safety or end-to-end readiness.
- The initial inventory predates many test modules. Current local test evidence and explicitly unrun staging checks are recorded in `docs/productization/evidence/PHASE-30.md`.
- Beta Sidebar modules (Coordination, Intelligence, MCP Tools, Data Pipelines, Plugins, Webhooks) are treated as **PARTIAL / UNVERIFIED** without E2E.
- Duplicate / overlapping implementations exist in several areas (agents vs dedicated apps for webhooks, notifications, analytics, learning, plugins).

---

## Sidebar modules

### Dashboard — UNVERIFIED

| | |
| --- | --- |
| **Route** | `/dashboard` |
| **Key paths** | `frontend/src/app/(dashboard)/dashboard/page.tsx`, `frontend/src/components/layout/Sidebar.tsx` |
| **Exists** | Aggregates agents, analytics summary, and workflows; agent activate/deactivate; onboarding / navigation into other modules. Calls `getAgents`, `getAnalyticsDashboard`, `getWorkflows`. |
| **Gaps** | Depends on multiple backend response shapes; no dedicated page/E2E test. Ownership of analytics counts is partially covered only via agents dashboard API tests. |
| **Tests** | No route test. Indirect legacy `frontend/src/components/AnalyticsDashboard.test.tsx`. Backend: `agents/tests.py` `DashboardOwnershipTests`. |

### Workspace — PARTIAL

| | |
| --- | --- |
| **Route** | `/workspace` |
| **Key paths** | `frontend/src/app/(dashboard)/workspace/page.tsx`, `frontend/src/components/chat/AgentChatInterface.tsx`, `frontend/src/components/agents/EnhancedAgentPanel.tsx`, `frontend/src/components/project/ProjectOverview.tsx`, `frontend/src/components/status/ApiHealthStatus.tsx` |
| **Exists** | Composite shell: agent overview, embedded chat, agent panel, project overview, API health, shortcuts into other features. |
| **Gaps** | Project overview is largely a container/navigation surface; older embedded builders overlap newer dedicated routes. Not a single coherent product surface. |
| **Tests** | `ApiHealthStatus.test.tsx` only; no Workspace page test. |

### Agents — WORKING

| | |
| --- | --- |
| **Route** | `/agents` |
| **Key paths** | `frontend/src/app/(dashboard)/agents/page.tsx`, `backend/agents/models.py`, `backend/agents/views.py`, `backend/agents/urls.py` |
| **Exists** | Full agent list/search/filter, create/edit/duplicate, activate/pause/delete, grid/list. Backend models: `Agent`, `Session`, `Message`, `Task`, `TaskExecution`, memory, performance, skills, workflow templates. API under `/agents/api/` (`agents`, `sessions`, `tasks`, `messages`, …). |
| **Gaps** | No frontend route tests; optional metrics fields may be empty. Some “smart-agents” / multimodal surfaces are broader than the Agents page UI. |
| **Tests** | Backend real tests in `backend/agents/tests.py` (workflow persistence, sessions, dashboard ownership, concurrent execution). Frontend: none for this page. |

### Agent Builder — PARTIAL

| | |
| --- | --- |
| **Route** | `/agents/builder` |
| **Key paths** | `frontend/src/app/(dashboard)/agents/builder/page.tsx`, `frontend/src/components/agents/AgentTemplateBuilder.tsx` |
| **Exists** | Create/update agent templates, system prompts, types, fixed tool toggles via `createAgent` / `updateAgent`. |
| **Gaps** | Tool catalog is hard-coded (not dynamic MCP/integration discovery). Limited validation; no dedicated builder tests. |
| **Tests** | None. |

### Chat — PARTIAL

| | |
| --- | --- |
| **Route** | `/chat` |
| **Key paths** | `frontend/src/app/(dashboard)/chat/page.tsx`, `frontend/src/hooks/useWebSocket.ts`, `frontend/src/components/chat/*`, `backend/agents/consumers.py`, `backend/agents/routing.py` |
| **Exists** | Session create/delete, agent assignment, history, send, WebSocket streaming (`/ws/session/{id}/`), Markdown/code rendering, quota handling. Backend session/message APIs. |
| **Gaps** | Heavy `any` typing; stream reconciliation is simplistic; load failures often console-only. No E2E chat/WS test. |
| **Tests** | `AgentThinkingIndicator.test.tsx`; backend session ownership in `agents/tests.py`. No full chat/WS suite. |

### Automations — PARTIAL

| | |
| --- | --- |
| **Route** | `/automations` |
| **Key paths** | `frontend/src/app/(dashboard)/automations/page.tsx`, `backend/api_integrations/models.py` (`ScheduledAutomation`), `backend/api_integrations/views.py`, `backend/api_integrations/automation_runner.py`, `backend/api_integrations/scheduler.py`, `backend/agents` `AutomationViewSet` |
| **Exists** | Presets, CRUD, run-now, pause/resume, delete; workflow selection. APIs under `/api-integrations/api/automations/` and `/agents/api/automation/`. |
| **Gaps** | UI frequency limited (hourly/daily/weekly); no edit dialog / run history / scheduler-health UI. Overlap between agent automation and api_integrations scheduled automations. Requires Celery/worker for reliable scheduling. |
| **Tests** | None (stub or missing). |

### Workflows — PARTIAL

| | |
| --- | --- |
| **Route** | `/workflows` |
| **Key paths** | `frontend/src/app/(dashboard)/workflows/page.tsx`, `frontend/src/components/workflows/nodes/CustomNode.tsx`, `backend/workflow_builder/`, `backend/agents/workflow_views.py`, `backend/agents/services/workflow_*.py` |
| **Exists** | React Flow canvas, node/edge editing, templates, import/export, undo/redo, save/update, execute with input. Backend: `/workflow-builder/api/` and `/agents/api/workflows/`. |
| **Gaps** | No delete in UI path called out; human-input handling basic; dual workflow stacks (builder app vs agents engine). No full builder/execution E2E. |
| **Tests** | Frontend `CustomNode.test.tsx`. Backend workflow persistence/concurrency in `agents/tests.py`. No workflow-builder app tests. |

### Integrations — PARTIAL

| | |
| --- | --- |
| **Route** | `/integrations` |
| **Key paths** | `frontend/src/app/(dashboard)/integrations/page.tsx`, `backend/api_integrations/`, `backend/integrations/` |
| **Exists** | Provider catalog UI, credentials, list/filter, activity, create/update/test/disconnect. Dual backends: `/api-integrations/api/` and `/integrations/` + `/api/integrations/` (Azure Cosmos/Functions, Zapier/Make). |
| **Gaps** | Hard-coded provider schemas; “configure” often means credential replace. Two parallel integration apps. No E2E; `integrations/tests.py` is a stub. |
| **Tests** | Stub: `backend/integrations/tests.py`. No api_integrations tests discovered. |

### Analytics — PARTIAL

| | |
| --- | --- |
| **Route** | `/analytics` |
| **Key paths** | `frontend/src/app/(dashboard)/analytics/page.tsx`, `backend/analytics/`, `backend/agents/analytics_models.py`, `backend/agents/services/analytics_dashboard.py` |
| **Exists** | Summary, performance/cost/agent/model charts, insights, range selection, CSV export. APIs under `/analytics/api/` and agents analytics ViewSet. |
| **Gaps** | Prediction/trend fetches not always consumed in UI; response-shape normalization may hide mismatches. Dual analytics implementations. |
| **Tests** | Legacy frontend `AnalyticsDashboard.test.tsx` (not this route). No analytics app tests. |

### Coordination — PARTIAL

| | |
| --- | --- |
| **Route** | `/coordination` (Sidebar badge: Beta) |
| **Key paths** | `frontend/src/app/(dashboard)/coordination/page.tsx`, `backend/Multi_agents_cordination/models.py`, `views.py`, `services.py`, `urls.py` |
| **Exists** | Agent selection, strategies, optional model synthesis, quick-coordinate, history, delete. API: `/coordination/api/sessions/` (+ coordinate/quick-run/strategies/interactions/metrics actions). |
| **Gaps** | Falls back to hard-coded strategy metadata if API fails; no rich session detail/re-run UI. No E2E. |
| **Tests** | **Real:** `backend/Multi_agents_cordination/tests.py` — ownership/isolation (`CoordinationOwnershipTests`). No frontend tests. |

### Intelligence — UNVERIFIED

| | |
| --- | --- |
| **Route** | `/intelligence` (Sidebar badge: Beta) |
| **Key paths** | `frontend/src/app/(dashboard)/intelligence/page.tsx`, `backend/Multi_model_Intelligence/` |
| **Exists** | Model registration/seeding, activation/deletion, route/collaborative/debate/pipeline coordination UI. API: `/intelligence/api/` and duplicate mount `/api/multimodel/api/` (`models`, `intelligence`, `orchestrate`, `coordinate`). |
| **Gaps** | Hard-coded/stale provider catalogs; custom model form lacks endpoint/base-URL config. Mounted `/models/` child URLconf is empty (separate stub app). |
| **Tests** | Stub: `backend/Multi_model_Intelligence/tests.py`. |

### MCP Tools — PARTIAL

| | |
| --- | --- |
| **Route** | `/mcp` (Sidebar badge: Beta) |
| **Key paths** | `frontend/src/app/(dashboard)/mcp/page.tsx`, `backend/Mcp_Integration/models.py`, `views.py`, `services.py`, `urls.py` |
| **Exists** | Tool discovery, schema-derived ops, JSON execute, in-memory execution history. API: `/mcp/api/` (`tools`, `sessions`, `agent-integration`). Real impls include calculator, file_system, web_search (Wikipedia). |
| **Gaps** | Register/configure/favorite/uninstall/install controls lack wired handlers. History is session-local only. `database`/`email`/`calendar` return config errors; unknown tools echo params. **P0:** `file_system` can read/write host FS when invoked — no Approval/EffectIntent gate. DEBUG may AllowAny. |
| **Tests** | Stub: `backend/Mcp_Integration/tests.py`. |

### Data Pipelines — PARTIAL

| | |
| --- | --- |
| **Route** | `/pipelines` (Sidebar badge: Beta) |
| **Key paths** | `frontend/src/app/(dashboard)/pipelines/page.tsx`, `backend/data_pipelines/` |
| **Exists** | Pipeline/source listing, create/edit/duplicate/delete, source testing, recent executions display. API: `/data-pipelines/api/` (pipelines, sources, executions, quality rules). |
| **Gaps** | UI disables run/pause/schedule. **Code-proven:** `execute_pipeline_view` returns **503** `pipeline_execution_unavailable` — treat execute path as non-working until a worker exists. |
| **Tests** | Stub: `backend/data_pipelines/tests.py`. |

### Plugins — PARTIAL

| | |
| --- | --- |
| **Route** | `/plugins` (Sidebar badge: Beta) |
| **Key paths** | `frontend/src/app/(dashboard)/plugins/page.tsx`, `backend/plugin_system/`, also `backend/agents/plugin_models.py`, `agents/services/plugin_service.py` |
| **Exists** | Marketplace browse/filter, installations list, install/uninstall. API: `/plugins/` (`marketplace`, `installations`, `custom-agents`). |
| **Gaps** | Enable switch is local-only; settings buttons inactive; Updates tab always claims current. **Code-proven:** `invoke` → **501** `plugin_execution_unavailable`. **BROKEN legacy client path:** `getAgentPlugins()` → `/agents/api/plugins/` is **not registered** in `agents.urls` (nav uses `/plugins/`). |
| **Tests** | None discovered for plugin_system. |

### Webhooks — PARTIAL

| | |
| --- | --- |
| **Route** | `/webhooks` (Sidebar badge: Beta) |
| **Key paths** | `frontend/src/app/(dashboard)/webhooks/page.tsx`, `backend/webhooks/`, also `backend/agents/webhook_models.py` |
| **Exists** | List/create/test/delete, delivery logs/search/detail. API: `/webhooks/` (`endpoints`, `channels`, `notifications`, `events`). |
| **Gaps** | Pause/resume disabled; edit “Save Changes” closes without persisting. Client-generated fallback secrets are questionable. Dual webhook stacks (app vs agents). |
| **Tests** | None discovered for webhooks app. |

### Reports — PARTIAL

| | |
| --- | --- |
| **Route** | `/reports` |
| **Key paths** | `frontend/src/app/(dashboard)/reports/page.tsx`, `backend/reporting/` |
| **Exists** | Reports/templates/schedules views; create, generate, export, delete. API: `/reporting/api/` and `/api/reporting/`. |
| **Gaps** | Schedule frequency fixed/daily with empty recipients; enable/edit controls inactive; sharing actions unwired. Export often returns `download_url: null` (storage not wired). FE may call schedule URLs not present in `reporting/urls.py`. |
| **Tests** | Stub: `backend/reporting/tests.py`. |

### Notifications — PARTIAL

| | |
| --- | --- |
| **Route** | `/notifications` |
| **Key paths** | `frontend/src/app/(dashboard)/notifications/page.tsx`, `backend/notifications/`, also agents collaboration notifications + webhooks notifications |
| **Exists** | Merges webhook + agent notification sources; filter/search; mark one/all read; preferences. API: `/notifications/api/` (+ related webhook/agent endpoints). |
| **Gaps** | Star state is browser-local; action buttons often do not navigate/execute; no archive/delete. Multiple notification models across apps. **Code-proven:** `send_campaign_view` marks sent without provider delivery. |
| **Tests** | Stub: `backend/notifications/tests.py`. |

### Settings — PARTIAL

| | |
| --- | --- |
| **Route** | `/settings`, `/settings/team` |
| **Key paths** | `frontend/src/app/(dashboard)/settings/page.tsx`, `settings/team/page.tsx`, `frontend/src/contexts/AuthContext.tsx`, `backend/authentication/` |
| **Exists** | Profile, password, sessions, theme/accessibility (client), API keys, notification prefs, billing summary, team/collaboration settings. |
| **Gaps** | Theme/a11y are localStorage/CSS only; billing summary duplicates Billing page; team features depend on workspace models/env. |
| **Tests** | No settings tests. Auth tests stub (see Auth). |

### Billing — PARTIAL

| | |
| --- | --- |
| **Route** | `/settings/billing` |
| **Key paths** | `frontend/src/app/(dashboard)/settings/billing/page.tsx`, `backend/billing/views.py`, `services.py`, `models.py`, `urls.py`, `webhooks.py` |
| **Exists** | Plan/usage status, Stripe Checkout, Customer Portal. Models: `MonthlyUsage`, `Subscription`, `Invoice`. API: `/api/billing/status/`, `create-checkout-session/`, `customer-portal/`, `webhook/`. |
| **Gaps** | Paid actions disabled unless Stripe keys + price IDs configured; prices only at checkout. Webhook rejects missing/dummy secret with 503. No billing tests. |
| **Tests** | None. |

---

## Platform / infrastructure capabilities

### Auth — PARTIAL

| | |
| --- | --- |
| **Key paths** | `frontend/src/app/(auth)/login|register|forgot-password/`, OAuth callbacks, `frontend/src/contexts/AuthContext.tsx`, `backend/authentication/` (`views.py`, `advanced_views.py`, `models*.py`, `services/`) |
| **Exists** | Register/login/logout, JWT refresh, profile, password change/reset, API keys, sessions, Google/GitHub OAuth, Firebase hooks, RBAC/audit/GDPR-related models. Mounted at `/authentication/api/` and `/api/auth/`. |
| **Gaps** | Large surface; stub unit tests only; OAuth/provider behavior env-dependent. Legacy `AuthForm.test.tsx` does not cover App Router + AuthContext. |
| **Tests** | Stub: `backend/authentication/tests.py`. Frontend: legacy `AuthForm.test.tsx`. |

### Health — WORKING

| | |
| --- | --- |
| **Key paths** | `backend/agents/health_views.py` (mounted), `backend/backend/urls.py`; also unused `backend/health_checks.py` |
| **Exists** | Top-level `/health/`, `/health/status/`, `/health/ready/`, `/health/live/` plus agents-scoped `/agents/health/` (+ status/metrics/ready/live). |
| **Gaps** | Alternate `health_checks.py` not mounted. Frontend health widget exists but is not a full ops dashboard. |
| **Tests** | Exercised indirectly by Phase 00 smoke (app up on 8001). No dedicated health test module. |

### WebSockets — PARTIAL

| | |
| --- | --- |
| **Key paths** | `backend/backend/asgi.py`, `backend/agents/routing.py`, `backend/agents/consumers.py`, `backend/authentication/jwt_auth.py`, `frontend/src/hooks/useWebSocket.ts` |
| **Exists** | ASGI routes: `ws/session/<session_id>/`, `agents/user/<user_id>/`, `agents/agent/<agent_id>/`. Session consumer used by Chat. |
| **Gaps** | `Multi_agents_cordination/routing.py` and `real_time_performance/routing.py` empty / not included. No automated WS tests. |
| **Tests** | None. |

### Celery — PARTIAL

| | |
| --- | --- |
| **Key paths** | `backend/backend/celery.py`, Celery settings in `backend/backend/settings.py`, `backend/agents/tasks.py`, `backend/backend/tasks.py` (DLQ), `api_integrations/scheduler.py` |
| **Exists** | Celery app, Redis broker/result backend, autodiscover, DLQ routing, `agents.execute_task`, automation scheduler hooks. |
| **Gaps** | Requires Redis + worker process; without them automations/async tasks degrade. Not verified end-to-end in Phase 00. |
| **Tests** | None dedicated. |

### Stripe webhooks — PARTIAL

| | |
| --- | --- |
| **Key paths** | `backend/billing/webhooks.py`, `backend/billing/urls.py` → `/api/billing/webhook/` |
| **Exists** | Signature verification; handles checkout completion, subscription create/update/delete, invoice paid / payment_failed; syncs workspace tier, subscription, customer ID, invoices. |
| **Gaps** | 503 if webhook secret missing/dummy; Stripe live/test config required. No automated webhook tests. |
| **Tests** | None. |

---

## Mounted but empty / stub apps

### `/models/` — STUB

- `backend/models/urls.py` — empty placeholder (`# Model management URLs will be added here`).
- Intelligence model CRUD lives under `/intelligence/api/`, not here.
- Tests: stub `backend/models/tests.py`.

### `/performance/` — STUB

- `backend/real_time_performance/urls.py` — empty.
- Models/views largely stubs; some Redis monitoring code in `services.py` unused by routes.
- Agent performance endpoints exist under `/agents/api/performance/` instead.
- Tests: stub `backend/real_time_performance/tests.py`.

### `/use-case/` — STUB

- `backend/use_case/urls.py` — empty; models/views stubs.
- Tests: stub `backend/use_case/tests.py`.

---

## Test coverage summary

| Location | Status |
| --- | --- |
| `backend/agents/tests.py` | **Real** — workflow schema/persistence, sessions, dashboard ownership, concurrent workflow, engine failure persistence |
| `backend/Multi_agents_cordination/tests.py` | **Real** — cross-user session/history/agent isolation |
| `authentication`, `Mcp_Integration`, `Multi_model_Intelligence`, `data_pipelines`, `integrations`, `notifications`, `reporting`, `real_time_performance`, `use_case`, `models` `tests.py` | **Stub** only |
| billing, api_integrations, agent_learning, plugin_system, webhooks, analytics, workflow_builder, feedback | **No** discovered `tests.py` / suite |
| Frontend | Sparse component tests (vitest); no Sidebar-route E2E |

Phase 00 pytest result: **10 passed** (agents + coordination ownership).

---

## CURRENT API ROUTE PREFIXES

Only prefixes verified from `backend/backend/urls.py` and included child urlconfs. Do not invent additional roots.

| Prefix | Notes |
| --- | --- |
| `/admin/` | Django admin |
| `/health/` | Liveness-style health check |
| `/health/status/` | System status |
| `/health/ready/` | Readiness |
| `/health/live/` | Liveness |
| `/agents/api/` | Router: `agents`, `sessions`, `tasks`, `messages`, `performance`, `memory`, `groq`, `smart-agents`, `workflows`, `multimodal`, `analytics`, `automation`, `collaboration`, `notifications` |
| `/agents/health/`, `/agents/health/status/`, `/agents/health/metrics/`, `/agents/health/ready/`, `/agents/health/live/` | Agents-scoped health |
| `/mcp/api/` | `tools`, `sessions`, `agent-integration` |
| `/models/` | Mounted; **empty** child urlpatterns |
| `/coordination/api/` | `sessions` (+ coordinate / quick-run / strategies / interactions / metrics) |
| `/intelligence/api/` | `models`, `intelligence`, `orchestrate`, `coordinate` |
| `/api/multimodel/` | Same Multi_model_Intelligence urls (second mount) |
| `/performance/` | Mounted; **empty** child urlpatterns |
| `/use-case/` | Mounted; **empty** child urlpatterns |
| `/authentication/api/` | Auth API (legacy + advanced) |
| `/api/auth/` | Same authentication urls (frontend-friendly prefix) |
| `/api-integrations/api/` | Integrations, activity, tools, automations, templates |
| `/reporting/api/` | Reporting |
| `/api/reporting/` | Reporting (duplicate mount) |
| `/notifications/api/` | Campaigns, templates, rules, preferences, etc. |
| `/data-pipelines/api/` | Pipelines, sources, executions, quality |
| `/agent-learning/` | `profiles`, `strategies`, `states`, `policies` |
| `/plugins/` | `marketplace`, `installations`, `custom-agents` |
| `/webhooks/` | `endpoints`, `channels`, `notifications`, `events` |
| `/analytics/api/` | `metrics`, `costs`, `optimizations`, `anomalies`, `predictions` |
| `/workflow-builder/api/` | `templates`, `workflows`, `executions` |
| `/integrations/` | Integrations + Azure Cosmos/Functions helpers |
| `/api/integrations/` | Same integrations urls (duplicate mount) |
| `/feedback/` | Feedback / ratings / trends |
| `/api/feedback/` | Feedback (duplicate mount) |
| `/api/billing/` | `status/`, `create-checkout-session/`, `customer-portal/`, `webhook/` |

**WebSocket routes** (`backend/agents/routing.py`):

| Pattern |
| --- |
| `ws/session/<session_id>/` |
| `agents/user/<user_id>/` |
| `agents/agent/<agent_id>/` |

---

## Phase 00 verification notes

| Check | Result |
| --- | --- |
| `django check` | **PASS** |
| `makemigrations --check` | **PASS** |
| `pytest` | **10 passed** |
| `pnpm lint` | **FAIL** then **FIXED** (`api.ts`) |
| `vitest` | **26 passed** |
| `tsc --noEmit` | **FAIL** (`.next` Prefetch types) |
| `next build` | **PASS** |
| `migrate` (SQLite) | **BROKEN** on `agents.0003`, **FIXED** with `RemoveIndex` before `RemoveField` |
| Port 8000 | Occupied by unrelated `nexus-titan-api`; this app smoked on **8001** |

---

## Productization takeaways

1. Core agent/session/workflow paths are the strongest area (real tests + substantial UI).
2. Most beta Sidebar modules are UI-complete enough to demo but **PARTIAL/UNVERIFIED** without E2E.
3. Empty mounts (`/models/`, `/performance/`, `/use-case/`) should not be marketed as features.
4. Billing/Stripe and Celery-backed automations/pipelines need configured secrets and workers before claiming WORKING.
5. Governance primitives (`Approval`, `EffectIntent`) are **absent** — intentional gap for later phases.
6. Prefer consolidating duplicate apps (integrations, webhooks, notifications, analytics, plugins, learning) before expanding surface area.
