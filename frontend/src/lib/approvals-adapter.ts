/**
 * Approvals adapter — orchestration_contracts Approval API not exposed yet.
 * Typed empty/unavailable states only (no fake pending queue).
 */

export type ApprovalListItem = {
  id: string;
  integration: string;
  method: string;
  payloadDigest: string;
  status: "pending" | "granted" | "denied" | "expired";
};

export type ApprovalsLoadResult =
  | { ok: true; approvals: ApprovalListItem[]; unavailableReason?: string }
  | { ok: false; error: string };

export async function loadApprovals(): Promise<ApprovalsLoadResult> {
  // Contract tables exist server-side; public list route not shipped yet.
  return {
    ok: true,
    approvals: [],
    unavailableReason:
      "Approval list API is not mounted yet. Effect approvals will appear here once the policy gateway is wired.",
  };
}
