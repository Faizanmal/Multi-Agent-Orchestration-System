# Canary release and product analytics (Phase 29)

## Backend feature switches

Feature keys are `durable_run_engine`, `replay`, `impact_diff`, `policy_gates`, `pricing`, and `product_analytics`. An unmanaged key preserves the installed behavior. In internal, invite-only, and small-cohort stages, only workspaces in the explicit allowlist receive the feature. Public stage enables all workspaces; a managed disabled key pauses it everywhere. Staff can set a key through `PUT /product/api/feature-flags/` with `{ "key", "enabled", "rollout_stage": "internal|invite_only|small_cohort|public", "workspace_allowlist": [workspace UUIDs], "reason" }`. Changes are written to the security audit stream. Authenticated workspace members can read their own workspace's effective flags. Feature delivery is decided on the backend; frontend visibility is not authorization.

Kill-switch behavior is intentionally feature-specific: new durable runs are rejected while existing run records remain intact; new replay jobs are rejected and an in-flight replay observes the switch at its next executor cancellation check and finalizes safely; impact-diff requests return unavailable; disabling policy gates blocks approval and all future effects (fail closed); pricing checkout is rejected. Existing approvals do not bypass the live policy check. Disabling product analytics prevents new product event writes. Webhook delivery and currently executing external provider calls cannot be recalled by a flag; revoke connector credentials/provider grants to stop a call already in progress. The workflow engine currently runs synchronously in the API process, so a durable-engine flag does not interrupt an in-flight engine call.

## Events and metric definitions

`ProductEvent` records the seven requested event names: `workflow_created`, `run_completed`, `approval_resolved`, `replay_completed`, `diff_viewed`, `regression_saved`, and `published_safe_version`. The workspace plus event key is unique for deduplication. Payload allowlist is limited to opaque workflow/run/version IDs, result status, duration, and a category. Prompts, document text, model output, credentials, and user-supplied properties are excluded. Membership `analytics_opt_out` prevents event collection for that user's action. Events use server-side lifecycle transitions rather than browser beacons.

Users can manage their own workspace setting at `/settings/analytics-privacy`; the API is `GET/PUT /product/api/analytics-preference/` scoped by `X-Workspace-ID`. Opt-out affects future optional product events only and does not remove security or billing audit records.

The internal dashboard at `/settings/product-analytics` consumes `/product/api/product-analytics/dashboard/` (staff only). Metric definitions (all from `ProductEvent`, never fabricated cards):

| Metric | Definition |
| --- | --- |
| First-run completion | Distinct workspaces with `run_completed` and `category=first_run` |
| 7/30-day active workspaces | Distinct workspaces with ≥1 `run_completed` in the window |
| Replay adoption | Distinct workspaces with `replay_completed` in 30 days |
| Safe publishes | Distinct workspaces with `published_safe_version` |
| Average run duration | Mean of `duration_ms` on `run_completed` when present |
| Time to recover | Mean ms from a `run_completed` with `status=failed` to the next `status=completed\|success` for the same workspace+`workflow_id` |
| Cases per published workflow | Count of `regression_saved` whose `workflow_id` appears in `published_safe_version` ÷ distinct published workflow IDs |
| False-block rate | Labeled only: share of `approval_resolved` denies whose `run_id` later has `category=false_positive`. Unlabeled denies → **Unknown** (not 0) |

Events carry a backend-derived cohort (`internal`, `invite_only`, `small_cohort`, `public`, `control`, or `unmanaged`). Cohort and canary-vs-control panels are descriptive counts with a minimum sample of 30 completed runs per arm before `sample_size_ok`. Cost and latency are not inferred from product events.

## Canary stages and stop conditions

1. **Internal:** staff workspaces only. Validate feature behavior and event collection against synthetic inputs.
2. **Invite-only:** allowlist named consenting workspaces with owner/operator coverage. Compare against the preceding control cohort.
3. **Small cohort:** expand only after at least 7 days of event collection and sufficient eligible observations for the change. Report counts and uncertainty; do not claim an improvement from small samples.
4. **Public:** promote only after required safety/reliability gates pass and owners sign off. Keep each feature switch operable independently.

Before each cohort, the release owner records the comparison window, matched workflow/tenant criteria, pre-canary baseline, eligible sample size from an observed-variance power calculation, and tolerances for completion integrity, failed/retried ratio, p95 duration, provider errors, and cost per comparable run. Promote only after the required safety regression suite passes, the calculated sample is reached, and the confidence interval for each adverse metric stays inside its preregistered non-inferiority tolerance. A missing baseline, inadequate sample, or material cohort mismatch is a hold (unknown), not a pass. Stop immediately and disable the relevant feature for new work if any tenant isolation leak, unauthorized/unsafe external write, or billing anomaly occurs. Roll back if a preregistered tolerance is breached or a reproducible regression appears in completed-run integrity, failed/retried ratio, queue time, provider errors, or cost. This repository has no verified Phase 29 baseline, so no numerical performance threshold or promotion claim is asserted here.

## Feedback and incident loop

Review product dashboard and operational run-health metrics weekly. Route reports to the release bug ledger with severity, workspace-safe correlation ID, reproducible fixture, owner, mitigation, and release decision. Track latency from persisted run records and queue/provider telemetry; use measured billing ledger charges and provider usage where available. The product event stream does not capture raw user content. For privacy requests, workspace membership opt-out blocks subsequent actor events; deletion/retention behavior must also account for the event's operational audit obligations.

## Rollout and rollback

Apply migrations first. Deploy API/admin controls and internal dashboard; create managed keys with the internal workspace allowlist before widening. Verify every flag read and write in audit records. Keep unknown metrics marked unknown. For rollback, disable or remove workspace IDs from the feature allowlist, leaving stored run/replay/event evidence intact. The `policy_gates` switch is fail closed. Do not disable policy checks to restore availability; repair the policy or connector permissions. For an external call already in flight, revoke the connection/provider credential separately.
