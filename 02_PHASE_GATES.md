# 02_PHASE_GATES

Phase reporting and gates (must apply every time)

At the end of each phase, create `docs/productization/evidence/PHASE-XX.md` and report in chat:

```
PHASE: XX / exact title
STATUS: PASS | PARTIAL | BLOCKED
BASELINE: commit, runtime, selected paths, assumptions
CHANGES: files, migrations, API contracts, UI routes, flags
VERIFICATION: exact executed commands + pass/fail counts + browser proof
SECURITY: authz/tenant tests, threat mitigations and remaining risks
OPERATIONS: deployment, migration, rollback, monitoring
UNVERIFIED: environmental restrictions, dependencies, manual checks
NEXT: next phase only if mandatory gate satisfied
```

## Evidence rules

Distinguish test executed from test suggested. Use screenshots only from real UI under test. Test fixtures must be labeled fixtures. Do not quietly ignore failed checks. If a test is flaky, capture failure and determine root cause. If a phase is blocked, finish the safe portions, mark exact blockers and stop before destructive actions.

## Mandatory blocking gates

- No newly introduced cross-tenant data disclosure via any surface (API, WebSocket, worker, file, report, cache, billing).
- No real-world writes from dry-run, comparison, replay, public demo, or unapproved tool request.
- No irreversible migration without backup/rollback design and rehearsal.
- No signup/payment exposed publicly without reliable tenant, billing and limits enforcement.
- No new advertised feature without a working success path and at least one failure/recovery path.
- No production promotion if auth bypass, credential leak, approval reuse, or major SSRF/RCE risk remains open.

## Evidence quality

Prioritize a green end-to-end workflow with inspectability and secure approvals over superficial coverage. Feature completion means usable user journey, server-side enforcement, observability, tests, docs and accessible UI — not merely a component that renders.
