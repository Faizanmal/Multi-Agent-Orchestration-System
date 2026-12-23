# Launch decision

**Decision: NO-GO for public launch and public signup expansion**  
**Assessment date:** 2026-11-28  
**Evidence:** [Phase 30 evidence report](evidence/PHASE-30.md)

The evidence supports continued local development only. It does not establish that a controlled deployment is ready for customers. There is no running staging or production target available in this assessment, no completed persisted browser journey, and no independent backup restore or worker-loss recovery proof. No individual has accepted residual risk; owners below are accountable roles pending named assignment.

## Launch blockers

| ID | Severity | Blocker and evidence | Owner | Required action to close |
| --- | --- | --- | --- | --- |
| L-30-01 | P0 | **Tenant isolation and realtime authorization are not independently proven end to end.** Phase 21 has positive local regression coverage, but its route matrix marks remaining tenant-owned APIs incomplete and live websocket group isolation unverified. | Application Security + Realtime Platform | On isolated staging, run a two-tenant negative-access sweep across every customer-owned API and authenticated WebSocket group. Preserve request IDs and test results; fix every foreign read/write or unauthorized group join. |
| L-30-02 | P0 | **Restore and data-loss recovery are unproven.** Phase 24 records no managed backup/PITR or restore drill; Docker Engine and `gcloud` are unavailable here. | SRE / Database Owner | Provision isolated staging backup and restore targets. Execute the documented checksum-verified restore and provider PITR drill; record RPO, RTO, sentinel checks, and a full document/run read. Verify retention and deletion lag before customer data is accepted. |
| L-30-03 | P0 | **Release-critical user journeys have not passed in a browser.** Six Playwright tests are discoverable, but no signup-to-workflow/approval/replay/diff/regression/payment journey ran against a deployment. | Release Engineering + QA | Run the persisted synthetic journeys on isolated staging with screenshots, traces, and server-side state assertions. Add approval, durable recovery, replay-zero-write, diff, regression gate, limits, and test-mode payment checks; review every failed/skipped case. |
| L-30-04 | P0 | **Legal, privacy, retention, and support disclosures are drafts.** The live source labels Terms and Privacy as drafts; support contact, entity, subprocessors, data location, and deployment retention are not verified. | Legal / Privacy + Product | Obtain qualified counsel approval, populate the actual entity/contact/provider/retention facts, verify the deployed deletion schedule and backup expiry, and confirm account/data request handling before public or commercial access. |
| L-30-05 | P1 | **Worker-loss recovery requires operator reconciliation.** A dry-run-first stale-task command now quarantines old in-progress tasks as failed and blocks normal API/UI retry until reconciliation. No worker-kill drill or actual effect-ledger reconciliation has been proven, and the independent durable workflow-run path remains unverified. | Workflow Runtime + SRE | In isolated staging, kill a worker during a synthetic no-write run and one controlled mock-effect run. Verify task quarantine, run/effect-ledger correlation, operator review, and that retry stays blocked until a separately authorized reconciliation procedure clears it. |
| L-30-06 | P1 | **Payment lifecycle is not verified.** Current browser coverage checks displayed server state and avoids checkout; webhook tests use fake signed events. No test-mode checkout, cancellation, retry, expiry, or reconciliation journey was performed. | Billing | Run the lifecycle against Stripe test mode with persisted server assertions and idempotent webhook replay. Confirm configured prices, tax/refund wording, and billing anomaly alerts. |
| L-30-07 | P1 | **Notification delivery reliability is incomplete.** The Phase 21 coverage matrix records no durable notification outbox/retry contract or dedicated delivery test. | Notifications Platform | Implement or document the supported delivery guarantees, retries, and failure state; test duplicate delivery and provider outage on staging. Keep this limitation explicit until closed. |
| L-30-08 | P1 | **Deployment and public health cannot be verified from this environment.** No local services listen on ports 3000/8000/8001; the health smoke fails to connect; Docker Engine is inaccessible; `gcloud` is not installed; no staging URL or public endpoint is configured. | Release Engineering | Provide an allowlisted staging URL and authorized read-only health/webhook probe path. Run candidate readiness, external HTTPS/API health, signed webhook delivery, migration, and rollback checks from outside the deployment network. |

The checked-in model registry omission discovered during this review has been fixed by importing the existing collaboration models from `backend/agents/models.py`. A full local migration autodetection check now reports no changes. This is local code evidence only; it does not replace validating the live schema and backup on staging.

## Capability matrix

“Local evidence” means automated code-level evidence from the repository, not deployment approval.

| Capability | Current evidence | Launch status |
| --- | --- | --- |
| Signup, login, workspace roles | Local workspace/auth regressions exist; browser signup/invitation journey is unrun. Full tenant route coverage remains incomplete. | **Partial; P0 open** |
| Document workflow | Synthetic document workflow and write-denied mock receipt are implemented; browser persistence journey is unrun. | **Partial; P0 open** |
| Restored demo | Deterministic synthetic demo fixture exists; no restored deployment/database or browser walkthrough was available. | **Not verified; P0 open** |
| Approvals | Local approval tests pass, including the policy kill switch preserving pending state. Real notification delivery is unverified. | **Partial; P1 open** |
| Durable runs and recovery | Durable run/event code and local dispatch tests exist. Worker-loss in-progress recovery remains manual and unproven in staging. | **Not launch ready; P1 open** |
| Replay | Local tests verify replay is isolated from live writes and cancellation is safe. No deployed/browser zero-write walkthrough was run here. | **Partial; P0 journey open** |
| Action impact diff | Local effect-diff tests cover changes and uncertainty; no browser/staging walkthrough was performed. | **Partial; P0 journey open** |
| Regression release gate | Backend release-gate tests exist; browser publish-block journey is only discovered, not executed. | **Partial; P0 journey open** |
| Limits and billing | Local metering and fake webhook evidence exists; real test-mode payment lifecycle and anomaly monitoring are unverified. | **Not launch ready; P1 open** |
| Secrets and logs | Repository has Secret Manager references, env-file exclusions, and redacted logging controls; no deployment IAM, live secret rotation, or CI log-redaction audit was performed. | **Partially reviewed; deployment proof required** |
| Migrations | Full local `makemigrations --check --dry-run --skip-checks` passes after model registration fix. No staging migration rehearsal or live schema inspection. | **Local pass; deployment proof required** |
| Backups and restore | Scripts and runbook exist; no real backup/PITR/restore drill. | **Not verified; P0 open** |
| Request and WebSocket auth | Local HTTP authorization and static websocket predicates have regression coverage; live ASGI/two-tenant websocket walkthrough is unverified. | **Partial; P0 open** |
| Legal, retention, support | Draft language discloses uncertainty, but no counsel approval, verified retention job, or configured support/privacy contact. | **Not launch ready; P0 open** |

## Rollout and rollback protocol

1. Keep the launch at **NO-GO**. Do not widen public signup, enable production connectors, or describe the platform as production-ready.
2. Close all P0 items in an isolated staging deployment. Keep synthetic data, mock connectors, replay write-deny, and Stripe test mode. Record a named operator and evidence artifact for each check.
3. After P0 closure, consider **INVITE-ONLY** with named workspaces and independently configured backend allowlists. Review safety, completion integrity, queue delay, provider errors, billing anomalies, and support reports against a recorded baseline. Unknown or under-sampled results mean hold.
4. Promote only after the owner review, legal approval, security review, restore evidence, and agreed measured thresholds are recorded. Public launch requires a new decision entry with all launch-blocking checks passing.
5. On any tenant leak, unauthorized write, replay write, billing anomaly, unrecoverable run/data loss, or breached release threshold, stop promotion immediately. Disable affected backend features, revoke compromised connector credentials, and route traffic to the last known healthy revision using `deploy/gcp/rollback-cloudrun.sh` after verifying its health.
6. Preserve audit/run evidence and additive schema. Do not reverse migrations or restore over production as a routine rollback. Restore only to an isolated target first, validate tenant boundaries and sentinels, then follow incident command approval and the tested recovery procedure.

## Prioritized 30/60/90-day roadmap

The roadmap is gated by observed user and reliability signals. There is no production cohort or representative user sample yet, so these are measurement and remediation priorities, not a feature-count plan.

| Window | Priority based on current evidence | Exit signal |
| --- | --- | --- |
| Days 0–30 | Close P0 isolation, restore, legal, and persisted-journey blockers; instrument real first-run completion, failed-run recovery, approval wait, replay/diff use, support issues, and opt-outs for consenting workspaces. | Staging evidence passes; every metric has an event definition and denominator; no unresolved P0. |
| Days 31–60 | Measure worker recovery, queue delay, p95 latency, provider failure, notification delivery, per-run cost, and payment support contacts. Fix the top verified causes of failed or abandoned workflows. | Named baseline and sample sizes; recovery and notification drills pass; cost and reliability tolerances approved. |
| Days 61–90 | Run a bounded invite-only cohort. Prioritize improvements by observed task completion, repeat usage, time to recover, support burden, and false-block reports. Expand only if safety and non-inferiority gates pass. | Independent cohort comparison with uncertainty, zero safety stop conditions, named risk acceptance, and a fresh launch decision. |

