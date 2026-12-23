# PHASE: 15 / Document Workflow

**STATUS:** BLOCKED

## BASELINE

- commit: `5af492b0a8ba6d9b3df3c8a3ab511734dc298d65` (working tree includes earlier phase work)
- runtime: Python 3.13, Django 6.0.10, React/Next.js; deployment target is Cloud Run, but production database, Secret Manager bindings, OCR binaries, and browser E2E environment were not available here
- selected paths: `backend/workflow_builder/document_workflow.py`, `backend/workflow_builder/document_views.py`, `backend/workflow_builder/models.py`, `backend/workflow_builder/migrations/0008_document_workflow.py`, `backend/workflow_builder/management/commands/`, `backend/security/documents.py`, `backend/requirements.txt`, `backend/backend/settings.py`, `frontend/src/app/(dashboard)/documents/page.tsx`, `frontend/src/lib/api.ts`, `frontend/src/lib/navigation.ts`, `frontend/src/components/layout/Sidebar.tsx`, `docs/productization/templates/INVOICE_REVIEW_WORKFLOW.v1.json`
- assumptions: invoice fields are the first supported schema; no document contents are sent to an AI provider; an authenticated, workspace-scoped API is the artifact viewer, so no signed URL is generated; the safe mock export is the only enabled export mode

## CHANGES

- files: added an invoice intake/review UI and dedicated API with sample upload, supported file validation, local PDF text extraction and image/scanned-PDF OCR, typed schema extraction, quality issues, field provenance, qualitative confidence labels, correction/rejection, run event timeline, and digest-verifiable mock export receipt
- data protection: original bytes, extracted text, proposed values, and review corrections are stored together as Fernet-encrypted `DocumentWorkflowCase.encrypted_payload`; case and artifact records are workspace-scoped and carry schema/revision/hash/retention metadata. Database-visible filenames are opaque; the original filename is inside the encrypted payload. Idempotency keys are stored as SHA-256 digests.
- migrations: `backend/workflow_builder/migrations/0008_document_workflow.py`; adds case, event, and mock receipt records. The migration applied successfully to the ephemeral SQLite test database. `makemigrations workflow_builder --check --dry-run` reported no workflow-builder model drift.
- API contracts: `POST /workflow-builder/api/documents/` requires `X-Workspace-ID`, editor membership, and `Idempotency-Key`; list/detail/retry/review/export are workspace-scoped. Retry and export are idempotent. A request for `mode=production` returns 409 until a document-specific exact approval and Action Gateway adapter are implemented.
- UI routes: `/documents`; field selection highlights verified extracted-text offsets, unknown fields remain explicit, corrections show before/after values, the run timeline lists each workflow stage, and receipt view verifies payload and receipt digests.
- template: `docs/productization/templates/INVOICE_REVIEW_WORKFLOW.v1.json` defines intake → validation → OCR/parse → extraction → quality → human review → read-only mock export.
- flags: `DOCUMENT_WORKFLOW_ENABLED` defaults to `false`; `DOCUMENT_WORKFLOW_FERNET_KEYS` must be provided by the deployment secret store; `DOCUMENT_WORKFLOW_RETENTION_DAYS` defaults to 30. Multiple comma-separated Fernet keys permit decrypting old records while the first key encrypts new records; use `rotate_document_workflow_keys` to re-encrypt existing payloads. Run `purge_document_workflows` on a schedule.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `python -m compileall -q workflow_builder security billing authentication` (from `backend/`) | PASS | Modified backend code compiled. |
| `python -m py_compile workflow_builder/migrations/0008_document_workflow.py` (from `backend/`) | PASS | Migration syntax compiled. |
| `node node_modules/typescript/bin/tsc --noEmit` (from `frontend/`) | PASS | UI and API client type check completed without diagnostics. |
| `python -c "import json; from pathlib import Path; json.loads(Path('docs/productization/templates/INVOICE_REVIEW_WORKFLOW.v1.json').read_text()); print('template JSON valid')"` (from repository root) | PASS | Published template definition parses as JSON. |
| `python -c "... call_command('makemigrations','workflow_builder','--check','--dry-run','-v','1')"` (from `backend/`, with Daphne removed from the in-process test settings) | PASS | `No changes detected in app 'workflow_builder'`. |
| Focused Django API test runner for `workflow_builder.tests_document_workflow` (in-memory SQLite, document-only URLConf, Daphne omitted in-process) | PASS | 8 tests ran; 7 passed and the synthetic PDF extraction test was skipped because `pypdf` is not installed in this runtime. The suite passed sample intake → correction → approval → mock export, receipt verification, duplicate upload/key reuse, corrupt-file retry, injection classification, cross-tenant denial, review rejection, and feature-flag denial. |
| `python -c "... process_document(SAMPLE_INVOICE, ...); rotate_ciphertext(...); ..."` (from `backend/`) | PASS | Local parsing returned vendor, invoice number, total, and two line items with evidence; key rotation decrypt check passed. Measured extraction time in this invocation: 328 ms. Provider charge: measured $0 for the local-only path. Infrastructure cost: unknown. |
| `git diff --check` | PASS | No whitespace errors. Git emitted existing LF/CRLF conversion warnings on unrelated modified files. |
| Full global `makemigrations --check` | BLOCKED | It reported pre-existing model/migration drift in `agents` (legacy model removals/indexes). No unrelated migration was generated. |
| Synthetic PDF OCR / browser E2E | BLOCKED | `pypdf`, `pypdfium2`, and `pytesseract` are absent from the current interpreter; the PDF test is present but skipped. No browser/server session was available for an unaided UI run. |

- browser proof: not run; frontend TypeScript passed, but no browser walkthrough was performed
- test executed vs suggested: API E2E used the safe synthetic text invoice because runtime PDF libraries are absent. The generated synthetic PDF fixture test remains enabled when `pypdf` is installed. Image/scanned-PDF OCR and production storage were not exercised.

## SECURITY

- authz/tenant tests: case list/detail/export/review/retry resolve workspace membership; write operations require admin/member role; foreign workspace IDs are denied; stored idempotency keys are hashed; database filenames are opaque; uploaded bytes and extracted/reviewed content remain encrypted in the workspace case payload.
- threat mitigations: server-side byte/page/pixel/ZIP limits and format sniffing; optional ClamAV scan where configured; local OCR/parser only (no AI provider call); untrusted document classification; strict invoice field names and correction types; React text rendering rather than HTML injection; workspace row locks and unique hashes/idempotency; append-only step events; production connector mode is rejected; mock export has `external_write=false` and both receipt/payload digest verification.
- remaining risks: **mandatory gate BLOCKED.** Browser acceptance has not been demonstrated. Production connector export is intentionally disabled; enabling it requires an exact `EffectIntent`, reviewer approval, connection ownership/policy check, and idempotency through the Action Gateway. Fernet keys are supplied through environment configuration; production Secret Manager/KMS provisioning and access separation are not verified. PDF OCR depends on installed `pypdfium2`/Tesseract; the current interpreter lacks these packages. `source_text` is returned to authenticated workspace members over the API; access logging, transport TLS, and database backups are deployment responsibilities.

## OPERATIONS

- deployment: install `backend/requirements.txt` (including `pypdf`, `pypdfium2`, and `pytesseract`); the backend Dockerfile already installs Tesseract. Inject `DOCUMENT_WORKFLOW_FERNET_KEYS` from the deployment secret store without logging it; set `DOCUMENT_WORKFLOW_ENABLED=true` only after key, migration, and OCR readiness. Keep the feature flag false for rollback/maintenance.
- migration: apply `workflow_builder.0008_document_workflow`. SQLite migration application was observed in the focused test; PostgreSQL/Cloud SQL locking and binary-field capacity were not validated. New payload storage is metered through the workspace storage quota.
- rollback: set `DOCUMENT_WORKFLOW_ENABLED=false`; retain encrypted case rows and all active decryption keys. Do not drop migration tables or remove keys until the retention purge has deleted all corresponding cases and backups have expired. Application rollback can follow after in-flight review/export requests drain.
- monitoring: schedule `python manage.py purge_document_workflows`; alert on 503 encryption failures, OCR unavailable/page-limit issues, storage quota denials, failed receipt digest verification, stale retention rows, and failed purge/key-rotation jobs. Track server extraction milliseconds separately from provider charge and unknown infrastructure cost.

## UNVERIFIED

- environmental restrictions: Daphne startup blocks in this Windows sandbox while creating an asyncio socket pair; tests ran with Daphne omitted only in the test process. Global URL checks also import an unrelated route whose runtime dependency `speech_recognition` is missing. Redis was unavailable; the focused document API tests used in-memory SQLite and a restricted URLConf.
- dependencies: current interpreter lacks `pypdf`, `pypdfium2`, and `pytesseract` although the backend requirements declare them; therefore PDF extraction/OCR is unverified here. Production secret key injection, ClamAV configuration, database encryption/backup controls, and retention scheduler are unknown.
- manual checks: no browser upload/edit/highlight walkthrough; no scanned PDF/image OCR; no signed URL flow (none is issued); no Cloud Run / Cloud SQL deployment; no production connector export (disabled by design); no multi-user approval assignment; no PDF OCR timeout/performance test on 200-page documents.
- model-quality uncertainty: extraction is deterministic label/line matching, not a calibrated model. Unrecognized invoice layouts stay unknown/partial and require reviewer correction; it is not a general-purpose OCR accuracy claim.

## NEXT

- before PASS: install/runtime-verify PDF/OCR dependencies and run the synthetic PDF/image tests; perform browser intake → correction → review → mock export and inspect every event; configure managed encryption key delivery and retention scheduling in staging; validate on the production database engine. Keep production connector export disabled until the exact approval/action-gateway integration is implemented and verified.
