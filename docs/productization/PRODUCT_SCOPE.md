# Product Scope — Launch Wedge

**Product direction:** “Run AI workflows you can inspect, recover, and safely update.” This is the target outcome. It is not a claim that deployed recovery or safe rollout has been proven.
**Primary buyers:** AI automation agencies and small engineering teams operating workflows on behalf of clients.

## Intended launch wedge (not generic chat)

| In wedge (MVP) | Out of wedge (post-launch / keep beta) |
| --- | --- |
| Versioned workflows with immutable snapshots for runs | Free-form multi-agent chat as the product |
| Durable runs with inspectable step history | In-memory-only orchestrator as source of truth |
| Approval-gated consequential effects | Unrestricted MCP `file_system` / live writes |
| Replay + effect diff without live writes | Competitive multi-agent demos as core path |
| Workspace-scoped authz fail-closed | DEBUG AllowAny convenience surfaces |
| Usage ledger with source vs claimed cost | Fabricated savings / reliability % |

Chat, coordination, intelligence, plugins, and pipelines remain available where they already exist but are **not** the launch promise. The current decision is **NO-GO for public launch**. Keep customer data and production connectors out until the P0 evidence in `LAUNCH_DECISION.md` is complete.

## Buyer jobs

1. **Create / version workflow** — author a typed graph; save a new immutable version.
2. **Run** — start a run bound to a specific workflow version + workspace.
3. **Inspect failure** — see which step failed, why, artifacts, and recovery actions.
4. **Approve action** — grant a narrow, expiring approval for a proposed effect.
5. **Compare revisions** — diff workflow versions and/or run effect manifests.
6. **Recover** — inspect failure and use a verified, safe recovery path. Worker-loss recovery still requires staging proof, and uncertain effects must remain quarantined until reconciled.
7. **Publish safely** — promote a version only after gated checks (no silent live tools).

## Personas & user stories

### Agency owner
- As an owner, I invite engineers/approvers into a **workspace** and see usage/billing without reading another client’s data.
- **E2E acceptance:** Owner in Workspace A cannot list Workspace B workflows/runs (404). Billing status reflects A only.

### Automation engineer
- As an engineer, I create a workflow version, run it on a fixture document, and open the run timeline.
- **E2E acceptance:** Run references immutable version hash; editing draft does not mutate that version; failure shows step + error + retry CTA.

### Approver
- As an approver, I review a proposed effect (method, integration, payload digest) and approve or deny before any live write.
- **E2E acceptance:** Denied approval never invokes write adapter; approved action binds workspace+actor+integration+method+digest+run+expiry and is single-use.

### Read-only auditor
- As an auditor, I view runs, artifacts, approvals, and audit events but cannot execute tools or publish.
- **E2E acceptance:** Viewer role gets 403 on execute/approve/publish; can GET run timeline and export audit CSV of non-secret fields.

## MVP vs post-launch boundary

**MVP vertical slice:** document intake → structured extraction → human review → export artifact → replay (dry-run) → effect diff.  
**Post-launch:** multi-provider routing polish, plugin marketplace execution, pipeline workers, competitive coordination UX, rich analytics predictions.
