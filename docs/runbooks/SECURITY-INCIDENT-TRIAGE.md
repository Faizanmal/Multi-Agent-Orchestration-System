# Security incident triage

1. Open a high-severity alert and record incident ID, UTC start time, on-call owner, affected workspace IDs, and suspected event sequence range.
2. Use Settings → Audit trail. Filter `security.*`, `effect.*`, `approval.*`, `integration.*`, and `workflow.*`; correlate via `correlation_id`, approval/effect IDs, run evidence, and provider receipt. Confirm the event chain status before relying on the timeline.
3. Export the scoped CSV, preserve the original file read-only, and record its SHA-256 outside the affected account. Do not export secrets or raw customer payloads.
4. Check denied attempts, approvals, effect outcomes, replay mode, connector policy, actor role at event time, and current connector state. Mark ambiguous provider outcomes for reconciliation; do not retry automatically.
5. Contain using the access revocation and credential rotation runbooks. Preserve checkpoints, provider receipts, and DB snapshots.
6. Notify the security/privacy lead. Follow the disclosure runbook and applicable legal clocks. Record decisions and evidence access in the incident record.

If integrity verification fails, treat the audit timeline as incomplete. Compare with independently stored checkpoints and database backups. A valid in-database hash chain is not proof against a privileged operator who can rewrite the chain head and rows.
