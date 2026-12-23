# Phase 25 release bug ledger

Open items below block the Phase 25 acceptance gate. Owners are roles pending assignment to named maintainers.

| ID | Severity | Reproduction | Mitigation | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| QA-25-01 | P0 | Run `pnpm test:e2e` against isolated staging with fresh synthetic tenant; verify signup through persisted export, recovery, replay/diff, regression case, and gated publish. No runnable app services were available for this execution. | Keep publish/release blocked until required browser proof and backend state assertions pass. | Release Engineering | Open; release blocker |
| QA-25-02 | P1 | Terminate a worker during an in-progress run, reconnect the browser, and compare authoritative run state with the event timeline. Existing recovery behavior requires reconciliation for interrupted in-progress steps. | Reconcile before user retry; preserve evidence and prohibit duplicate external effects. | Workflow Runtime | Open |
| QA-25-03 | P1 | Run concurrent workflow, reconnect-storm, slow-DB, provider-throttle, and synthetic webhook-spike profiles on owned staging resources; inspect saturation and recovery. No Locust runtime/service was available. | Do not publish capacity or SLO claims until measurements exist; enforce test quotas and no-write proxy. | SRE | Open |
| QA-25-04 | P1 | Exercise keyboard and a screen reader through onboarding, designer, inspector, approvals, diff, and export on desktop and mobile. Only narrow component keyboard tests ran; assistive technology was not available. | Block release on keyboard traps, inaccessible status announcements, or missing focus/labels. | Accessibility QA | Open |
| QA-25-05 | P1 | Execute test-mode billing state, cancellation, webhook replay, expiry and retry journeys with test Stripe and persisted server assertions. This environment had no Stripe test service/session. | Keep billing lifecycle marked unverified; no live charges. | Billing | Open |
| QA-25-06 | P2 | Run the full journey suite in clean Chrome and mobile Chrome; capture screenshots and browser→API→worker trace IDs. Current suite only passed discovery. | Do not use test listing as release evidence; collect screenshot and trace artifacts on staging. | QA Engineering | Open |

## Release rule

Any open P0 or P1 item blocks public release. An authorized, time-bounded override must be recorded through the release gate with a reason and audit event; a green UI alone is not sufficient. This ledger does not itself grant an override.
