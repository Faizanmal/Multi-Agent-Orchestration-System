# PHASE: 14 / Metering, Quotas, and Billing

**STATUS:** BLOCKED

## BASELINE

- commit: `5af492b0a8ba6d9b3df3c8a3ab511734dc298d65` (working tree includes earlier phase work)
- runtime: Python 3.13, Django, React/Next.js; production target and database configuration are not verified in this environment
- selected paths: `backend/billing/`, `backend/agents/services/groq_service.py`, `backend/agents/views.py`, `backend/agents/workflow_views.py`, `backend/agents/consumers.py`, `backend/Multi_model_Intelligence/services.py`, `backend/authentication/models.py`, `backend/agents/models.py`, `backend/orchestration_contracts/models.py`, `backend/api_integrations/registry.py`, `backend/orchestration_contracts/effects.py`, `backend/workflow_builder/views.py`, `backend/backend/settings.py`, `frontend/src/lib/api.ts`, `frontend/src/hooks/useWebSocket.ts`, `frontend/src/app/(dashboard)/settings/billing/page.tsx`
- assumptions: existing `free`, `pro`, `premium` names remain equivalent to their current tiers; calendar-month quota periods continue the existing message-metering contract

## CHANGES

- files: added `UsageLedger`, atomic `UsageCounter`, active run reservations, AI token reservations, Stripe webhook receipts, plan entitlement mapping, `billing.context`, atomic usage admission, retry-safe run/message request keys, billing reconciliation command, focused backend tests, invoice/usage billing overview; added seat admission on `WorkspaceMembership.save`, cumulative storage admission for workspace `Message.file_attachment` uploads, and replay/comparison admission on their durable model creates
- migrations: `backend/billing/migrations/0003_metering_ledger_and_stripe_receipts.py`; includes subscription trial/grace/order fields, invoice currency/order fields, workspace-level persistent storage quota, usage ledger/receipt tables, and a PostgreSQL append-only ledger trigger. The migration was syntax-checked but not applied.
- API contracts: metered chat and run starts require `Idempotency-Key`; billing reads resolve one authorized workspace from `X-Workspace-ID` (or require exactly one membership); checkout and portal require workspace admin; ledger events carry workspace/run/step/provider/tool, unit, quantity, measurement flag, source, and unique event key
- UI routes: `/settings/billing` displays plan/status, measured monthly messages, runs and gateway tool calls, provider-reported Groq tokens, current workspace seats, measured cumulative message attachment bytes, replay/comparison ledger counts, Stripe invoice records, and explicitly scoped coverage; no invoice total is inferred from provider usage
- flags: `BILLING_METERING_ENFORCEMENT` defaults to `true`; `BILLING_GRACE_PERIOD_DAYS` defaults to 7; legacy plans explicitly map `free`→`free`, `pro`→`pro`, `premium`→`premium`

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m compileall -q billing agents/services/groq_service.py agents/consumers.py agents/workflow_views.py agents/views.py api_integrations/registry.py workflow_builder/views.py orchestration_contracts/effects.py backend/settings.py` (from `backend/`) | PASS | Python source compilation succeeded, including WebSocket admission and modified backend integration entry points. |
| `python -m py_compile backend/billing/migrations/0003_metering_ledger_and_stripe_receipts.py` (from repository root) | PASS | Migration syntax compiled; database application was not run. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend/`) | PASS | TypeScript check completed with no diagnostics. |
| `git diff --check` | PASS | No whitespace errors; Git reported existing LF/CRLF conversion warnings on unrelated files. |
| `python manage.py test billing.tests -v 2` (from `backend/`) | BLOCKED | With default environment, Django stops before test discovery because `DEBUG=False` and the development `SECRET_KEY` is rejected. Retried with `DEBUG=true` and a test-only `SECRET_KEY`; it produced no setup output for 60 seconds and was interrupted. |
| `python -c "import stripe"` (from `backend/`) | BLOCKED | Stripe SDK is absent from the current Python environment, although `backend/requirements.txt` declares `stripe>=15.6.1`. |
| `python -m unittest billing.tests.test_metering billing.tests.test_webhooks -v` (from `backend/`) | BLOCKED | Direct unittest invocation has no configured Django settings; these are Django database tests and must run through the project test runner. |
- browser proof: not run
- tests added: `backend/billing/tests/test_metering.py` covers idempotent usage, changed-payload key reuse, workspace-scoped billing reads, expired grace downgrade, measured AI settlement, storage/replay/comparison usage idempotency, seat limits, and a PostgreSQL parallel-final-quota race; `backend/billing/tests/test_webhooks.py` covers forged Stripe workspace metadata, signed duplicate webhook delivery, invalid signatures, and stale subscription events. These Django database tests were not executed in this environment.

## SECURITY

- authz/tenant tests: billing status reads do not accept workspace selection through query parameters; the selected workspace must be an actual membership. Checkout/portal require an admin membership. Integration invocation metering runs only after connection/workspace policy resolution; approved effects are metered at execution.
- threat mitigations: unique immutable ledger event keys; database row locking around quota admission; active concurrency reservations released idempotently; AI quota reserves a conservative request budget before Groq calls and settles using provider-reported token counts; message and workflow endpoints reject duplicate idempotency keys; Stripe signature verification precedes receipt creation; receipts store payload hashes rather than raw payloads; Stripe event and subscription/invoice timestamps prevent older events from reverting newer snapshots; workspace metadata alone cannot select a billing customer; Stripe failures return generic API errors; payment failures receive a bounded configured grace period; existing run records are not removed on downgrade.
- remaining risks: **mandatory gate BLOCKED.** Storage accounting currently covers newly created workspace `Message.file_attachment` bytes only; deletions are not credited, existing object inventory is not seeded, and other storage persistence paths are not registered. Seat gating runs through `WorkspaceMembership.save`; ORM `bulk_create` is rejected and ORM identity-changing `update` calls are rejected, but direct SQL/database writes bypass application admission. Replay/comparison gate durable `Replay`/`Comparison` model creates, but no corresponding API route was found in current source. Groq service calls and non-stream `MultiModelIntelligenceService` provider calls reserve before invocation and settle against reported tokens; metered workspace streaming is denied until usage can be settled reliably. Other direct/background model calls and MCP/local tool paths are not comprehensively instrumented. Existing legacy run routes outside the modified workflow views may still need admission review. The request-scoped metering and Stripe handlers were not exercised against a live database/provider. Application-level ledger immutability is provided generally; database trigger installation is PostgreSQL-only and was not verified against the deployed database.

## OPERATIONS

- deployment: deploy migration and backend before enabling UI changes; `BILLING_METERING_ENFORCEMENT` defaults on, so perform a quota snapshot/reconciliation and confirm legacy tier equivalence before rollout. Confirm Stripe webhook secret, configured price IDs, Stripe retry policy, database row-lock behavior, and PostgreSQL trigger support.
- migration: apply `billing.0003.metering_ledger_and_stripe_receipts`; retain existing `MonthlyUsage` message counts as the compatibility source. New run/tool/token/storage counters start at zero because historical measurements are not reliable; storage remains a conservative forward-only count until an inventory reconciliation seeds existing stored bytes.
- rollback: disable `BILLING_METERING_ENFORCEMENT` to stop hard quota denials while retaining metering; keep webhook receipts and usage ledger for audit. Roll back application code only after active run reservations settle. Do not drop ledger or receipt data as part of rollback.
- monitoring: schedule `python manage.py reconcile_billing`; alert on failed/stale webhook receipts, reconciliation mismatches, repeated quota denials, old AI reservations, run reservations, and Stripe API errors. Report measured platform usage separately from Stripe invoice amounts.

## UNVERIFIED

- environmental restrictions: database engine/locking, PostgreSQL trigger execution, Stripe secret and endpoint settings, Stripe event delivery/retry configuration, and production price IDs were not verified
- dependencies: Stripe SDK is missing in the current interpreter; Django test startup was blocked by local settings/runtime, so database migrations and tests were not applied/run
- manual checks: no live checkout, cancellation, renewal, refund, trial expiry, payment retry, active-run downgrade, pending-approval downgrade, multi-workspace billing page, or invoice reconciliation was exercised
- measurement gaps: non-Message storage writes/deletion reconciliation, direct/background model usage, some legacy run/tool entry points, and optional spending caps remain unmeasured or ungated; Stripe invoice data only includes records synchronized by received events or the reconciliation command
- reconciliation: the command reconciles canonical Stripe subscriptions/invoices and repairs quota concurrency projections; it requires an operational scheduler and credentials, neither confirmed

## NEXT

- next phase only if mandatory gate satisfied: close storage lifecycle/bypass paths and legacy run-path review; instrument every enabled model/tool provider and MCP/local tool; run the PostgreSQL race suite and signed Stripe webhook suite; apply migration on staging; reconcile against Stripe; verify downgrade/pending approval behavior before PASS
