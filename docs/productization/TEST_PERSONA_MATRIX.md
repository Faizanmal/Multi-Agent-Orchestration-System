# Test Persona Matrix — Phase 00

Personas required for later authz/billing/approval coverage. **Status** reflects whether automated tests exist today.

| Persona | Intent | Surfaces to assert | Automated coverage today | Status |
| --- | --- | --- | --- | --- |
| Anonymous | Unauthenticated | Auth endpoints AllowAny; all tenant APIs 401; health AllowAny | Health AllowAny by design; no matrix suite | **PLANNED** |
| Member | Workspace member role | CRUD own agents/sessions; deny other workspace | User-scoped tests only (not workspace role) | **PARTIAL** |
| Admin | Workspace admin | Team/billing settings, membership mgmt | Settings/team UI exists; role enforcement unproven | **UNVERIFIED** |
| Superuser | Django staff/superuser | Admin site; elevated ops | Not exercised in Phase 00 | **UNVERIFIED** |
| Workspace A vs B | Two tenants | Cross-tenant IDOR on API, WS, files, reports, cache, billing | Coordination + agent ownership negative tests (user-level) | **PARTIAL** |
| Expired subscription | Past-due / free exhausted | 402/upgrade paths; no unpaid overage side effects | Quota middleware present; persona test absent | **PLANNED** |
| Denied approval | Approver rejects effect | No live write; audit trail | Approval model **MISSING** | **BLOCKED** (no contract) |

## Fixture labeling

When adding fixtures, name them explicitly as fixtures (e.g. `fixture_user_ws_a`, never real customer emails). Keep Stripe/LLM keys out of CI; use offline adapters by default.
