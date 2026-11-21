# Information architecture

Primary tasks (main nav): **Workflows**, **Runs**, **Approvals**.

Contextual secondary: **Artifacts**, **Comparisons / Evaluations** (evaluations labeled Experimental).

Moved under Settings (legacy paths redirect): agents, agent builder, integrations, MCP, plugins, webhooks, pipelines, coordination, intelligence, automations, chat, analytics, reports, notifications.

Tenant/workspace selection: authorized membership list from `GET /api/auth/workspaces/`; local storage holds only a **hint** validated against that list. Admin UI gate: `GET /api/auth/workspaces/admin-gate/` (frontend `RequireRole` is not a substitute for backend checks).

Source of truth: `frontend/src/lib/navigation.ts` (keep `next.config.ts` redirects in sync).
