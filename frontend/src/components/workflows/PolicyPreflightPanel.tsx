'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import apiClient from '@/lib/api';
import { useWorkspace } from '@/contexts/WorkspaceContext';
import { Button } from '@/components/ui/button';

type PolicyVersion = { id: string; version: number; policy_version: string; status: string; rules: unknown[]; tested_at?: string | null; reviewed_at?: string | null; created_by?: string; reviewed_by?: string | null };
type Evaluation = { evaluation_id: string; action: { tool: string; resource: string; fields: string[] }; decision: { allowed: boolean; reason: string; requires_approval: boolean; policy_version: string } };

export function PolicyPreflightPanel({ workflowId, revision, nodes, workflowVersionId }: {
  workflowId: string; revision: number; nodes: { id: string; data?: Record<string, unknown> }[]; workflowVersionId?: string;
}) {
  const { activeWorkspace } = useWorkspace();
  const [policies, setPolicies] = useState<{ active: PolicyVersion | null; versions: PolicyVersion[] } | null>(null);
  const [diff, setDiff] = useState<{ changes: { path: string; before: unknown; after: unknown }[] } | null>(null);
  const [evaluations, setEvaluations] = useState<Evaluation[]>([]);
  const [summary, setSummary] = useState<{ blocked: number; needs_approval: number; allowed_without_approval: number } | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');
  const [policyJson, setPolicyJson] = useState('{\n  "rules": [],\n  "constraints": {"deny_destructive": true}\n}');
  const [changeReason, setChangeReason] = useState('');
  const workspaceId = activeWorkspace?.id;
  const candidate = policies?.versions.find((item) => item.status === 'draft') || policies?.active || null;
  const integrationActions = useMemo(() => nodes.filter((node) => node.data?.nodeType === 'integration' && typeof node.data?.tool_name === 'string' && node.data.tool_name), [nodes]);

  const load = useCallback(async () => {
    if (!workspaceId) return;
    try {
      const response = await apiClient.getWorkspacePolicies(workspaceId);
      setPolicies(response.data);
      const draft = (response.data.versions || []).find((item: PolicyVersion) => item.status === 'draft');
      if (draft) {
        const compared = await apiClient.getWorkspacePolicyDiff(workspaceId, draft.id);
        setDiff(compared.data);
      } else setDiff(null);
    } catch {
      setMessage('Workspace policy could not be loaded. External actions remain default-denied.');
    }
  }, [workspaceId]);

  useEffect(() => {
    const timer = window.setTimeout(() => { void load(); }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const preflight = async () => {
    if (!workspaceId) return;
    if (!integrationActions.length) { setMessage('No integration actions to check in this workflow version.'); return; }
    setLoading(true); setMessage('');
    try {
      const response = await apiClient.preflightWorkspacePolicy(workspaceId, {
        version_id: candidate?.id, workflow_id: workflowId, workflow_revision: revision,
        workflow_version_id: workflowVersionId,
        actions: integrationActions.map((node) => ({ tool: String(node.data?.tool_name), params: node.data?.params || {} })),
      });
      setEvaluations(response.data.decisions || []);
      setSummary(response.data.counts);
      setMessage(`Policy ${response.data.policy_version} checked against workflow ${workflowVersionId ? 'version' : 'draft'} revision ${revision}. These are proposed actions; none were executed.`);
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error?.message;
      setMessage(detail || 'Policy preflight could not complete. Do not treat missing evidence as approval.');
      setEvaluations([]); setSummary(null);
    } finally { setLoading(false); }
  };

  const createDraft = async () => {
    if (!workspaceId) return;
    try {
      const parsed = JSON.parse(policyJson) as { rules?: unknown[]; constraints?: Record<string, unknown> };
      const response = await apiClient.createWorkspacePolicyVersion(workspaceId, {
        rules: parsed.rules, constraints: parsed.constraints || {}, change_reason: changeReason,
      });
      setMessage(`Policy draft v${response.data.version} created. Run tests and obtain review from another workspace admin before activation.`);
      setChangeReason('');
      await load();
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error?.message;
      setMessage(detail || 'Policy JSON is invalid or the workspace admin permission is missing.');
    }
  };

  const lifecycle = async (action: 'test' | 'review' | 'activate') => {
    if (!workspaceId || !candidate || candidate.status !== 'draft') return;
    try {
      await apiClient.runWorkspacePolicyLifecycle(workspaceId, candidate.id, action);
      setMessage(action === 'review' ? 'Policy reviewed. A separate admin must activate it.' : `Policy ${action} completed.`);
      await load();
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error?.message;
      setMessage(detail || `Policy ${action} failed. Check workspace role and lifecycle requirements.`);
    }
  };

  const createCase = async (evaluationId: string) => {
    if (!workspaceId) return;
    try {
      const response = await apiClient.generatePolicyRegressionCase(workspaceId, evaluationId);
      setMessage(`Regression case ${response.data.id} created for review. It was not silently added to the required release gate.`);
    } catch { setMessage('Regression case creation requires workspace administrator access.'); }
  };

  return <section className="space-y-3 rounded border p-4" aria-labelledby="policy-preflight-title">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div><h2 id="policy-preflight-title" className="font-semibold">Policy preflight</h2>
        <p className="text-sm text-muted-foreground">Deterministic server check · workflow revision {revision} · {integrationActions.length} proposed integration action(s)</p></div>
      <Button variant="outline" onClick={() => void preflight()} disabled={loading || !workspaceId}>{loading ? 'Checking…' : 'Check proposed actions'}</Button>
    </div>
    <p className="text-sm" role="status">{message || (policies?.active ? `Active policy v${policies.active.version}. Current action decisions are checked again at execution.` : 'No active policy. The server denies effects by default.')}</p>
    {candidate && <p className="text-xs text-muted-foreground">Previewing {candidate.status} policy v{candidate.version} · {candidate.rules.length} typed rule(s). Policy edits require deterministic tests, a second-admin review, and explicit activation.</p>}
    {activeWorkspace?.role === 'admin' && <div className="space-y-2 rounded border p-3">
      <h3 className="text-sm font-medium">Versioned policy editor</h3>
      <label className="block text-xs">Change reason<input className="mt-1 w-full rounded border p-2 text-sm" value={changeReason} onChange={(event) => setChangeReason(event.target.value)} maxLength={2000} /></label>
      <label className="block text-xs">Typed rules and workspace constraints<textarea className="mt-1 min-h-36 w-full rounded border p-2 font-mono text-xs" value={policyJson} onChange={(event) => setPolicyJson(event.target.value)} /></label>
      <div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={() => void createDraft()} disabled={!changeReason.trim()}>Create immutable draft</Button>
        {candidate?.status === 'draft' && <><Button size="sm" variant="outline" onClick={() => void lifecycle('test')}>Run deterministic tests</Button>
          <Button size="sm" variant="outline" onClick={() => void lifecycle('review')} disabled={!candidate.tested_at || !!candidate.reviewed_at}>Review (separate admin)</Button>
          <Button size="sm" onClick={() => void lifecycle('activate')} disabled={!candidate.reviewed_at}>Activate tested policy</Button></>}
      </div>
    </div>}
    {diff && diff.changes.length > 0 && <div className="rounded bg-muted/50 p-3" aria-label="Policy version diff">
      <h3 className="text-sm font-medium">Candidate policy changes</h3>
      <ul className="mt-1 space-y-1 text-xs">{diff.changes.map((change) => <li key={change.path}><code>{change.path}</code>: <span>before {JSON.stringify(change.before)}</span> → <span>after {JSON.stringify(change.after)}</span></li>)}</ul>
    </div>}
    {summary && <div className="grid grid-cols-3 gap-2 text-center text-sm" aria-label="Policy preflight summary">
      <div className="rounded border p-2"><strong>{summary.blocked}</strong><div>blocked</div></div>
      <div className="rounded border p-2"><strong>{summary.needs_approval}</strong><div>need approval</div></div>
      <div className="rounded border p-2"><strong>{summary.allowed_without_approval}</strong><div>allowed without approval</div></div>
    </div>}
    {evaluations.length > 0 && <ul className="space-y-2">{evaluations.map((item) => <li key={item.evaluation_id} className="rounded border p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2"><strong>Proposed: {item.action.tool}</strong><span className={item.decision.allowed ? 'text-emerald-700' : 'text-red-700'}>{item.decision.allowed ? (item.decision.requires_approval ? 'Allowed · approval required' : 'Allowed') : 'Blocked'}</span></div>
      <p className="text-muted-foreground">{item.decision.reason} · policy {item.decision.policy_version} · target {item.action.resource} · fields {item.action.fields.join(', ') || 'none'}</p>
      {activeWorkspace?.role === 'admin' && <Button size="sm" variant="link" className="px-0" onClick={() => void createCase(item.evaluation_id)}>Create regression case from this decision</Button>}
    </li>)}</ul>}
  </section>;
}
