"use client";

import { useEffect, useState } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import apiClient from "@/lib/api";

type Cohort = {
  workspaces: number;
  completed_runs: number;
  replay_completions: number;
  sample_size_ok?: boolean;
};
type CanaryStage = {
  stage: string;
  canary_completed_runs: number;
  control_completed_runs: number;
  canary_replay_completions: number;
  control_replay_completions: number;
  sample_size_ok: boolean;
  caveat: string;
};
type Metrics = Record<string, unknown> & {
  measured_events?: number;
  unknown_metrics?: string[];
  cohort_observations?: Record<string, Cohort>;
  canary_comparison?: { minimum_sample: number; stages: CanaryStage[]; stop_conditions: string[] };
};

export default function ProductAnalyticsPage() {
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [error, setError] = useState("");
  const [flagKey, setFlagKey] = useState("replay");
  const [stage, setStage] = useState<"internal" | "invite_only" | "small_cohort" | "public">("internal");
  const [allowlist, setAllowlist] = useState("");
  const [reason, setReason] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    let live = true;
    apiClient.getProductAnalyticsDashboard().then((response) => {
      if (live) setMetrics(response.data as Metrics);
    }).catch(() => { if (live) setError("Internal product analytics requires an authorized staff account."); });
    return () => { live = false; };
  }, []);
  const labels: Record<string, string> = {
    first_run_completion_workspaces: "Workspaces completing a first run",
    replay_adoption_workspaces: "Workspaces using replay (30 days)",
    regression_cases_saved: "Regression cases saved (30 days)",
    published_safe_versions: "Safe versions published (30 days)",
    seven_day_active_workspaces: "Active workspaces (7 days)",
    thirty_day_active_workspaces: "Active workspaces (30 days)",
    average_run_duration_ms: "Average run duration (ms)",
    time_to_recover_ms: "Time to recover (ms)",
    test_cases_per_published_workflow: "Cases per published workflow",
    false_block_rate: "False block rate",
  };
  const entries = metrics ? Object.entries(labels) : [];
  async function saveFlag() {
    setSaving(true); setError("");
    try {
      await apiClient.setFeatureFlag({key:flagKey, enabled, rollout_stage:stage,
        workspace_allowlist:allowlist.split(/[\s,]+/).map((id)=>id.trim()).filter(Boolean), reason});
      setReason(""); setError("Feature switch saved and written to the audit trail.");
    } catch { setError("Feature switch could not be saved. Staff authorization and a change reason are required."); }
    finally { setSaving(false); }
  }
  return <AppLayout><main className="mx-auto max-w-5xl space-y-6 p-6">
    <header><p className="text-sm font-medium text-muted-foreground">Internal only · 30 day window</p><h1 className="text-2xl font-semibold">Product adoption and reliability</h1><p className="mt-2 text-sm text-muted-foreground">Metrics use recorded lifecycle events. Missing measurements are shown as unknown; no estimates are substituted.</p></header>
    {error && <p role="alert" className="rounded border border-amber-500 p-3">{error}</p>}
    {metrics && <><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{entries.map(([key, label]) => <section key={key} className="rounded-lg border p-4"><h2 className="text-sm text-muted-foreground">{label}</h2><p className="mt-2 text-2xl font-semibold">{metrics[key] == null ? "Unknown" : typeof metrics[key] === "number" ? Number(metrics[key]).toLocaleString() : "Unknown"}</p></section>)}</div><section className="rounded-lg border p-4"><h2 className="font-semibold">Canary cohort observations</h2><p className="mb-3 text-xs text-muted-foreground">Counts only. These cohorts are not causal comparisons; review workflow mix and sample size before promotion.</p><div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{Object.entries(metrics.cohort_observations || {}).map(([name, cohort]) => <p className="text-sm" key={name}><strong>{name}</strong>: {cohort.workspaces} workspaces · {cohort.completed_runs} completed runs · {cohort.replay_completions} replays{cohort.sample_size_ok === false ? " · sample too small" : ""}</p>)}</div></section>{metrics.canary_comparison ? <section className="rounded-lg border p-4"><h2 className="font-semibold">Canary vs control</h2><p className="mb-3 text-xs text-muted-foreground">Minimum sample per arm: {metrics.canary_comparison.minimum_sample}. Stop immediately on: {metrics.canary_comparison.stop_conditions.join(", ")}.</p><ul className="space-y-2 text-sm">{metrics.canary_comparison.stages.map((row) => <li key={row.stage}><strong>{row.stage}</strong>: canary {row.canary_completed_runs} runs / control {row.control_completed_runs} runs · {row.sample_size_ok ? "sample met" : "hold — inadequate sample"} · {row.caveat}</li>)}</ul></section> : null}<p className="text-xs text-muted-foreground">Recorded events in window: {String(metrics.measured_events ?? 0)}. Unknown metrics: {Array.isArray(metrics.unknown_metrics) ? metrics.unknown_metrics.join(", ") : "none"}.</p><section className="space-y-3 rounded-lg border p-4"><h2 className="font-semibold">Backend feature switch / kill switch</h2><p className="text-sm text-muted-foreground">Staff only. Disabling a feature rejects new work for that capability; in-flight durable runs finish safely; replay observes the switch at the next cancel check; policy gates fail closed; pricing checkout is rejected. Updates require a reason and are audited.</p><div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Feature<select className="mt-1 block w-full rounded border p-2" value={flagKey} onChange={(e)=>setFlagKey(e.target.value)}>{["durable_run_engine","replay","impact_diff","policy_gates","pricing","product_analytics"].map((key)=><option key={key}>{key}</option>)}</select></label><label className="text-sm">Canary stage<select className="mt-1 block w-full rounded border p-2" value={stage} onChange={(e)=>setStage(e.target.value as typeof stage)}>{["internal","invite_only","small_cohort","public"].map((value)=><option key={value}>{value}</option>)}</select></label></div><label className="block text-sm">Workspace IDs (comma or newline separated)<textarea className="mt-1 block min-h-20 w-full rounded border p-2 font-mono text-xs" value={allowlist} onChange={(e)=>setAllowlist(e.target.value)} /></label><label className="block text-sm">Change reason<input className="mt-1 block w-full rounded border p-2" value={reason} onChange={(e)=>setReason(e.target.value)} /></label><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={enabled} onChange={(e)=>setEnabled(e.target.checked)} />Enabled</label><button className="rounded bg-primary px-4 py-2 text-sm text-primary-foreground disabled:opacity-50" disabled={saving || reason.trim().length < 4} onClick={()=>void saveFlag()}>{saving ? "Saving…" : "Save feature switch"}</button></section></>}
  </main></AppLayout>;
}
