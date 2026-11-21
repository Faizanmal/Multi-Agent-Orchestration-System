# ADR-004: Replay capture

**Status:** Accepted

## Decision

Replay stores input snapshot + version id + recorded read-only fixtures. Execution mode `replay` uses sandbox/dry-run adapters only. Unsupported effect types fail closed with visible reasons. No fallback to live write tools.

## Rollback

Disable Replay UI/API via flag; historical Replay rows remain read-only.
