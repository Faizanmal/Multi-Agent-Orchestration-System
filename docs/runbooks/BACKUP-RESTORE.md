# Audit backup and restore

1. Restore database and encrypted media to an isolated environment from a verified backup. Keep production connectors disabled.
2. Compare audit sequence, latest hash, and independently stored checkpoint objects (when configured). Run `python manage.py verify_audit_chain`.
3. If verification fails or an external checkpoint is unavailable, stop promotion and preserve both the original backup and restore logs for incident review.
4. Restore KMS access and application secrets from the secret manager, not from database backups. Validate with a read-only provider check.
5. Reconcile provider-side actions since backup time using receipts and customer/provider records before any workflow resumption.
6. Approve recovery with a second operator. Record backup age, missing interval, checkpoint comparison, connector status, and recovery decision.

Current limitation: repository implementation verifies an in-database SHA-256 chain but does not provide a configured external WORM checkpoint service. Use deployment tooling to export/checkpoint the head independently before relying on restore detection.
