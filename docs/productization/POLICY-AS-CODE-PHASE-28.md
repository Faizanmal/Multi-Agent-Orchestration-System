# Policy as code (Phase 28)

## Enforcement model

Workspace policies are immutable, versioned JSON documents. A workspace without an active policy denies all proposed actions. A rule must explicitly scope provider, tool, resource, fields, maximum risk, and approver roles. A matching deny takes precedence. Destructive actions remain denied unless a matching allow rule explicitly sets `allow_destructive: true`. The engine is deterministic Python code; the model does not decide permissions.

Policies are checked during builder preflight, replay, effect proposal, and immediately before live credential access/provider execution. Each decision records its policy version, action dimensions, outcome, reason, run/workflow context, and timestamp. A changed or revoked active policy is therefore checked again for an already approved but not yet executed effect.

## Policy example

```json
{
  "schema_version": 1,
  "constraints": {
    "allowed_providers": ["mock_crm"],
    "allowed_regions": ["us"],
    "max_spend": "5.00",
    "denied_tools": []
  },
  "rules": [
    {
      "id": "crm-contact-update",
      "effect": "allow",
      "providers": ["mock_crm"],
      "tools": ["mock_crm.update_contact"],
      "resources": ["contact:*"],
      "fields": ["email", "status"],
      "max_risk": "medium",
      "approver_roles": ["workspace_admin", "approver"],
      "allow_destructive": false
    }
  ]
}
```

Action values are derived server-side from registered tool metadata and normalized parameters. Policy rule matching supports explicit exact values and `*` wildcards. Missing/unsupported action details do not match an allow rule.

## Review and use

Workspace admins create drafts through `/policy/api/workspaces/{workspace_id}/policies/`. Drafts can be deterministically tested, then reviewed by a different workspace admin, then activated. Activation locks the workspace row and retires the prior active policy atomically. Drafts do not affect live execution. Existing workspaces are intentionally not migrated to allow behavior; until a policy is activated, actions fail closed.

The workflow editor's Policy Preflight panel supports selecting a policy version, viewing the policy diff, running action preflight, inspecting per-action explanations, and generating a RegressionCase from a recorded policy evaluation. Preflight output describes proposals only; it is not evidence that an external action executed. Policy evaluation records are append-only and workspace scoped.

Key endpoints are rooted at `/policy/api/`:

- `workspaces/{id}/versions/` list/create draft
- `workspaces/{id}/versions/{version_id}/test/`, `/review/`, `/activate/`
- `workspaces/{id}/versions/{version_id}/?against={version_id}`
- `workspaces/{id}/preflight/`
- `workspaces/{id}/evaluations/{evaluation_id}/generate-case/`
- `workspaces/{id}/templates/` list/create workspace-scoped template

## Current limits

There is no organization/agency tenant model in this repository; templates are workspace scoped and cannot yet express an organization-wide ceiling inherited by multiple client workspaces. The engine currently applies basic provider, region, spend, denied-tool, effect, target, fields, risk, destructive, and approver-role constraints. Rich typed resource schemas, spend accounting semantics, and automatic workflow release-suite linkage require further validation. Policy-level tests and backend enforcement are present; browser E2E and staging deployment evidence are not yet established.
