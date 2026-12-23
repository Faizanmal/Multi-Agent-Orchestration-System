"use client";

import { useEffect, useState } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import { PageHeader } from "@/components/primitives";
import apiClient from "@/lib/api";

type Distribution = { sample_count: number; median: number | null; min: number | null; max: number | null };
type Diagnostics = {
  window: { from: string; to: string; sample_cap: number };
  run_count: number;
  completion_integrity: { completed_count: number; with_output_and_durable_event_count: number; observed_ratio: number | null };
  run_duration_ms: Distribution;
  queue_wait_ms: Distribution;
  event_freshness_ms: Distribution;
  provider_calls: { sample_count: number; by_category: Record<string, { calls: number; error_ratio: number; latency_ms: Distribution }> };
  provider_circuit_breakers: Record<string, "closed" | "open" | "half_open" | "half_open_available" | "unknown">;
  approval_backlog: { pending_count: number };
  billing_webhook_lag_ms: Distribution;
  billing_webhook_backlog_count: number;
  security_signals_24h: { tool_denials: number; approval_bypass_attempts: number };
  stuck_run_alert: { enabled: boolean; threshold_seconds: number | null; count: number; runs: Array<{ run_id: string; status: string; last_update_age_ms: number }> };
  failed_ratio: number | null;
  retried_run_ratio: number | null;
  unavailable_metrics: string[];
  targets: null;
  note: string;
};

function Value({ value, suffix = "" }: { value: number | null | undefined; suffix?: string }) {
  return <span>{value === null || value === undefined ? "No samples" : `${value}${suffix}`}</span>;
}

function DistributionCard({ title, value, suffix = " ms" }: { title: string; value: Distribution; suffix?: string }) {
  return <section className="rounded-lg border p-4"><h2 className="font-semibold">{title}</h2><p className="mt-2 text-2xl"><Value value={value.median} suffix={suffix} /></p><p className="text-xs text-muted-foreground">{value.sample_count} samples · min <Value value={value.min} suffix={suffix} /> · max <Value value={value.max} suffix={suffix} /></p></section>;
}

export default function OperationsPage() {
  const [data, setData] = useState<Diagnostics | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const response = await apiClient.getRunOperationsMetrics();
        if (active) { setData(response.data as Diagnostics); setError(""); }
      } catch (err: unknown) {
        if (!active) return;
        const code = (err as { response?: { status?: number } })?.response?.status;
        setError(code === 403 || code === 401 ? "Operator access is required to view diagnostics." : "Operational metrics are unavailable.");
      } finally { if (active) setLoading(false); }
    };
    void refresh();
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void refresh(); }, 30_000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  return <AppLayout><PageHeader title="Operations health" description="Observed run reliability and queue/provider signals. Targets are intentionally unset until representative baselines are reviewed." crumbs={[{ label: "Settings", href: "/settings" }, { label: "Operations" }]} />
    {error && <p role="alert" className="my-4 rounded border border-red-300 p-3 text-red-800">{error}</p>}
    {loading && <p className="p-4">Loading operational metrics…</p>}
    {data && <div className="space-y-5 p-4">
      <p className="text-sm text-muted-foreground">Window: {new Date(data.window.from).toLocaleString()} – {new Date(data.window.to).toLocaleString()} · capped at {data.window.sample_cap} runs</p>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <section className="rounded-lg border p-4"><h2 className="font-semibold">Run completion integrity</h2><p className="mt-2 text-2xl"><Value value={data.completion_integrity.observed_ratio === null ? null : data.completion_integrity.observed_ratio * 100} suffix="%" /></p><p className="text-xs text-muted-foreground">{data.completion_integrity.with_output_and_durable_event_count} / {data.completion_integrity.completed_count} completed runs have output and a durable event</p></section>
        <section className="rounded-lg border p-4"><h2 className="font-semibold">Failed runs</h2><p className="mt-2 text-2xl"><Value value={data.failed_ratio === null ? null : data.failed_ratio * 100} suffix="%" /></p><p className="text-xs text-muted-foreground">{data.run_count} runs observed</p></section>
        <section className="rounded-lg border p-4"><h2 className="font-semibold">Retried runs</h2><p className="mt-2 text-2xl"><Value value={data.retried_run_ratio === null ? null : data.retried_run_ratio * 100} suffix="%" /></p><p className="text-xs text-muted-foreground">Run has one or more step attempts above 1</p></section>
        <section className="rounded-lg border p-4"><h2 className="font-semibold">Backlogs</h2><p className="mt-2 text-2xl">{data.approval_backlog.pending_count} approvals · {data.billing_webhook_backlog_count} billing webhooks</p><p className="text-xs text-muted-foreground">Current pending counts</p></section>
        <section className="rounded-lg border p-4"><h2 className="font-semibold">Security signals · 24h</h2><p className="mt-2 text-2xl">{data.security_signals_24h.tool_denials} tool denials</p><p className="text-xs text-muted-foreground">{data.security_signals_24h.approval_bypass_attempts} approval bypass attempts</p></section>
        <DistributionCard title="Run duration median" value={data.run_duration_ms} />
        <DistributionCard title="Queue wait median" value={data.queue_wait_ms} />
        <DistributionCard title="Event freshness median" value={data.event_freshness_ms} />
        <DistributionCard title="Billing webhook processing lag" value={data.billing_webhook_lag_ms} />
      </div>
      <section className="rounded-lg border p-4"><h2 className="font-semibold">Provider category signals</h2><p className="mb-3 text-sm text-muted-foreground">Category is a bounded grouping. This does not identify a specific vendor or account.</p><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr><th className="p-2">Category</th><th className="p-2">Calls</th><th className="p-2">Error ratio</th><th className="p-2">Median latency</th></tr></thead><tbody>{Object.entries(data.provider_calls.by_category).map(([name, metrics]) => <tr key={name} className="border-t"><td className="p-2">{name}</td><td className="p-2">{metrics.calls}</td><td className="p-2">{(metrics.error_ratio * 100).toFixed(1)}%</td><td className="p-2"><Value value={metrics.latency_ms.median} suffix=" ms" /></td></tr>)}</tbody></table>{!Object.keys(data.provider_calls.by_category).length && <p className="p-2 text-muted-foreground">No provider samples in this window.</p>}</div></section>
      <section className="rounded-lg border p-4"><h2 className="font-semibold">Provider circuit state</h2><p className="mt-2 text-sm">{Object.entries(data.provider_circuit_breakers).map(([provider, state]) => `${provider}: ${state}`).join(" · ")}</p></section>
      {data.stuck_run_alert.enabled && data.stuck_run_alert.count > 0 && <section role="alert" className="rounded-lg border border-red-400 bg-red-50 p-4 text-red-950"><h2 className="font-semibold">Stuck run alert · {data.stuck_run_alert.count}</h2><p className="text-sm">Runs have had no durable update for at least {data.stuck_run_alert.threshold_seconds} seconds. Inspect the run, check worker health, then cancel or recover only after pending effects are reconciled.</p><ul className="mt-2 list-inside list-disc">{data.stuck_run_alert.runs.map(run => <li key={run.run_id}><a className="underline" href={`/runs/${run.run_id}`}>{run.run_id}</a> · {run.status} · {run.last_update_age_ms} ms since update</li>)}</ul></section>}
      <section className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"><h2 className="font-semibold">Baseline review required</h2><p>{data.note}</p><p className="mt-2">Unavailable: {data.unavailable_metrics.join(", ") || "none"}</p></section>
    </div>}
  </AppLayout>;
}
