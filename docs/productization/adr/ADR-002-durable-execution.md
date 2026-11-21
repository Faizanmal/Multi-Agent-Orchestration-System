# ADR-002: Durable execution

**Status:** Accepted

## Decision

Persist runs in PostgreSQL (`WorkflowExecution` + new `StepAttempt` / run `Event`). Celery/Redis are brokers only — never sole business state. Replace reliance on `WorkflowOrchestrator.active_workflows` for authoritative status.

## Rollback

Flag `ORCH_DURABLE_RUNS`; if false, legacy memory map allowed for local debug only (not production).
