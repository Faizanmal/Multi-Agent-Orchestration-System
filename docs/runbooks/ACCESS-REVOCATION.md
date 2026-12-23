# Access revocation

1. Confirm incident scope and identify user, workspace memberships, active sessions, API keys, service accounts, and pending approvals.
2. Suspend the user account and revoke refresh sessions/tokens using the identity admin procedure. Remove workspace memberships and API keys; record each change with actor, target and incident correlation ID.
3. Revoke pending approvals and queued replay jobs. For active effects, stop new execution and reconcile provider state before retrying.
4. Revoke affected `IntegrationConnection` records in Settings → Integrations. Confirm credentials are cleared and tools no longer authorize.
5. Verify failed access with a viewer/non-member account and check audit evidence from a separate authorized admin account.
6. Record completion time, residual tokens/session expiry, affected resources, and accountable reviewer in the incident ticket.
