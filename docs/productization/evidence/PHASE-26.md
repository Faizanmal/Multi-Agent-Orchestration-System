# PHASE: 26 / Pricing, positioning, and buyer documentation

**STATUS:** PARTIAL — source copy, product documentation, research plan and quota-aware scenario calculator are implemented. Mandatory buyer acceptance is not yet demonstrated in a deployed clean-browser flow, and actual provider marginal costs/pricing experiments are unavailable.

## BASELINE

- commit: shared working tree; no isolated baseline commit recorded.
- runtime: Next.js 16 frontend; Django billing entitlements; Windows development environment, Node and Python available.
- selected paths: landing/documentation/legal copy, opt-in demo funnel events, billing entitlements and pricing scenario calculator.
- assumptions: target segments are automation agencies and small engineering teams; initial price points are internal research anchors only. No static price was changed or advertised.

## CHANGES

- files: `frontend/src/app/page.tsx`; `frontend/src/app/documentation/page.tsx`; `frontend/src/app/terms/page.tsx`; `frontend/src/app/privacy/page.tsx`; `frontend/src/lib/demo-funnel.ts`; `frontend/src/components/demo/PublicDocumentDemo.tsx`; `frontend/src/components/onboarding/FirstRunWizard.tsx`; `docs/productization/POSITIONING-PRICING-PHASE-26.md`; `docs/productization/BUYER-INTERVIEWS-PHASE-26.md`; `docs/productization/LEGAL-SECURITY-REVIEW-PREP-PHASE-26.md`; `docs/productization/pricing_model.py`; `docs/productization/tests/test_pricing_model.py`; `docs/productization/tests/test_public_docs.py`.
- migrations: none.
- API contracts: public `/documentation` now documents auth, workspace selection, document, billing and Stripe webhook endpoints. Funnel names distinguish `invite_link_clicked` and `paid_trial_cta_clicked` from completed invite/subscription outcomes. No new conversion backend endpoint was added.
- UI routes: `/` positioning updated around inspect/recover/safely update; `/documentation` expanded; `/terms` and `/privacy` disclose beta/legal-review status and deployment-specific retention facts; landing links to usage/billing docs.
- flags: no plan, entitlement, Stripe price ID, or active price experiment changed. Demo funnel remains opt-in and session-only.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m unittest discover -s docs/productization/tests -v` | PASS | 8 tests: backend entitlement parity; rate-injected cost formula and quota rejection; storage cap precondition; static route links, documentation anchors, and proposal/execution language. |
| `python docs/productization/pricing_model.py --plan free --usage-json '{"ai_tokens":100000,"tool_invocations":100,"seats":2,"replays":2,"storage_bytes":536870912,"replay_compute_minutes":10,"storage_gib_month":0.5,"support_hours":0.25}' --rates-json '{"model_usd_per_million_tokens":10,"tool_usd_per_call":0.01,"replay_compute_usd_per_minute":0.02,"storage_usd_per_gib_month":0.1,"seat_usd_per_month":2,"support_usd_per_hour":20}'` | PASS | Outputs modeled direct cost `$11.25` and contribution `-$11.25` from explicitly supplied test-only rates; output flags it is not a quote or reconciled cost. It is not a vendor cost finding. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend`) | PASS | Initial run caught and corrected a stale funnel event type; final run exited 0. |
| `node node_modules/vitest/vitest.mjs run src/lib/demo-funnel.test.ts src/components/demo/PublicDocumentDemo.keyboard.test.tsx src/components/onboarding/FirstRunWizard.keyboard.test.tsx` (from `frontend`) | PASS | 3 files, 7 tests passed. Covers privacy opt-in behavior, truthful demo failure state, and keyboard onboarding/demo flow. |
| `git diff --check -- <Phase 26 source/docs paths>` | PASS | No whitespace errors; existing LF→CRLF warning only. |
| `node node_modules/next/dist/bin/next build --webpack` (from `frontend`) | FAIL | Next.js stopped at `EBUSY` while removing `frontend/.next/standalone`, a locked build directory. No source compile error was emitted; production build proof is unavailable. |
| Browser walkthrough and visual screenshot review at actual public URL | NOT RUN | Deployment URL/credentials and a runnable server are unavailable in this environment. Static route/anchor checks are not a visual or public deployment check. |
| Pricing experiment and provider invoice reconciliation | NOT RUN | No customer interviews, provider rate cards/invoice exports, representative load, or verified marginal cost series were provided. |

- browser proof: no new screenshots captured or reviewed during Phase 26. Landing includes the synthetic parser preview and an explicitly illustrative CRM comparison; the latter is not a real CRM run. Phase 23 contains earlier local demo proof, not a current deployed-site buyer walkthrough.
- test executed vs suggested: static link/anchor and quota parity tests ran; actual service workflow through the new docs, production asset links, visual/mobile screenshot checks, pricing calculator against reconciled costs, and buyer comprehension experiments remain unverified.

## SECURITY

- authz/tenant tests: no authorization policy changed in this phase. Docs call out workspace scope and role-specific server checks; browser/API authz tests remain in prior phase evidence.
- threat mitigations: funnel events are opt-in and session-only; event names now indicate CTA clicks rather than completed invite or payment. Example calculator rates are caller supplied and outputs include `not_a_quote_or_reconciled_cost`. Legal/privacy pages explicitly say draft/review required, disclose unknown deployment retention, and avoid compliance certification claims. Proposal and executed-effect states are explained separately.
- remaining risks: counsel has not approved Terms/Privacy language. Deployment-specific backup lifecycle, data region, purge-job schedule, support/privacy contact and subprocessors are not verified. No HIPAA/SOC 2 or other compliance certification is claimed.

## OPERATIONS

- deployment: no deploy or production Stripe changes. Price assumptions remain internal; checkout amounts continue to be driven by configured Stripe Price IDs.
- migration: none.
- rollback: revert the Phase 26 source/docs and the funnel event label changes; no schema or price changes need reversal. Preserve prior legal copy only if counsel requires it; do not hide the review-needed status without actual approval.
- monitoring: current opt-in analytics records local/session event sequence and optionally sends event name + timestamp. It does not link invite acceptance or Stripe subscription outcomes. Maintain that limitation until server-confirmed, privacy-reviewed attribution is added.

## UNVERIFIED

- environmental restrictions: actual public deployment host was unavailable; no clean-browser or buyer interview was run.
- dependencies: real vendor unit costs, shared infra allocation, payment fees, retention/backup costs, support cost, customer willingness to pay, and price elasticity are unknown.
- manual checks: follow docs through persisted sample run and recovery; review desktop/mobile screenshots and document link affordances; confirm billing exact prices/renewal/cancellation via test Stripe; interview agency owner, workflow engineer, and security/operations approver; counsel/privacy review; verify staging cleanup and backup deletion lag.
- unknown integration claims: provider webhooks and integrations vary by configured capability; docs instruct users to treat unverified integrations as experimental. No specific customer integration was validated in this phase.

## NEXT

- mandatory acceptance gate: **PARTIAL / not yet PASS**. Confirm an actual buyer can explain inspect/recover/safe update in 30 seconds, complete the real persisted sample in minutes, and find truthful billing/security limits; capture and review current desktop/mobile screenshots. Obtain measured provider/shared costs before choosing public paid prices. Have qualified counsel review Terms/Privacy before public commercial launch.
