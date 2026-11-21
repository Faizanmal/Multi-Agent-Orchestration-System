# 01_04_PRODUCT_SCOPE_ARCHITECTURE

## Implementation requirements

Specify buyer jobs: create/version workflow, run, inspect failure, approve action, compare revisions, recover, publish safely.

Create user stories and end-to-end acceptance paths for agency owner, automation engineer, approver, and read-only auditor.

Design domain model and state diagrams using existing models first: Workflow, WorkflowVersion, Run, StepAttempt, Event, Artifact, EffectIntent, Approval, Replay, Comparison, RegressionCase, UsageLedger.

Write ADRs comparing incremental adaptation vs a rewrite for durable execution, replay capture, policy gateway, deployment. Choose an explicit strategy with rollback.

Define a thin vertical slice: document intake → structured extraction → review → export → replay → effect diff. Identify MVP and post-launch boundary.

## Contracts and technical decisions

Explicit versions and compatibility for workflow definitions and typed node contracts; optimistic concurrency for editor updates.

No workflow version mutation once a run references it. Event ordering must be monotonic per run.

Define source vs claimed truth for costs, proposed effects, actual effects, evidence and quality metrics.

## Tests and verification evidence

Validate schema/route proposals against existing backend and frontend; run tests after any seed contract code changes.

Create sequence diagrams for normal run, approval pause, worker crash/replay, and gated publish.

Review top three destructive failure paths; document how gateway/state machine prevents each.

## Mandatory acceptance gate

PASS when a developer can implement the vertical slice using unambiguous data and authorization contracts and the launch wedge is explicitly differentiated from generic chat/agent orchestration.

## Deliverables

Update actual source/tests/migrations/docs as appropriate, and create `docs/productization/evidence/PHASE-01.md` using `templates/PHASE_REPORT_TEMPLATE.md`. Name exact file paths, run real commands, record pass/fail outcomes, threat considerations, rollout and rollback. Report unknowns explicitly.
