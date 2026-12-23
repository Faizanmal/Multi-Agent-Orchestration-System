import apiClient from "@/lib/api";

export type ApprovalListItem = {
  id: string; revision: number; status: "pending" | "granted" | "denied" | "expired" | "revoked" | "consumed";
  workspace: {id: string; name: string}; workflow: {id: string; name: string}; run_id: string;
  requester: {id: string | null; name: string}; risk: string; deadline: string;
  connector: string; connection_ref: string; method: string; target: unknown;
  proposed_action: Record<string, unknown>; pre_action_snapshot: Record<string, unknown>;
  reason: string; source_artifact_id: string | null; approval_scope: string;
  intent_digest: string; approval_digest: string; assigned_to: string | null;
  comment: string; effect_status: string; audit?: Array<Record<string, unknown>>;
};
export type ApprovalFilters = {workflow?:string; risk?:string; workspace?:string; requester?:string; deadline_before?:string; deadline_after?:string; connector?:string; status?:string};
export async function loadApprovals(filters:ApprovalFilters={}):Promise<{ok:true;approvals:ApprovalListItem[]}|{ok:false;error:string}>{
  try {const r=await apiClient.getApprovals(filters as Record<string,string>);return {ok:true,approvals:(r.data.results||r.data) as ApprovalListItem[]}}
  catch(e:unknown){return {ok:false,error:(e as {message?:string})?.message||"Could not load approvals"}}
}
export async function getApproval(id:string):Promise<ApprovalListItem>{const r=await apiClient.getApproval(id);return r.data as ApprovalListItem}
