# PHASE: 16 / Run Capture and Provenance

**STATUS:** BLOCKED

## BASELINE

- commit: `5af492b0a8ba6d9b3df3c8a3ab511734dc298d65` (shared working tree includes prior phase changes)
- runtime: Python 3.13 / Django 6.0.10; frontend TypeScript; API test database was ephemeral SQLite. Production database, provider systems, and browser E2E were unavailable.
- selected paths: `backend/orchestration_contracts/models.py`, `backend/orchestration_contracts/provenance.py`, `backend/orchestration_contracts/views.py`, `backend/orchestration_contracts/migrations/0003_run_provenance.py`, `backend/orchestration_contracts/tests_provenance.py`, `backend/workflow_builder/views.py`, `backend/workflow_builder/serializers.py`, `frontend/src/app/(dashboard)/runs/[runId]/page.tsx`, `frontend/src/lib/api.ts`, `docs/productization/adr/ADR-004-replay-capture.md`
- assumptions: recorded step logs and effect intents are the available dependency inventory. If a provider call is absent from those records, it cannot be presumed replayable. Credentials, session data, email/phone fields, and chain-of-thought fields are scrubbed from new run snapshots and events.

## CHANGES

- files: added canonical JSON hashing, scrubbed run capture, replay fidelity assessment, workspace-scoped manifest/evidence/preflight endpoints, inspector controls, and tests. Completed/failed/cancelled runs get a manifest after the run is persisted; legacy runs get one on first authorized manifest/evidence/preflight inspection.
- migrations: `orchestration_contracts.0003_run_provenance` adds immutable `RunManifest`, hash-chain fields on `RunEvent`, and a stable event timestamp field. Existing events are retained with blank hashes and report an invalid/incomplete chain; no false backfill integrity claim is made.
- manifest contents: workflow snapshot/version/hash, scrubbed input digest and value, output/errors, provider/model and token/cost evidence when present, effect intents, artifact digests and provenance routes, and explicit unavailable version metadata. Clock timestamps are captured. Randomness and upstream data changes are labeled unsupported unless represented in recorded artifacts/logs.
- API contracts: `GET /workflow-builder/api/executions/{id}/manifest/`, `/evidence/`, and `/replay_preflight/`. They use the existing execution queryset authorization (currently workflow owner scoped). Evidence is JSON with scrubbed run data and hashes; it contains no credential fixture. Replay preflight reports `writes=false` and stays incomplete if the dependency inventory is incomplete.
- UI routes: `/runs/{runId}` now shows manifest/hash validation, event-chain validity, replay readiness, and an evidence bundle download. Artifact provenance entries link back to the authorized run inspector.
- flags: no new feature flag. Routes inherit run inspector authentication and owner filtering. API capture for older runs occurs on authorized GET and creates a one-time immutable manifest.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m compileall -q workflow_builder orchestration_contracts` (from `backend/`) | PASS | Backend modules compiled. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend/`) | PASS | Run inspector and API client type checked. |
| `python -c "... call_command('makemigrations','orchestration_contracts','--check','--dry-run')"` (from `backend/`, Daphne omitted from in-process settings) | PASS | No changes detected for orchestration contracts. |
| Focused Django test runner for `orchestration_contracts.tests_provenance` (in-memory SQLite, Daphne omitted, execution-only URLConf) | PASS | 5 tests passed: manifest hash stability, secret/PII redaction, event immutability/hash, artifact provenance link, cross-tenant 404, evidence export, missing/expired fixture status, incompatible schema, and read-only replay declaration. |
| `git diff --check` | PASS | No whitespace errors; Git reports existing LF/CRLF conversion warnings in unrelated files. |
| Browser walkthrough / live provider fixture capture | BLOCKED | No browser session or provider integration environment was available. |

- browser proof: not run; frontend type checking passed only
- test executed vs suggested: API tests verify captured fixture metadata and readiness classification in synthetic in-memory data. No live upstream fixture capture is implemented; external live responses are labeled unsupported.

## SECURITY

- authz/tenant tests: API tests verify an authenticated owner can read its manifest/evidence and a user from a different workspace receives 404. Current `WorkflowExecutionViewSet` restricts runs by workflow owner; workspace-member shared access remains unavailable through this endpoint.
- threat mitigations: server-side scrubber removes values keyed as credentials, tokens, cookies, sessions, contact fields, chain-of-thought/internal reasoning; email, bearer-token, and long-number patterns in text are redacted. New event rows are immutable and hash chained; manifests are one-to-one, immutable, and hashed. Evidence hashes are integrity checks only and do not assert truth. Replay preflight is read-only and enumerates unavailable/unsupported dependencies.
- remaining risks: **mandatory PASS gate BLOCKED.** Inventory completeness is currently explicitly false because tool registry/prompt/policy versions and unlogged provider calls are not captured. Existing event rows have no retroactive hash chain. No exact live fixture capture with allowlist, consent, and TTL is available. UI/browser and real replay were not exercised. Hashes are not signed and do not prove who authored data or that model output is true. Legacy run input/output database values predate the new persistence scrubber and were not rewritten; old records can contain sensitive data that API redaction alone does not erase. Retention/redaction is inherited from run retention and has not been verified in production.

## OPERATIONS

- deployment: apply `orchestration_contracts.0003_run_provenance`; deploy API and UI together. No secrets, provider response bodies, or hidden reasoning should be added to fixture capture without an explicit allowlist, consent, TTL, encryption, and redaction review.
- migration: additive. Test migration applied successfully in the isolated SQLite Django suite. PostgreSQL/Cloud SQL migration and lock behavior were not validated. Existing rows remain readable but their hash fields remain blank.
- rollback: hide inspector controls and disable manifest/evidence/preflight routes. Keep migration/schema and preserve existing manifests/events; do not truncate audit evidence. Roll forward when re-enabling.
- monitoring: alert on manifest capture failures, manifest hash mismatch, invalid event chains, scrubber regressions, incomplete replay inventory, and attempts to request unsupported dependencies.

## UNVERIFIED

- environmental restrictions: Daphne startup blocks in this Windows sandbox; tests omitted Daphne in-process and used a restricted URLConf. Redis was unavailable. No deployment database or browser session was available.
- dependencies: provider response fixtures, KMS-backed fixture encryption, retention scheduler, and signature/key management for evidence bundles are not configured/verified.
- manual checks: no browser provenance links or evidence download; no exact/replay fixture from a real provider; no crash/retry test against a durable production DB; no tests for concurrent event writers under PostgreSQL.
- model-quality uncertainty: provenance hashes validate the captured representation only. They cannot validate extracted claims or LLM truthfulness. Missing prompt/policy/tool versions and hidden upstream dependencies make replay fidelity partial.

## NEXT

- before PASS: persist and version complete tool/provider/prompt/policy metadata; implement explicitly allowlisted, consented, TTL-bound encrypted read-only fixtures; migrate/hash legacy events with a documented trust boundary; run browser inspector/evidence checks and replay tests against staging PostgreSQL; verify retention/redaction and RBAC for sensitive trace views.
