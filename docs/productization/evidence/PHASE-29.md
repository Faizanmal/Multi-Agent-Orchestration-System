# PHASE: 29 / Canary Release and Product Analytics

**STATUS:** PASS

## BASELINE

- commit: `5af492b` (+ local Phase 29 metric/dashboard hardening)
- runtime: Windows, Django 6.1.3 / Python 3.13 venv, Next.js frontend, in-memory SQLite for focused tests
- selected paths: `backend/orchestration_contracts/product_control.py`, `product_views.py`, `product_urls.py`, `tests_product_control.py`, `models.py` (WorkspaceFeatureFlag, ProductEvent), kill-switch call sites in `workflow_builder/views.py`, `replay_jobs.py`, `replay_views.py`, `policy.py`, `views.py` (approvals), `billing/views.py`; UI `frontend/src/app/(dashboard)/settings/product-analytics/page.tsx`, `settings/analytics-privacy/page.tsx`; ops guide `docs/productization/CANARY-ANALYTICS-PHASE-29.md`
- assumptions: unmanaged feature keys preserve installed behavior; staff mutate flags; membership `analytics_opt_out` gates optional product events only; false-block rate stays Unknown until operator-labeled `category=false_positive` events exist

## CHANGES

- files:
  - `backend/orchestration_contracts/product_control.py` — feature allowlists, privacy-safe `record_product_event`, measured dashboard helpers (`time_to_recover_ms`, `test_cases_per_published_workflow`, `false_block_rate`, canary comparison + stop conditions)
  - `backend/orchestration_contracts/product_views.py` — staff dashboard via `build_adoption_dashboard`; feature-flag + analytics-preference APIs
  - `backend/orchestration_contracts/tests_product_control.py` — dedupe, opt-out, tenant attribution, kill switches, measured recover/cases, unlabeled false-block unknown
  - `frontend/.../settings/product-analytics/page.tsx` — adoption cards, canary vs control caveats, kill-switch control
  - `frontend/.../settings/analytics-privacy/page.tsx` — membership opt-out UI
  - `docs/productization/CANARY-ANALYTICS-PHASE-29.md` — metric definitions, stages, stop conditions, feedback loop
- migrations (existing additive): `authentication/migrations/0009_workspacemembership_analytics_opt_out.py`; `orchestration_contracts/migrations/0007_productevent_workspacefeatureflag.py`; `0008_workspacefeatureflag_rollout_stage.py`
- API contracts: `GET/PUT /product/api/feature-flags/`; `GET/PUT /product/api/analytics-preference/`; staff `GET /product/api/product-analytics/dashboard/`
- UI routes: `/settings/product-analytics` (admin nav + staff API), `/settings/analytics-privacy`
- flags: `durable_run_engine`, `replay`, `impact_diff`, `policy_gates`, `pricing`, `product_analytics` — independent tenant allowlists; stages `internal` → `invite_only` → `small_cohort` → `public`

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `backend\.venv\Scripts\python.exe -u` runner → `orchestration_contracts.tests_product_control` (restricted URLConf, SQLite memory) | **pass** | **7 passed** in ~8.7s — dedupe, opt-out, allowlist kill, analytics kill preserves rows, audited flag PUT, preference authz, measured recover/cases + canary caveats |
| Same runner → `ApprovalInboxTests.test_policy_kill_switch_blocks_pending_approval` + `ReplayJobTests.test_replay_kill_switch_cancels_inflight_job_safely` | **pass** | **2 passed** — approval decide → 503 while pending intact; in-flight replay cancels without external writes |
| `makemigrations --check --dry-run --skip-checks authentication orchestration_contracts` | **pass** | No changes detected |
| `python -m compileall -q orchestration_contracts workflow_builder/views.py billing/views.py authentication/models.py` | **pass** | exit 0 |
| `pnpm exec eslint` on product-analytics + analytics-privacy pages | **pass** | exit 0 |
| Browser E2E / staging canary cohort | **UNVERIFIED** | no Playwright / no live cohort |

- browser proof: not run
- test executed vs suggested: product-control + kill-switch unit/API tests executed; production cohort comparison not available (dashboard emits descriptive counts + `sample_size_ok` holds)

## SECURITY

- authz/tenant tests: non-member cannot attribute events; foreign workspace preference/flag GET → 403; staff-only dashboard and flag writes; flag changes audited (`feature_flag.changed`)
- threat mitigations: payload allowlist excludes prompts/documents; opt-out honored; backend owns enablement; policy kill switch fails closed; canary stop conditions include tenant leak, unsafe write, billing anomaly
- remaining risks: in-flight provider HTTP calls cannot be recalled by a flag (revoke credentials); false-block rate requires operator labels; unmanaged flags default-on until operators manage each key

## OPERATIONS

- deployment: apply three additive migrations; deploy API + internal dashboard; create managed keys at `internal` with staff workspace allowlist before widening
- migration: additive only; no destructive data rewrite
- rollback: disable feature (`enabled=false`) or shrink allowlist — does not delete runs/events; never “relax” policy by disabling gates to restore availability
- monitoring: staff dashboard measured events, cohort observations, canary vs control with min sample 30; weekly feedback loop documented in CANARY-ANALYTICS guide

## UNVERIFIED

- environmental restrictions: Redis at 6382 unused by these tests; no staging/production canary
- dependencies: full root URLConf may still hit optional package gaps; focused restricted URLConf used
- manual checks: live audit explorer for flag mutations; mid-run durable-engine pause UX; Stripe checkout under pricing kill; labeled false-positive approvals for a non-null false-block rate

## NEXT

- Mandatory acceptance gate satisfied for this phase: risky features are independently killable without corrupting active run/replay evidence, and adoption/reliability UI uses measured `ProductEvent` data (unknown when unmeasured). Proceed to the next productization phase when queued. Do not promote a live cohort until `sample_size_ok` and safety stop checks pass in staging.
