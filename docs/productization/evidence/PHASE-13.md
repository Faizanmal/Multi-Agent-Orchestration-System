# PHASE: 13 / Injection and Document Safety

**STATUS:** BLOCKED

## BASELINE

- commit: `5af492b0a8ba6d9b3df3c8a3ab511734dc298d65` (working tree also contains earlier phase changes)
- runtime: Python 3.13, Django project; Next.js/React frontend; deployment targets include Cloud Run (Phase 12 evidence)
- selected paths: `backend/security/`, `backend/agents/services/agent_coordinator.py`, `backend/agents/services/workflow_orchestrator.py`, `backend/agents/services/multimodal_processor.py`, `backend/orchestration_contracts/effects.py`, `backend/authentication/gdpr_service.py`, `backend/authentication/models_gdpr.py`, chat renderers and this report
- assumptions: server code is the authorization boundary; model output and all dynamic capability descriptions are untrusted; external infrastructure settings are not inferred from repository configuration

## CHANGES

- files: added `backend/security/trust.py`, `backend/security/injection.py`, `backend/security/fixtures/prompt_injection_corpus.json`, and `backend/security/tests_injection_documents.py`; updated workflow context assembly, document provenance, orchestration, approval risk, export consent/expiry, and three chat renderers; added `frontend/src/components/chat/SafeMarkdown.tsx` and its test
- migrations: none required; consent values use the existing text field and export expiry uses the existing `expires_at` column
- API contracts: agent commands now require strict JSON envelopes; tool names/arguments must match server schemas; model-selected integration calls are limited to read methods; sensitive export identifiers require an explicit, current `data_export_pii` consent
- UI routes: chat Markdown uses a shared renderer with raw HTML, remote images, and unsafe URL schemes disabled
- flags: `DATA_RETENTION_DAYS` (default 365) and `DATA_EXPORT_RETENTION_DAYS` (default 7); retention cleanup runs only when `check_data_retention` is invoked

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m unittest security.tests_injection_documents security.tests_phase12 -v` (from `backend/`) | PASS | 20 tests passed. Includes malicious instruction corpus, schema rejection, PII/token redaction, source range/hash citation checks, SSRF/DNS rebinding/redirect, path traversal, ZIP bounds, MCP tool allowlist, and replay adapter tests. |
| `python -m compileall -q security agents/services/agent_coordinator.py agents/services/workflow_orchestrator.py agents/services/multimodal_processor.py orchestration_contracts/effects.py authentication/gdpr_service.py authentication/models_gdpr.py` (from `backend/`) | PASS | Python syntax compilation completed. |
| `python manage.py check` (from `backend/`) | BLOCKED | Project setup fails before Django checks because `celery` is not installed (`ModuleNotFoundError`). |
| `python -m ruff check ...` (from `backend/`) | BLOCKED | Ruff is not installed in this environment. |
| `node node_modules/vitest/vitest.mjs run src/components/chat/SafeMarkdown.test.tsx` (from `frontend/`) | PASS | 2 adversarial rendering tests passed. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend/`) | PASS | TypeScript check completed with no diagnostics. |
- browser proof: not run; renderer tests use server-side React rendering
- test executed vs suggested: commands above were executed; no production deployment, real provider calls, or managed database/KMS tests were run

## SECURITY

- authz/tenant tests: command policy rejects unknown tools, extra fields, free-form ReAct commands, and write-method integrations; actual integration execution continues through the existing registry/connection policy. This phase did not add a database-backed multi-tenant integration test for injection cases.
- threat mitigations: trust labels are assigned during server context assembly; document text receives untrusted provenance and suspicious-input classification; citations must match the supplied artifact hash and exact text range; orchestrator tool calls use typed JSON and a server-owned schema; suspected injection blocks tool actions; provider writes remain routed through the durable Action Gateway and human approval; action risk is set by server classification; final responses/context redact common PII and token patterns; secret-named result fields are removed; logs no longer include raw ReAct output; errors sent to the model are generic; chat rendering escapes text and disables raw HTML, remote images, and unsafe URL schemes.
- remaining risks: **mandatory gate BLOCKED**. `UserDataExport.data` and workflow data remain ordinary database JSON fields; no envelope/KMS encryption configuration or production database encryption settings were verified. The regex classifier and LLM behavior have model-quality uncertainty; deterministic allowlists constrain effects, but there is no broad provider-backed adversarial evaluation proving all prompt-injection variants harmless. Retention cleanup has no confirmed scheduler. ClamAV is optional unless `DOCUMENT_CLAMD_REQUIRED=true`. The backend direct export path has no demonstrated UI/API consent workflow in this phase.

## OPERATIONS

- deployment: deploy the backend and frontend changes together; set retention values deliberately; for production, configure managed database encryption and key access/rotation independently, and set `DOCUMENT_CLAMD_REQUIRED=true` only when the scanner endpoint is provisioned and monitored
- migration: no schema migration; deploying the consent choice is backward compatible with existing rows. Existing exports remain stored as before and are not retroactively encrypted or expired by deployment alone.
- rollback: revert this phase’s code and frontend renderer changes as one release; no DB schema rollback is needed. Preserve audit/approval records. If reverting, keep the prior connection/action gateway controls from earlier phases in place.
- monitoring: track denied tool actions by policy reason without raw content; alert on repeated injection classifications, scanner unavailability, and expired exports awaiting cleanup; do not log document contents or tool payloads

## UNVERIFIED

- environmental restrictions: Cloud Run egress enforcement, task sandbox isolation, managed KMS availability, database at-rest encryption, and IAM separation for decryption were not inspected or proven here
- dependencies: `celery` and `ruff` are absent in the current Python environment; Django system checks and Ruff checks therefore did not run
- manual checks: no browser-driven XSS review, production consent UX, scheduled retention job, managed KMS rotation, or full red-team/model-quality benchmark was exercised
- evidence integrity: citation helper verifies the caller-provided artifact hash and exact extracted text slice; a production artifact store must bind the range to an immutable verified artifact record

## NEXT

- next phase only if mandatory gate satisfied: do not claim PASS until managed encryption/key operations and scheduled retention are evidenced, the consent control is wired into the export route, and adversarial tests cover the deployed workflow and policy gateway end to end
