# Credential rotation

1. Identify provider, workspace, connection ID, key version, scopes, and integrations using the credential. Never copy the credential into tickets or audit metadata.
2. Create the replacement secret at the provider, grant only required scopes, and validate it through an isolated read-only probe.
3. Rotate the stored connection key through the authorized integration admin path. Confirm the `integration.key_rotated` event includes actor/workspace/connection but no key material.
4. Test allowed read/write tool policy with a non-production fixture; verify replay/dry-run remains write-blocked.
5. Revoke the old provider key and old KMS/Fernet key only after all consumers have moved. Retain a short, approved recovery window if policy permits.
6. Monitor auth failures, tool denials, and provider receipts; document key IDs, timestamps, operator, and rollback trigger. Do not place key bytes in audit events.
