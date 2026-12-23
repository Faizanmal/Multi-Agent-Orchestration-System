import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Review AI workflow effects before they run",
  description: "Inspect evidence-backed document results, human review steps, and proposed external effects in a safe synthetic invoice demo.",
};

const sampleFields = [
  ["Vendor", "Cedar Peak Supplies"],
  ["Invoice number", "CPS-2026-0718"],
  ["Invoice date", "2026-11-20"],
  ["Invoice total", "$70.50"],
  ["Line items", "2 source-matched values"],
];

export default function LandingPage() {
  return (
    <main className="min-h-screen bg-white text-slate-950">
      <header className="border-b border-slate-200 bg-white">
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <Link href="/" className="font-semibold tracking-tight">Multi-Agent Orchestration</Link>
          <div className="flex items-center gap-4 text-sm">
            <Link href="/documentation" className="hidden text-slate-600 hover:text-slate-950 sm:inline">Documentation</Link>
            <Link href="/login" className="text-slate-600 hover:text-slate-950">Sign in</Link>
            <Link href="/register" className="rounded-lg bg-indigo-700 px-4 py-2 font-semibold text-white hover:bg-indigo-800">Create beta workspace</Link>
          </div>
        </nav>
      </header>

      <section className="bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-indigo-50 via-white to-white px-4 py-16 sm:px-6 sm:py-24 lg:px-8">
        <div className="mx-auto grid max-w-7xl gap-12 lg:grid-cols-[1fr_0.95fr] lg:items-center">
          <div>
            <p className="inline-flex rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-semibold uppercase tracking-[0.16em] text-amber-900">Limited beta preview</p>
            <h1 className="mt-5 max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-6xl">Inspect workflow runs. Review failures. Compare proposed changes.</h1>
            <p className="mt-5 max-w-2xl text-lg leading-8 text-slate-600">Follow a document from source evidence to human review. Compare recorded or proposed effects where supported. Recovery and integration capabilities vary by deployment.</p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link href="/demo" className="rounded-lg bg-indigo-700 px-5 py-3 text-center font-semibold text-white shadow-sm hover:bg-indigo-800">Try the synthetic invoice demo</Link>
              <Link href="/register" className="rounded-lg border border-slate-300 bg-white px-5 py-3 text-center font-semibold text-slate-800 hover:bg-slate-50">Create a beta workspace</Link>
            </div>
            <p className="mt-3 max-w-2xl text-xs text-amber-900">Do not use this beta as the sole execution or recovery path for safety-critical or production-critical workflows. Availability, automated recovery, and connector capabilities have not been validated across deployments.</p>
            <p className="mt-3 text-xs text-slate-500">The public demo uses a bundled synthetic invoice. It does not use production connector keys or execute external writes.</p>
          </div>

          <figure className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl shadow-indigo-950/5" aria-label="Inspector preview using the bundled sample invoice">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><div><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Inspector sample</p><p className="mt-1 font-semibold">sample-invoice.txt</p></div><span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">DEMO · synthetic</span></div>
            <div className="grid md:grid-cols-[0.9fr_1.1fr]">
              <div className="border-b border-slate-200 bg-slate-50 p-4 md:border-b-0 md:border-r"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Source excerpt</p><pre className="mt-3 whitespace-pre-wrap rounded-lg bg-white p-3 text-[11px] leading-5 text-slate-700">{`Vendor: Cedar Peak Supplies\nInvoice Number: CPS-2026-0718\nInvoice Date: 2026-11-20\n\nField notebooks       $48.00\nArchival pens          $22.50\n\nInvoice Total: $70.50`}</pre><p className="mt-2 text-[10px] text-slate-500">Bundled synthetic fixture · no user upload</p></div>
              <div className="p-4"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Proposed fields · source text match</p><dl className="mt-2 divide-y divide-slate-100">{sampleFields.map(([label, value]) => <div key={label} className="grid grid-cols-[7rem_1fr] gap-2 py-2 text-xs"><dt className="text-slate-500">{label}</dt><dd className="font-medium text-slate-900">{value}</dd></div>)}</dl><div className="mt-3 rounded-lg bg-indigo-50 p-3 text-[11px] leading-5 text-indigo-950"><strong>Evidence:</strong> fields are matched to source snippets. Labels are not calibrated probabilities. Human review remains required.</div></div>
            </div>
            <figcaption className="border-t border-slate-200 px-5 py-3 text-[11px] text-slate-500">Preview reflects the deterministic parser result for the bundled synthetic sample. Run the demo to check current backend availability and timing.</figcaption>
          </figure>
        </div>
      </section>

      <section className="px-4 py-16 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl">
          <div className="max-w-2xl"><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Inspect · review · compare</p><h2 className="mt-2 text-3xl font-semibold tracking-tight">From source document to reviewed output</h2><p className="mt-3 text-slate-600">The sample invoice follows the document workflow. Inspect field evidence, review a persisted run, and compare proposed effects before any separately authorized external action. Recovery behavior depends on deployment and must be verified by the operator.</p></div>
          <ol className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[
            ["01", "Intake", "Choose the synthetic fixture or upload a supported file in your authenticated workspace."],
            ["02", "Extract", "Review proposed invoice fields, source matches, validation issues, and measured processing time."],
            ["03", "Approve", "A person reviews fields before the workflow creates a mock export receipt."],
            ["04", "Compare", "Replay comparisons show proposed effects and evidence separately from recorded execution."],
          ].map(([number, title, body]) => <li key={number} className="rounded-xl border border-slate-200 p-5"><span className="font-mono text-xs text-indigo-700">{number}</span><h3 className="mt-2 font-semibold">{title}</h3><p className="mt-2 text-sm leading-6 text-slate-600">{body}</p></li>)}</ol>
        </div>
      </section>

      <section className="bg-slate-950 px-4 py-16 text-white sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl">
          <div className="max-w-3xl"><p className="text-sm font-semibold uppercase tracking-wide text-indigo-300">Action impact · illustrative comparison</p><h2 className="mt-2 text-3xl font-semibold">See proposed differences before review.</h2><p className="mt-3 text-slate-300">This CRM example illustrates a comparison card. It is not produced by the invoice run and no CRM connector is called in the public demo.</p></div>
          <div className="mt-7 grid gap-4 md:grid-cols-2"><article className="rounded-xl border border-white/15 bg-white/5 p-5"><p className="text-xs font-bold uppercase tracking-wide text-slate-300">Baseline · proposed</p><p className="mt-3 text-2xl font-semibold">1 CRM update</p><p className="mt-1 text-sm text-slate-300">One target record · no action claimed as executed</p></article><article className="rounded-xl border border-amber-300/50 bg-amber-300/10 p-5"><p className="text-xs font-bold uppercase tracking-wide text-amber-200">Candidate · proposed</p><p className="mt-3 text-2xl font-semibold">3 CRM updates</p><p className="mt-1 text-sm text-amber-100">Two additional proposed targets require review</p></article></div>
          <p className="mt-4 text-xs text-slate-400">Illustration only. Confidence and evidence in an actual comparison come from recorded effect intents or are marked inferred or unknown. The demo performs zero external writes.</p>
        </div>
      </section>

      <section className="px-4 py-16 sm:px-6 lg:px-8">
        <div className="mx-auto grid max-w-7xl gap-10 lg:grid-cols-2">
          <div><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Security boundaries</p><h2 className="mt-2 text-3xl font-semibold tracking-tight">A demo that tells you what it did.</h2><ul className="mt-5 space-y-3 text-sm leading-6 text-slate-600"><li>• The public endpoint accepts only a bundled synthetic invoice and stores no demo case or workspace.</li><li>• Document extraction uses the local parser; no model provider or connector credentials are used for the fixture.</li><li>• Review and export buttons in the public preview are browser-only explorations. They do not record an approval or write to a system.</li><li>• Authenticated document uploads and stored records are workspace-scoped and use configured encrypted storage.</li></ul></div>
          <aside className="rounded-2xl border border-slate-200 bg-slate-50 p-6"><h3 className="font-semibold">Start with a real fixture</h3><p className="mt-2 text-sm leading-6 text-slate-600">Run the bundled sample, inspect its extracted fields and evidence, explore a local mock receipt, and view a clearly labeled comparison example.</p><Link href="/demo" className="mt-5 inline-flex rounded-lg bg-indigo-700 px-4 py-3 text-sm font-semibold text-white hover:bg-indigo-800">Open the demo</Link></aside>
        </div>
      </section>

      <section id="pricing" className="border-y border-slate-200 bg-indigo-50/50 px-4 py-14 sm:px-6 lg:px-8"><div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-5 sm:flex-row sm:items-center"><div><p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Plans and limits</p><h2 className="mt-1 text-2xl font-semibold">Start free. See verified usage in your workspace.</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">The current free allowance is 100 messages per month. Runs, tool use, model tokens, storage, seats, replay and comparison quotas also apply. Paid prices and exact checkout terms are shown by Stripe before you confirm; paid checkout may be unavailable. Read the <Link href="/documentation#usage-and-billing" className="underline">usage and billing guide</Link>.</p></div><Link href="/register" className="rounded-lg bg-indigo-700 px-5 py-3 font-semibold text-white hover:bg-indigo-800">Create a workspace</Link></div></section>

      <footer className="px-4 py-8 sm:px-6 lg:px-8"><div className="mx-auto flex max-w-7xl flex-col gap-4 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between"><p>Multi-Agent Orchestration · synthetic demo data only</p><div className="flex gap-5"><Link href="/documentation" className="hover:text-slate-900">Documentation</Link><Link href="/privacy" className="hover:text-slate-900">Privacy</Link><Link href="/terms" className="hover:text-slate-900">Terms</Link><Link href="/login" className="hover:text-slate-900">Sign in</Link></div></div></footer>
    </main>
  );
}
