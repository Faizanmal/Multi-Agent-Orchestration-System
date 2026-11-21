# Architecture — Current (as implemented)

Phase 00 discovery diagrams. Reflect **existing** Django/Next.js/Celery/Channels topology. Domain contracts such as `Approval` / `EffectIntent` are **absent** unless noted.

## 1. Request path (sync HTTP)

```mermaid
sequenceDiagram
  participant UI as Next.js UI
  participant DRF as Django REST (ASGI/WSGI)
  participant Auth as JWTAuthentication
  participant View as ViewSet / APIView
  participant DB as PostgreSQL or SQLite
  participant Cache as Redis (optional)

  UI->>DRF: HTTPS REST + Bearer JWT
  DRF->>Auth: authenticate request
  Auth-->>DRF: user or 401
  DRF->>View: permission + serializer
  Note over View: Most querysets filter by owner/user<br/>Workspace FK often nullable — not fail-closed
  View->>DB: ORM read/write
  View->>Cache: rate limit / cache (when Redis up)
  View-->>UI: JSON response
```

## 2. Async execution (Celery + in-process orchestrators)

```mermaid
flowchart LR
  API[DRF TaskViewSet.execute] -->|delay| Broker[Redis Celery broker]
  Broker --> Worker[celery_worker]
  Worker --> TaskFn[agents.tasks.execute_agent_task]
  TaskFn --> Coord[AgentCoordinator / Groq]
  TaskFn --> DB[(DB Task / TaskExecution)]

  API2[Workflow APIs] --> Orch[WorkflowOrchestrator in-process]
  Orch --> MemDict[active_workflows dict]
  Orch --> DB
  Orch --> LLM[Provider SDKs]
```

**Confirmed:** Celery app + `agents/tasks.py`; Channels/Daphne ASGI; APScheduler for integrations when installed.  
**Gap:** Workflow orchestrator keeps run state in memory — not a durable run ledger.

## 3. Data isolation (tenant / workspace)

```mermaid
flowchart TB
  User[CustomUser] --> Membership[WorkspaceMembership]
  Membership --> WS[Workspace]
  User --> Agent[Agent.owner]
  WS -.nullable FK.-> Agent
  User --> Session[Session.user]
  WS -.nullable FK.-> Session
  User --> Coord[AgentCoordinationSession.user]
  WS --> Billing[Subscription / MonthlyUsage]
```

**Current enforcement:** user/owner filters on agents, sessions, tasks, coordination.  
**Not fail-closed workspace isolation:** views generally omit mandatory `workspace_id` membership checks.

## 4. WebSockets

```mermaid
sequenceDiagram
  participant UI as Browser
  participant ASGI as Daphne ASGI
  participant JWT as WebSocketJWTAuthMiddleware
  participant Cons as Session/User/Agent Consumer
  participant Redis as Channel layer

  UI->>ASGI: ws://.../agents/... ?token=
  ASGI->>JWT: validate JWT
  JWT->>Cons: connect
  Cons->>Redis: group subscribe / broadcast
  Note over Cons: Independent auth required per engineering rules;<br/>verify ownership on every subscription (partial today)
```

Routes (`backend/agents/routing.py`): session, user, and agent WebSocket patterns.

## 5. Tool actions (no unified policy gateway)

```mermaid
flowchart LR
  LLM[Model output] --> Coord[Coordinator / ReAct]
  Coord --> MCP[MCPService.execute_tool]
  Coord --> Reg[IntegrationToolRegistry]
  Reg --> Prov[Provider adapters]
  MCP --> Ext[External MCP / HTTP]
  Prov --> Ext2[Third-party APIs]
```

**Missing:** `EffectIntent`, typed approval binding, dry-run vs verified effects separation, connection allowlists as first-class policy.

## 6. Payment webhooks

```mermaid
sequenceDiagram
  participant Stripe
  participant WH as /api/billing/webhook/
  participant Svc as billing.services
  participant DB as Workspace / Subscription

  Stripe->>WH: signed webhook
  WH->>Svc: verify + apply event
  Svc->>DB: update tier / period
  Note over WH: Checkout/portal require STRIPE_SECRET_KEY;<br/>return 503 when unset
```

UI: `/settings/billing`. Status API: `/api/billing/status/`.

## 7. Deploy topology

```mermaid
flowchart TB
  subgraph local [Local / Compose]
    FE[frontend :3000]
    BE[backend :8000]
    PG[(postgres)]
    RD[(redis)]
    CW[celery_worker]
    CB[celery_beat]
  end

  subgraph cloud [Documented targets]
    CR[Cloud Run API + worker]
    Vercel[Vercel frontend]
    Neon[(Neon/Supabase PG)]
    Upstash[(Upstash Redis)]
    K8s[k8s manifests]
  end

  FE --> BE
  BE --> PG
  BE --> RD
  CW --> RD
  CW --> PG
```

**Observed local conflict:** another process already answered `http://127.0.0.1:8000/health/` as `nexus-titan-api`. This project was smoked on **:8001**. Public demo URL status: **BLOCKED** (no deploy credentials exercised).
