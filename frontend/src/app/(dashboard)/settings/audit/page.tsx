"use client";

import { useCallback, useEffect, useState } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import apiClient from "@/lib/api";
import { useWorkspace } from "@/contexts/WorkspaceContext";

type AuditEvent = { id: string; sequence: number | null; event_type: string; severity: string; outcome: string;
  actor_id: string | null; target_type: string; target_id: string; correlation_id: string; timestamp: string;
  metadata: Record<string, unknown> };

export default function AuditExplorerPage() {
  const { activeWorkspace } = useWorkspace();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [chain, setChain] = useState<{valid: boolean; checked: number; reason?: string} | null>(null);
  const [alerts, setAlerts] = useState<AuditEvent[]>([]);
  const [retentionDays, setRetentionDays] = useState(365);
  const [legalHold, setLegalHold] = useState(false);
  const [saved, setSaved] = useState("");
  const [filter, setFilter] = useState("");
  const [provider, setProvider] = useState("");
  const [entity, setEntity] = useState("");
  const [highRisk, setHighRisk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const workspaceId = activeWorkspace?.id;

  const load = useCallback(async () => {
    if (!workspaceId) return;
    setBusy(true); setError("");
    try {
      const params: Record<string, string> = { workspace_id: workspaceId };
      if (filter) params.event_type = filter;
      if (provider) params.provider = provider;
      if (entity) params.entity = entity;
      if (highRisk) params.high_risk = "true";
      const result = await apiClient.getAuditEvents(params);
      setEvents(result.data.events || []); setAlerts(result.data.alerts || []); setChain(result.data.chain || null);
      setRetentionDays(result.data.retention?.retention_days || 365); setLegalHold(!!result.data.retention?.legal_hold);
    } catch (e: unknown) {
      const responseStatus = (e as {response?: {status?: number}} | null)?.response?.status;
      setError(responseStatus === 404 ? "Audit access is limited to workspace administrators." : "Could not load the audit trail.");
    }
    finally { setBusy(false); }
  }, [workspaceId, filter, provider, entity, highRisk]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- this effect synchronizes the selected workspace/filter with the API.
  useEffect(() => { void load(); }, [load]);

  const exportCsv = async () => {
    try {
      if (!workspaceId) return;
      const params: Record<string, string> = {workspace_id: workspaceId}; if (filter) params.event_type = filter;
      if (provider) params.provider = provider; if (entity) params.entity = entity; if (highRisk) params.high_risk = "true";
      const result = await apiClient.exportAuditEvents(params);
      const url = URL.createObjectURL(result.data); const link = document.createElement("a");
      link.href = url; link.download = "audit-events.csv"; link.click(); URL.revokeObjectURL(url);
    } catch { setError("Audit export was not available."); }
  };
  const saveRetention = async () => {
    try { await apiClient.updateAuditRetention({retention_days: retentionDays, legal_hold: legalHold}); setSaved("Retention policy saved and audited."); }
    catch { setSaved("Retention policy could not be saved."); }
  };

  return <AppLayout><main className="mx-auto max-w-6xl space-y-6 p-6">
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div><h1 className="text-2xl font-semibold">Audit trail</h1><p className="text-sm text-muted-foreground">Recorded access, policy decisions, approvals, workflow changes and external effect outcomes.</p></div>
      <button onClick={exportCsv} className="rounded-md border px-4 py-2 text-sm">Export CSV</button>
    </header>
    <section className="rounded-lg border p-4" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><div className="font-medium">Integrity check</div><div className="text-sm text-muted-foreground">Hash chain detects event edits, gaps and stale heads. Database operators can alter both records and chain head.</div></div>
        <span className={`rounded-full px-3 py-1 text-sm ${chain?.valid ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"}`}>{chain ? (chain.valid ? `Verified · ${chain.checked} events` : `Integrity issue · ${chain.reason || "unknown"}`) : "Checking"}</span></div>
    </section>
    {alerts.length > 0 && <section className="rounded-lg border border-amber-400 bg-amber-50 p-4 text-amber-950"><h2 className="font-semibold">Security alerts ({alerts.length})</h2><ul className="mt-2 list-disc pl-5 text-sm">{alerts.slice(0, 6).map(e => <li key={e.id}>{e.event_type} · {e.timestamp}</li>)}</ul></section>}
    <section className="flex flex-wrap items-end gap-4 rounded-lg border p-4"><div><label htmlFor="audit-retention" className="block text-sm font-medium">Audit record retention</label><input id="audit-retention" type="number" min={30} max={3650} value={retentionDays} onChange={e => setRetentionDays(Number(e.target.value))} className="mt-1 w-32 rounded-md border px-3 py-2 text-sm" /><p className="mt-1 text-xs text-muted-foreground">30–3650 days. Audit facts are immutable; this setting records policy and does not purge legal audit evidence.</p></div><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={legalHold} onChange={e => setLegalHold(e.target.checked)} />Legal hold</label><button onClick={saveRetention} className="rounded-md border px-4 py-2 text-sm">Save policy</button>{saved && <span role="status" className="text-sm text-muted-foreground">{saved}</span>}</section>
    <section className="space-y-4 rounded-lg border p-4">
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">Events</h2><div className="flex flex-wrap gap-2"><input aria-label="Filter by event type" placeholder="Event type" value={filter} onChange={e => setFilter(e.target.value)} className="rounded-md border px-3 py-2 text-sm" /><input aria-label="Filter by provider" placeholder="Provider" value={provider} onChange={e => setProvider(e.target.value)} className="rounded-md border px-3 py-2 text-sm" /><input aria-label="Filter by entity" placeholder="Entity type" value={entity} onChange={e => setEntity(e.target.value)} className="rounded-md border px-3 py-2 text-sm" /><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={highRisk} onChange={e => setHighRisk(e.target.checked)} />High risk</label></div></div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {busy ? <p className="text-sm text-muted-foreground">Loading audit events…</p> : events.length === 0 ? <p className="text-sm text-muted-foreground">No recorded events in this workspace.</p> : <div className="space-y-3">{events.map(e => <article key={e.id} className="rounded-md border p-3">
        <div className="flex flex-wrap items-center justify-between gap-2"><div className="font-medium">{e.event_type}</div><div className="flex gap-2 text-xs"><span className="rounded bg-muted px-2 py-1">{e.outcome}</span><span className="rounded bg-muted px-2 py-1">{e.severity}</span><span className="rounded bg-muted px-2 py-1">#{e.sequence ?? "legacy"}</span></div></div>
        <div className="mt-1 text-xs text-muted-foreground">{e.timestamp} · actor {e.actor_id || "system"} · {e.target_type || "target"} {e.target_id || ""}{e.correlation_id ? ` · correlation ${e.correlation_id}` : ""}</div>
        <pre className="mt-2 overflow-auto rounded bg-muted/50 p-2 text-xs">{JSON.stringify(e.metadata, null, 2)}</pre>
        <div className="mt-1 text-xs text-muted-foreground">Evidence: sequence #{e.sequence ?? "unsequenced"}; trace correlation links related records.</div>
      </article>)}</div>}
    </section>
  </main></AppLayout>;
}
