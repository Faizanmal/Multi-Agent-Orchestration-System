'use client';

import { useCallback, useEffect, useState } from 'react';
import apiClient from '@/lib/api';
import { useWorkspace } from '@/contexts/WorkspaceContext';
import { Button } from '@/components/ui/button';

type Row = Record<string, unknown>;

export function WorkflowReleaseGatePanel({ workflowId, revision }: { workflowId: string; revision: number }) {
  const { activeWorkspace } = useWorkspace();
  const [cases, setCases] = useState<Row[]>([]);
  const [required, setRequired] = useState<string[]>([]);
  const [gateRevision, setGateRevision] = useState(0);
  const [enabled, setEnabled] = useState(true);
  const [blockUnknown, setBlockUnknown] = useState(true);
  const [passRatio, setPassRatio] = useState(1);
  const [override, setOverride] = useState<Row | null>(null);
  const [matrix, setMatrix] = useState<Row[]>([]);
  const [candidate, setCandidate] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [baselineRunId, setBaselineRunId] = useState('');
  const [caseSpec, setCaseSpec] = useState('{"name":"Promoted baseline","fixtures":{},"assertions":{},"effect_allowlist":[],"output_schema":{}}');

  const load = useCallback(async () => {
    if (!workflowId || !activeWorkspace?.id) return;
    try {
      const [caseResponse, gateResponse] = await Promise.all([
        apiClient.getRegressionCases(workflowId),
        apiClient.getReleaseGate(workflowId, activeWorkspace.id),
      ]);
      setCases((caseResponse.data || []) as Row[]);
      const policy = gateResponse.data as Row;
      setRequired((policy.required_case_ids || []) as string[]);
      setGateRevision(Number(policy.revision || 0));
      setEnabled(Boolean(policy.enabled));
      setBlockUnknown(policy.block_unknown !== false);
      setPassRatio(Number(policy.minimum_pass_ratio || 1));
      setOverride((policy.override || null) as Row | null);
    } catch {
      setMessage('Release policy or regression cases could not be loaded.');
    }
  }, [workflowId, activeWorkspace?.id]);

  useEffect(() => { void load(); }, [load]);

  const savePolicy = async () => {
    if (!activeWorkspace?.id) return;
    setBusy(true);
    try {
      const response = await apiClient.saveReleaseGate(workflowId, {
        workspace_id: activeWorkspace.id, expected_revision: gateRevision,
        required_case_ids: required, enabled, block_unknown: blockUnknown,
        minimum_pass_ratio: passRatio,
      });
      setGateRevision(Number(response.data.revision));
      setMessage('Release gate policy saved.');
    } catch {
      setMessage('Policy save failed. Refresh and check workspace admin access.');
    } finally { setBusy(false); }
  };

  const evaluate = async () => {
    if (!activeWorkspace?.id) return;
    setBusy(true);
    setMessage('Running isolated fixtures; external writes are disabled.');
    try {
      const response = await apiClient.evaluateRelease(workflowId, { workspace_id: activeWorkspace.id });
      setCandidate(String(response.data.candidate_version_id));
      setMatrix((response.data.matrix || []) as Row[]);
      setMessage('Evaluation complete. Publish checks evidence for this exact draft snapshot.');
    } catch { setMessage('Evaluation failed or required evidence is unavailable.'); }
    finally { setBusy(false); }
  };

  const promote = async () => {
    if (!activeWorkspace?.id || !baselineRunId) return;
    try {
      const spec = JSON.parse(caseSpec) as Row;
      await apiClient.createRegressionCase({ ...spec, workflow_id: workflowId,
        workspace_id: activeWorkspace.id, baseline_run_id: baselineRunId,
        change_reason: 'Promoted from inspected baseline run' });
      setMessage('Baseline promoted. Review the case and select it as mandatory.');
      await load();
    } catch { setMessage('Case creation failed. Check baseline run access and case JSON.'); }
  };

  const requestOverride = async () => {
    if (!activeWorkspace?.id || activeWorkspace.role !== 'admin') return;
    const reason = window.prompt('Reason for the temporary release override (minimum 12 characters)');
    if (!reason) return;
    try {
      await apiClient.createReleaseOverride(workflowId, { workspace_id: activeWorkspace.id,
        reason, expires_at: new Date(Date.now() + 60 * 60 * 1000).toISOString() });
      setMessage('Audited override recorded for one hour.');
      await load();
    } catch { setMessage('Override request failed; workspace admin access and reason are required.'); }
  };

  return <section className="space-y-3 rounded border p-4" aria-label="Regression release gate">
    <div><h2 className="text-lg font-semibold">Regression release gate</h2>
      <p className="text-sm text-muted-foreground">Candidate tests use isolated fixtures and a deny-all external write gateway.</p></div>
    <div className="grid gap-2 sm:grid-cols-3">
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} /> Enforce on publish</label>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={blockUnknown} onChange={e => setBlockUnknown(e.target.checked)} /> Block when evidence is unknown</label>
      <label className="text-sm">Minimum pass ratio<input className="ml-2 w-20 rounded border p-1" type="number" min="0.5" max="1" step="0.05" value={passRatio} onChange={e => setPassRatio(Number(e.target.value))} /></label>
    </div>
    {override && <p className="rounded bg-amber-50 p-2 text-xs">Release override {override.active ? 'ACTIVE' : 'EXPIRED'} until {String(override.expires_at)} · {String(override.reason)} · admin {String(override.actor_id)}</p>}
    <fieldset className="space-y-1"><legend className="text-sm font-medium">Mandatory regression cases</legend>
      {cases.map(item => <label key={String(item.id)} className="flex gap-2 text-sm">
        <input type="checkbox" checked={required.includes(String(item.id))}
          onChange={e => setRequired(current => e.target.checked ? [...current, String(item.id)] : current.filter(id => id !== String(item.id)))} />
        {String(item.name)} · v{String(item.version)}{item.state !== 'active' ? ` · ${String(item.state)} (review required)` : ''}
      </label>)}
      {!cases.length && <p className="text-sm text-amber-700">No cases configured. An enabled gate blocks publish until proof exists.</p>}
    </fieldset>
    <details><summary className="cursor-pointer text-sm font-medium">Promote an inspected baseline run</summary>
      <label className="mt-2 block text-sm">Baseline run ID<input className="ml-2 rounded border p-1 font-mono" value={baselineRunId} onChange={e => setBaselineRunId(e.target.value)} /></label>
      <label className="mt-2 block text-sm">Typed assertions and fixtures (JSON)<textarea className="mt-1 min-h-24 w-full rounded border p-2 font-mono text-xs" value={caseSpec} onChange={e => setCaseSpec(e.target.value)} /></label>
      <Button variant="outline" className="mt-2" disabled={!baselineRunId || busy} onClick={() => void promote()}>Promote as regression case</Button>
    </details>
    <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy || !workflowId} onClick={() => void savePolicy()}>Save gate policy</Button>
      <Button disabled={busy || !workflowId || !cases.length} onClick={() => void evaluate()}>Evaluate current draft</Button>
      {activeWorkspace?.role === 'admin' && <Button variant="outline" disabled={busy} onClick={() => void requestOverride()}>Authorize 1-hour override</Button>}
      <Button variant="ghost" onClick={() => void load()}>Refresh</Button></div>
    {message && <p role="status" className="text-sm">{message}</p>}
    {candidate && <p className="font-mono text-xs">Candidate version {candidate} · draft revision {revision}</p>}
    {matrix.length > 0 && <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr><th>Case</th><th>Result</th><th>Failures</th><th>Effect impact</th><th>Evidence</th></tr></thead><tbody>
      {matrix.map((row, index) => { const evidence = (row.evidence || {}) as Row; return <tr key={String(row.case_id || index)} className="border-t align-top">
        <td className="py-2">{String(row.case || row.case_id)}</td><td className={row.status === 'pass' ? 'text-green-700' : row.status === 'fail' ? 'text-red-700' : 'text-amber-700'}>{String(row.status).toUpperCase()}</td>
        <td>{JSON.stringify(row.failures || [])}</td><td>{Array.isArray(evidence.proposed_effects) ? `${evidence.proposed_effects.length} proposed` : 'UNKNOWN'}</td>
        <td>{evidence.url ? <a className="underline" href={String(evidence.url)}>Replay evidence</a> : 'Unavailable'}</td></tr>; })}
    </tbody></table></div>}
  </section>;
}
