"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  hasDemoAnalyticsConsent,
  setDemoAnalyticsConsent,
  trackDemoFunnel,
} from "@/lib/demo-funnel";

type DemoField = { value: unknown; state: string; confidence: string };
type DemoResult = {
  available: boolean;
  demo: boolean;
  fixture: { filename: string; synthetic: boolean; sha256: string };
  run: {
    status: "completed" | "failed";
    result_status: string;
    duration_ms: number;
    schema: string;
    fields: Record<string, DemoField>;
    issues: string[];
    measurement: Record<string, unknown>;
  };
  steps: Array<{ id: string; status: string }>;
  action_impact: {
    proposed_external_effects: number;
    executed_external_effects: number;
    write_denied: boolean;
  };
  retention: string;
};

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const FIELD_LABELS: Record<string, string> = {
  vendor: "Vendor",
  invoice_number: "Invoice number",
  invoice_date: "Invoice date",
  total: "Invoice total",
  line_items: "Line items",
};

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Unknown";
  if (Array.isArray(value)) return value.map((item) => {
    if (typeof item === "object" && item !== null) {
      const row = item as Record<string, unknown>;
      return `${String(row.description || "Item")} · ${String(row.amount || "Unknown")}`;
    }
    return String(item);
  }).join("; ");
  return typeof value === "string" ? value : JSON.stringify(value);
}

export function PublicDocumentDemo() {
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<DemoResult | null>(null);
  const [failure, setFailure] = useState("");
  const [step, setStep] = useState(0);
  const [reviewed, setReviewed] = useState(false);
  const [exportPreview, setExportPreview] = useState(false);
  const [comparisonOpen, setComparisonOpen] = useState(false);

  useEffect(() => setConsent(hasDemoAnalyticsConsent()), []);

  const onConsentChange = (enabled: boolean) => {
    setDemoAnalyticsConsent(enabled);
    setConsent(enabled);
    if (enabled) trackDemoFunnel("demo_open");
  };

  const runSample = async () => {
    setBusy(true);
    setFailure("");
    setResult(null);
    setReviewed(false);
    setExportPreview(false);
    setComparisonOpen(false);
    setDemoAnalyticsConsent(consent);
    if (consent) trackDemoFunnel("first_run");
    try {
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 15_000);
      const response = await fetch(`${API_BASE}/workflow-builder/public-demo/invoice/`, {
        method: "GET",
        credentials: "omit",
        cache: "no-store",
        signal: controller.signal,
      });
      window.clearTimeout(timeout);
      const data = await response.json() as DemoResult | { available?: boolean; message?: string };
      if (!response.ok || !("run" in data)) {
        throw new Error("message" in data && data.message ? data.message : "The sample workflow is currently unavailable.");
      }
      setResult(data);
      setStep(1);
      if (consent && data.run.status === "completed") trackDemoFunnel("completed_run");
    } catch (error) {
      setFailure(error instanceof Error && error.name === "AbortError"
        ? "The sample workflow timed out. No result was recorded; try again later."
        : error instanceof Error ? error.message : "The sample workflow is unavailable. No successful run is being shown.");
    } finally {
      setBusy(false);
    }
  };

  const reset = () => {
    setResult(null);
    setFailure("");
    setStep(0);
    setReviewed(false);
    setExportPreview(false);
    setComparisonOpen(false);
  };

  const openComparison = () => {
    setComparisonOpen((open) => !open);
    if (consent) trackDemoFunnel("comparison_viewed");
  };

  return (
    <main className="min-h-screen bg-[#f7f8fb] text-slate-950">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" className="font-semibold tracking-tight">Multi-Agent Orchestration</Link>
          <span className="rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-bold tracking-wide text-amber-900">DEMO · WRITE-DENIED</span>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-6 sm:py-12">
        <section className="grid gap-8 lg:grid-cols-[1fr_0.8fr] lg:items-end">
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.18em] text-indigo-700">Synthetic document walkthrough</p>
            <h1 className="mt-3 max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">See what an automation proposes before anything can reach your systems.</h1>
            <p className="mt-4 max-w-2xl text-lg leading-8 text-slate-600">Run a bundled sample invoice through the same local extraction code used by the document workflow. Review source-backed fields, inspect a mock export, then see a clearly marked example effect comparison.</p>
            <div className="mt-6 flex flex-wrap gap-3">
              <button onClick={() => void runSample()} disabled={busy} className="rounded-lg bg-indigo-700 px-5 py-3 font-semibold text-white shadow-sm hover:bg-indigo-800 disabled:cursor-wait disabled:opacity-60">{busy ? "Running sample…" : result ? "Run sample again" : "Run synthetic invoice"}</button>
              {result && <button onClick={reset} className="rounded-lg border border-slate-300 bg-white px-5 py-3 font-semibold hover:bg-slate-50">Reset demo</button>}
            </div>
            <p className="mt-3 max-w-2xl text-xs leading-5 text-slate-500">No account workspace is created in this public preview. Only the bundled synthetic invoice is accepted; requests are rate-limited. The response is not stored. Uploads and account workflows are available after sign-up.</p>
          </div>
          <div className="rounded-2xl border border-indigo-100 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between"><h2 className="font-semibold">Demo boundaries</h2><span className="rounded bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-800">No connector writes</span></div>
            <ul className="mt-4 space-y-3 text-sm text-slate-600">
              <li className="flex justify-between gap-4"><span>Input</span><strong className="text-slate-900">Synthetic invoice only</strong></li>
              <li className="flex justify-between gap-4"><span>Processing</span><strong className="text-slate-900">Local deterministic parser</strong></li>
              <li className="flex justify-between gap-4"><span>Integrations</span><strong className="text-slate-900">None connected</strong></li>
              <li className="flex justify-between gap-4"><span>Reset</span><strong className="text-slate-900">Clear this page state</strong></li>
            </ul>
          </div>
        </section>

        <section aria-label="Document workflow onboarding" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
          <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {["Choose sample", "Inspect evidence", "Review", "Mock export", "Effect comparison"].map((label, index) => (
              <li key={label} aria-current={step === index ? "step" : undefined} className={`rounded-lg px-3 py-3 text-sm ${step === index ? "bg-indigo-50 font-semibold text-indigo-900 ring-1 ring-indigo-200" : "bg-slate-50 text-slate-600"}`}>
                <span className="mr-2 font-mono text-xs">0{index + 1}</span>{label}
              </li>
            ))}
          </ol>

          {failure && <div role="alert" className="mt-5 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"><strong>Demo unavailable.</strong> {failure} The sample result has not been fabricated. <button className="ml-1 underline" onClick={() => void runSample()}>Try again</button></div>}

          {result && result.run.status === "failed" && <div role="alert" className="mt-5 rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-900"><strong>The sample did not produce a readable document.</strong> Current result: {result.run.result_status}. No successful extraction is shown.</div>}

          {result && result.run.status === "completed" && (
            <div className="mt-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                <div><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Actual parser result · demo fixture</p><h2 className="mt-1 text-xl font-semibold">{result.fixture.filename}</h2></div>
                <div className="flex flex-wrap gap-2"><span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">Run {result.run.status}</span><span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700">{result.run.duration_ms} ms measured</span><span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700">{result.run.schema}</span></div>
              </div>

              <div className="grid gap-5 lg:grid-cols-[0.85fr_1.15fr]">
                <article className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <h3 className="font-semibold">Source artifact · synthetic</h3>
                  <pre className="mt-3 overflow-auto rounded-lg bg-white p-4 text-xs leading-6 text-slate-700">{`INVOICE\nVendor: Cedar Peak Supplies\nInvoice Number: CPS-2026-0718\nInvoice Date: 2026-11-20\n\nField notebooks        $48.00\nArchival pens           $22.50\n\nInvoice Total: $70.50`}</pre>
                  <p className="mt-3 break-all font-mono text-[10px] text-slate-500">SHA-256 {result.fixture.sha256}</p>
                  <p className="mt-1 text-xs text-slate-500">Synthetic source bundled with the workflow. No user upload was sent.</p>
                </article>
                <article className="rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">Inspector · proposed fields</h3><span className="rounded bg-indigo-50 px-2 py-1 text-xs font-medium text-indigo-800">Evidence-backed extraction</span></div>
                  <dl className="mt-3 divide-y divide-slate-100">
                    {Object.entries(result.run.fields).map(([key, field]) => (
                      <div key={key} className="grid gap-1 py-3 sm:grid-cols-[8rem_1fr] sm:gap-4">
                        <dt className="text-sm text-slate-500">{FIELD_LABELS[key] || key}</dt>
                        <dd className="text-sm font-medium text-slate-950">{formatValue(field.value)}<span className="ml-2 text-xs font-normal text-slate-500">{field.state} · {field.confidence}</span></dd>
                      </div>
                    ))}
                  </dl>
                  {result.run.issues.length > 0 && <p className="mt-2 text-xs text-amber-800">Review issues: {result.run.issues.join(", ")}</p>}
                  <div className="mt-4 rounded-lg bg-indigo-50 p-3 text-xs text-indigo-950"><strong>Evidence:</strong> matched values include source snippets and character ranges in the full workspace inspector. Extraction labels mean source text matched; they are not calibrated confidence scores.</div>
                </article>
              </div>

              <div className="grid gap-4 md:grid-cols-3">
                <article className="rounded-xl border p-4"><p className="text-xs uppercase tracking-wide text-slate-500">1 · Parse</p><h3 className="mt-1 font-semibold">{result.run.result_status}</h3><p className="mt-2 text-sm text-slate-600">Local extraction; no model provider call.</p></article>
                <article className="rounded-xl border p-4"><p className="text-xs uppercase tracking-wide text-slate-500">2 · Human review</p><h3 className="mt-1 font-semibold">{reviewed ? "Demo review explored" : "Review required"}</h3><p className="mt-2 text-sm text-slate-600">This button only advances this browser preview. It does not record an account approval.</p><button onClick={() => { setReviewed(true); setStep(3); }} className="mt-3 rounded-md border px-3 py-2 text-sm font-medium hover:bg-slate-50">{reviewed ? "Reviewed in demo" : "Explore review step"}</button></article>
                <article className="rounded-xl border p-4"><p className="text-xs uppercase tracking-wide text-slate-500">3 · Export</p><h3 className="mt-1 font-semibold">Read-only mock receipt</h3><p className="mt-2 text-sm text-slate-600">Preview only; this demo does not create a stored export or call a connector.</p><button disabled={!reviewed} onClick={() => { setExportPreview(true); setStep(4); }} className="mt-3 rounded-md border px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50">Preview mock export</button></article>
              </div>

              {exportPreview && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4"><h3 className="font-semibold text-emerald-950">Illustrative mock export preview</h3><p className="mt-1 text-sm text-emerald-900">Local preview only. External writes executed: {result.action_impact.executed_external_effects}.</p><pre className="mt-3 overflow-auto rounded bg-white p-3 text-xs text-slate-700">{JSON.stringify(Object.fromEntries(Object.entries(result.run.fields).map(([key, field]) => [key, field.value])), null, 2)}</pre></div>}

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Replay and comparison</p><h3 className="mt-1 font-semibold">Proposed effect impact</h3><p className="mt-1 text-sm text-slate-600">This invoice demo proposes 0 external effects and executes 0. The CRM example below is illustrative, not produced by this run.</p></div><button onClick={openComparison} className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium">{comparisonOpen ? "Hide example" : "Explore comparison example"}</button></div>
                {comparisonOpen && <div className="mt-4 grid gap-3 md:grid-cols-2"><article className="rounded-lg border bg-white p-4"><p className="text-xs font-bold uppercase tracking-wide text-slate-500">Baseline · illustrative</p><p className="mt-2 text-lg font-semibold">1 proposed CRM update</p><p className="text-sm text-slate-600">Contact record · amount field</p></article><article className="rounded-lg border border-amber-300 bg-amber-50 p-4"><p className="text-xs font-bold uppercase tracking-wide text-amber-900">Candidate · illustrative</p><p className="mt-2 text-lg font-semibold text-amber-950">3 proposed CRM updates</p><p className="text-sm text-amber-900">Two additional targets require review.</p></article><p className="md:col-span-2 text-xs text-slate-500">Example only: not generated by the invoice fixture, not evidence from a recorded run, and not executed. Real comparisons are linked to replay manifests inside a workspace.</p></div>}
              </div>

              <div className="flex flex-wrap gap-3 border-t border-slate-100 pt-5"><Link href="/register" onClick={() => consent && trackDemoFunnel("invite_link_clicked")} className="rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm font-semibold">Set up a workspace and invite teammates</Link><Link href="/register?plan=pro" onClick={() => consent && trackDemoFunnel("paid_trial_cta_clicked")} className="rounded-lg bg-indigo-700 px-4 py-3 text-sm font-semibold text-white">Start free · review pricing at checkout</Link></div>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600 sm:p-5">
          <label className="flex items-start gap-3"><input type="checkbox" checked={consent} onChange={(event) => onConsentChange(event.target.checked)} className="mt-1 h-4 w-4"/><span><strong className="text-slate-900">Optional demo funnel counters.</strong> Off by default. If enabled, this tab records only event names and timestamps in session storage and may send those two fields to the configured analytics endpoint. It never sends document content, workspace IDs, account tokens, or a stable visitor ID. Disabling clears this tab’s stored events.</span></label>
          <p className="mt-3 text-xs">The sample is processed in memory and discarded after the response. Rate limiting uses the request source address. No anonymous demo session or workspace data is stored.</p>
        </section>
      </div>
    </main>
  );
}
