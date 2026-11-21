# ADR-003: Policy / action gateway

**Status:** Accepted

## Decision

All consequential tool/MCP/integration writes go through a server-side policy gateway that:
1. Validates typed inputs
2. Checks workspace connection allowlist + membership
3. Requires Approval for consequential effects
4. Separates proposed vs verified effects
5. Blocks live adapters for replay/dry-run/compare/demo

LLM output is never authorization.

## Rollback

`ORCH_POLICY_GATEWAY=false` only in local DEBUG; production must fail closed if gateway disabled.
