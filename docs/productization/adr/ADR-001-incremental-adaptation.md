# ADR-001: Incremental adaptation vs rewrite

**Status:** Accepted  
**Date:** 2026-11-22

## Context

We need durable execution, replay capture, policy gateway, and safer deployment without abandoning Django/Next.js, existing agents, billing, or workflow_builder data.

## Options

| Option | Pros | Cons |
| --- | --- | --- |
| A. Big-bang rewrite (new stack / greenfield run engine) | Clean model | Breaks data, delays launch, high risk |
| B. Incremental adaptation | Reuses VisualWorkflow/Execution, Celery, JWT, Stripe | Dual paths temporarily; requires discipline |
| C. Strangler with parallel engine | Isolation | Two sources of truth until cutover |

## Decision

**Option B — Incremental adaptation** with explicit satellite tables (`StepAttempt`, `EffectIntent`, `Approval`, `Artifact`, `Replay`, `Comparison`) and additive columns on `VisualWorkflow` / `WorkflowExecution` / `WorkflowVersion`. Keep Django + Next.js + Celery + Channels.

## Rollback

- Feature-flag new execution path (`ORCH_DURABLE_RUNS=false` → legacy in-process orchestrator).
- Migrations additive-first; destructive drops only in later sequenced migrations after backup.
- Revert flag + deploy previous image; do not delete run history.

## Consequences

- Temporary dual workflow stacks (`agents` vs `workflow_builder`) documented; converge on workflow_builder as definition SoT.
- Chat/coordination remain, outside launch wedge SLA.
