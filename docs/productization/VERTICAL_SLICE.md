# Vertical Slice — Document Intake → Effect Diff

## Flow

1. **Intake** — upload/fixture document bound to workspace (Artifact `kind=source_document`).
2. **Extract** — workflow version step produces structured JSON Artifact (`kind=extraction`).
3. **Review** — Approver sees proposed export/effect; Approval required if export targets external system.
4. **Export** — on grant, EffectIntent executes via policy gateway → verified receipt Artifact.
5. **Replay** — same run inputs + version snapshot; adapters forced dry-run; produce proposed manifest.
6. **Effect diff** — Comparison of verified vs replay proposed; no live writes.

## Existing routes to reuse (no greenfield required for MVP wiring)

| Step | Reuse |
| --- | --- |
| Workflow edit/run | `/workflow-builder/api/workflows/`, `/workflow-builder/api/executions/` |
| Agent task persistence | `/agents/api/tasks/`, `/agents/api/sessions/` |
| Auth / workspace | `/api/auth/`, `authentication.Workspace*` |
| Usage | `/api/billing/status/` |
| Future approvals API | Extend workflow-builder or agents under same auth — exact paths deferred to implementation phase; **do not** ship unauthenticated debug routes |

## Sequence diagrams

### Normal run

```mermaid
sequenceDiagram
  participant Eng as Engineer
  participant API as DRF
  participant Orch as Executor
  participant DB as Postgres

  Eng->>API: POST execution (workflow_id, version_id)
  API->>API: membership check workspace
  API->>DB: insert Run(queued) + snapshot FK
  API->>Orch: enqueue / start
  Orch->>DB: StepAttempt running→completed + Events
  Orch->>DB: Run completed
  API-->>Eng: run timeline
```

### Approval pause

```mermaid
sequenceDiagram
  participant Orch as Executor
  participant GW as Policy gateway
  participant Appr as Approver
  participant DB as Postgres

  Orch->>GW: EffectIntent proposed
  GW->>DB: Run awaiting_approval + Approval pending
  Appr->>GW: grant (digest match, not expired)
  GW->>DB: Approval granted (single-use)
  GW->>GW: execute adapter
  GW->>DB: EffectIntent verified + Event
```

### Worker crash / replay

```mermaid
sequenceDiagram
  participant W as Worker
  participant DB as Postgres
  participant R as Replay service

  W->>DB: StepAttempt running
  Note over W: process crash
  W->>DB: reclaim stale attempt (at-least-once)
  W->>DB: new StepAttempt (do not delete history)
  R->>DB: Replay dry-run from version snapshot
  R-->>R: never call live write adapter
```

### Gated publish

```mermaid
sequenceDiagram
  participant Eng as Engineer
  participant API as DRF
  participant DB as Postgres

  Eng->>API: publish version
  API->>DB: ensure regression/comparison checks or explicit ack
  API->>DB: mark version published (immutable)
  Note over API: reject publish if open P0 tool risks on nodes
```

## Top 3 destructive failure paths → controls

| # | Failure | Prevention |
| --- | --- | --- |
| 1 | Replay/dry-run accidentally calls live write tool | Gateway refuses live adapters when `execution_mode ∈ {replay,dry_run,compare}`; fail closed with visible reason |
| 2 | Approval reused across runs/payloads | Unique single-use token; bind digest+run+expiry; deny on mismatch |
| 3 | Cross-tenant run inspect via UUID | Every GET filters `workspace_id` + membership; return 404 outside scope |

## Differentiation from chat

Chat (`/chat`, session WS) remains a **support** surface for drafting prompts. The product commitment is **inspectable workflow runs** with approvals and replay — not “talk to agents until something happens.”
