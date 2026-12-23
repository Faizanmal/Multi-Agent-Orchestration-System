# Phase 21 authn/authz regression coverage matrix

Status means current executable evidence in this repository, not a percent of routes. Tenant A and B are unrelated by default; any shared privilege is stated.

| Surface | Principal/privilege exercised | A→B negative or isolation assertion | Automated evidence | Status |
|---|---|---|---|---|
| Workspace listing/selection/admin gate | A admin, B member, B viewer in A | A cannot select B; viewer cannot use A admin gate; list contains only memberships | `authentication.tests_workspaces.WorkspaceAuthorizationTests` | Covered |
| Audit events/export | workspace admin vs viewer/nonmember | same 404 for missing/foreign workspace and viewer; no foreign events | `authentication.tests_audit_stream.AuditStreamTests` | Covered |
| Documents | A admin and unrelated B admin | B cannot retrieve A case while scoped to B | `workflow_builder.tests_document_workflow.DocumentWorkflowE2ETests.test_case_from_foreign_workspace_is_hidden` | Covered |
| Connector credentials and tool policy | A admin and unrelated B admin | connection list is membership-scoped; foreign revoke returns 404 and remains active | `api_integrations.tests.test_tenant_access.IntegrationTenantAccessTests` | Covered |
| Approvals/effects | requester/member, eligible reviewer, foreign user | foreign user cannot read/decide; digest, expiry, replay and one-time execution negatives | `orchestration_contracts.tests_approvals.ApprovalInboxTests` | Covered |
| Replay/effect compare | workspace member/admin | foreign workspace candidate and tampered manifest rejected; replay writes remain disabled | `orchestration_contracts.tests_replay_jobs.ReplayJobTests` | Covered |
| Publish/release gates | editor/admin, viewer, revoked role | unsafe/missing fixture/stale revision/role revocation block publication | `orchestration_contracts.tests_release_gates.ReleaseGatePublishAPITests` | Covered |
| Session websocket group | authenticated member of A/B | selected workspace must be a member and session owner/workspace must match | `agents.tests_websocket_tenant_security` (static predicate regression) | Predicate covered; live ASGI test unavailable here |
| User notification websocket group | authenticated user A | user A cannot subscribe to B's user group | `agents.tests_websocket_tenant_security` | Predicate covered; live ASGI test unavailable here |
| Agent websocket group | authenticated owner/nonowner | non-owner cannot join B's agent group | `agents.tests_websocket_tenant_security` | Predicate covered; live ASGI test unavailable here |
| OAuth callback/session lifecycle | callback state, access and refresh tokens | forged/replayed state, expired/revoked/reused refresh tokens fail | `authentication.tests_oauth_state.OAuthStateSecurityTests`; `authentication.tests_token_lifecycle.TokenLifecycleRegressionTests` | Covered |
| Billing webhook | unauthenticated provider callback | forged signature rejected before receipt; fake signed event idempotently processed | `billing.tests.test_webhook_signatures.StripeWebhookSignatureTests` | Covered (fake only) |
| SSRF, upload and URL input | untrusted URL/document inputs | localhost/private/metadata, rebinding, redirect and unsafe archive cases denied | `security.tests_phase12`; `security.tests_phase21`; `security.tests_injection_documents` | Covered by mocked DNS/local fixtures |
| Prompt injection and Markdown | untrusted document/chat content | actions remain policy denied; HTML/script/unsafe links removed | `security.tests_injection_documents`; `frontend/src/components/chat/SafeMarkdown.test.tsx` | Covered |
| Workflow schemas and nested tool JSON | editor/user-provided node/tool inputs | cycles, invalid schema, nested/wrong-type/oversized/unicode payloads fail safely | `workflow_builder.tests_validation`; `security.tests_phase21` | Covered |
| Notification outbox delivery | notification worker/retry privilege | durable outbox/idempotency contract not implemented as a separate model in the inspected code | no dedicated test | **Gap / launch blocker for reliable outbox guarantees** |
| Remaining tenant-owned routes (agents, coordination, MCP, plugins, reports, analytics, billing UI, webhooks, pipeline APIs) | member/viewer/admin varies by endpoint | exhaustive per-route matrix is not yet automated; use each app's endpoint policy test before public signup | Existing app-specific tests; not an exhaustive two-tenant sweep | **Incomplete** |

Tests use locally created users/workspaces, fake credentials, mocked DNS, in-memory fixtures, and signed fake Stripe payloads. No test intentionally sends requests to third-party APIs. Live websocket/ASGI execution and sandbox egress checks still require a staging-owned environment with outbound policy enforcement.
