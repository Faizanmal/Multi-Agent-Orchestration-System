# Legal and security review prep — Phase 26

This checklist prepares review and does not represent attorney approval, an audit, or a certification.

## Counsel/privacy review

- Identify legal entity, contracting party, controller/processor roles, applicable jurisdictions, support/privacy contacts, governing law and venue.
- Review beta terms, warranty/liability limitations, user content/license, acceptable use, AI output responsibility, IP, suspension, termination, refunds, renewal, cancellation, tax and consumer rules.
- Review privacy notice: lawful basis, purposes, data subject rights, subprocessors, cross-border transfers, cookie/analytics consent, model-provider processing, age restrictions, breach notification, retention, backup deletion lag and contact routing.
- Validate whether recorded audit/billing events must be retained and document legal-hold/access policy.
- Verify paid offer and trial wording against Stripe Price IDs, checkout display, plan entitlement table, dunning, grace period and cancellation behavior.

## Security/customer review

- Provide architecture, tenant authorization model, RBAC matrix, encryption/key lifecycle, vulnerability process, incident response, backup/restore evidence, deletion behavior, audit integrity limits, provider subprocessors, data-region and egress boundary.
- Confirm audit facts are distinct from debug logs. Hash chains provide tamper evidence, not protection from a privileged operator deleting the whole store.
- Verify document workflow encryption keys, default 30-day purge job health, audit retention configuration, and backup lifecycle for the specific deployment.
- Confirm the customer can test non-production connectors with write-deny, idempotency, approval expiry, and evidence receipt.
- Record unresolved evidence as unknown; do not claim HIPAA, SOC 2, ISO, penetration-test completion, or enterprise-grade controls absent formal evidence.

## Launch gate

Public commercial launch stays blocked until qualified counsel reviews terms/privacy and deployment owner fills in provider/retention/contact facts. Product/security lead approves customer-facing control descriptions against a tested deployment. No document here substitutes for that approval.
