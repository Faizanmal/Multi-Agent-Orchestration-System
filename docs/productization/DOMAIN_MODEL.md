# Domain Model — Map First, Then Extend

## Mapping (desired → existing)

| Desired contract | Existing artefact | Status |
| --- | --- | --- |
| Workflow | `workflow_builder.VisualWorkflow` (+ JSON nodes/edges) | PARTIAL — add required `workspace` FK |
| WorkflowVersion | `workflow_builder.WorkflowVersion` | PARTIAL — must become immutable once referenced by a run |
| Run | `workflow_builder.WorkflowExecution` | PARTIAL — add version FK, workspace, monotonic event seq |
| StepAttempt | *(none)* — closest `agents.Task` / `TaskExecution` / `node_results` JSON | **MISSING** → new model |
| Event | `webhooks.EventLog` / auth `AuditLog` | PARTIAL — need run-scoped ordered events |
| Artifact | *(none)* — media/file fields ad hoc | **MISSING** → new model |
| EffectIntent | *(none)* | **MISSING** → new model |
| Approval | *(none)* — template string only | **MISSING** → new model |
| Replay | *(none)* — RL buffer ≠ run replay | **MISSING** → new model |
| Comparison | *(none)* | **MISSING** → new model |
| RegressionCase | *(none)* | **MISSING** → new model |
| UsageLedger | `billing.MonthlyUsage` | PARTIAL — extend provenance (source vs claimed) |

**Do not duplicate** `VisualWorkflow` / `WorkflowExecution` blindly. Prefer additive columns + new satellite tables.

## State machines

### WorkflowVersion
`draft_editable` → `published` → (`superseded`).  
**Rule:** once any Run references a version, snapshot fields are immutable.

### Run
`queued` → `running` → (`awaiting_approval` | `completed` | `failed` | `cancelled`) → `running` (resume).  
Atomic transitions only; never delete run rows on Celery retry.

### EffectIntent
`proposed` → (`approved` | `denied` | `expired`) → `executing` → (`verified` | `failed` | `reconcile_needed`).  
Dry-run / replay / comparison stay in `proposed` simulation lane — **no** transition to `executing` against live adapters.

### Approval
`pending` → (`granted` | `denied` | `expired`).  
Binding: workspace + actor + integration + method + payload_digest + run_id + version_id + expiry. Single-use; no broad reusable slips.

## Truth classes (source vs claimed)

| Claim | Source of truth | UI label |
| --- | --- | --- |
| Token/cost estimate | Model/provider stub or estimator | “Estimate” |
| Billed usage | `MonthlyUsage` / Stripe invoice | “Confirmed” |
| Proposed effect | `EffectIntent` payload before exec | “Proposed” |
| Actual effect | Provider receipt / idempotent result | “Verified” |
| Evidence | `Artifact` + run Event stream | “Evidence” |
| Quality metric | Evaluation/Comparison record | “Measured” / “Claimed” if heuristic |

Never present estimates or proposed effects as verified.

## Compatibility & concurrency

- Workflow definition `schema_version` integer on version snapshot; node contracts typed by `node_type` + JSON Schema id.
- Editor updates: optimistic concurrency via `VisualWorkflow.updated_at` / `version` compare-and-swap; conflict → 409.
- Run events: `sequence` BIGINT monotonic per `run_id` (unique constraint).

## Authorization contract (every entry point)

Fail closed: actor must have `WorkspaceMembership` for the row’s `workspace_id`.  
Browser-supplied workspace IDs are hints only — server resolves membership.
