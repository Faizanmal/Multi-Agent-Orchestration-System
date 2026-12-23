"use client";

import Link from "next/link";
import { useState } from "react";
import { trackDemoFunnel } from "@/lib/demo-funnel";

const STEPS = [
  { title: "Set up your workspace", body: "Choose or create the workspace that owns your workflows and documents.", href: "/workspace", action: "Open workspace" },
  { title: "Choose a workflow", body: "Start from the document intake template or inspect the available workflow templates.", href: "/workflows", action: "Choose a sample" },
  { title: "Upload or choose a fixture", body: "Use the synthetic invoice first, or upload a supported document into your workspace.", href: "/documents", action: "Open document workflow" },
  { title: "Inspect the run evidence", body: "Review proposed fields, source evidence, validation notes, and the recorded run steps.", href: "/documents", action: "Inspect document result" },
  { title: "Review before export", body: "Correct fields if needed and record an authorized human review in the workspace.", href: "/documents", action: "Review sample fields" },
  { title: "View the export receipt", body: "The document workflow creates a mock read-only receipt. Production connector effects remain separately controlled.", href: "/documents", action: "View export receipt" },
  { title: "Explore replay and diff", body: "Compare immutable baseline and candidate evidence; proposed changes are labeled separately from executed effects.", href: "/comparisons", action: "Open comparisons" },
  { title: "Invite a teammate", body: "Invite a workspace member after confirming the correct workspace and role.", href: "/settings/team", action: "Open team settings", invite: true },
];

export function FirstRunWizard() {
  const [active, setActive] = useState(0);
  const [completed, setCompleted] = useState<number[]>([]);
  const current = STEPS[active];

  const markDone = () => {
    setCompleted((items) => items.includes(active) ? items : [...items, active]);
    if (active < STEPS.length - 1) setActive(active + 1);
  };

  return (
    <section className="mt-6 grid gap-6 lg:grid-cols-[minmax(15rem,0.75fr)_minmax(0,1.5fr)]" aria-label="First-run onboarding wizard">
      <ol className="space-y-2" aria-label="Onboarding steps">
        {STEPS.map((step, index) => <li key={step.title}><button type="button" aria-current={active === index ? "step" : undefined} onClick={() => setActive(index)} className={`w-full rounded-lg border p-3 text-left text-sm ${active === index ? "border-indigo-500 bg-indigo-50" : "border-border bg-background"}`}><span className="mr-2 font-mono text-xs text-muted-foreground">{String(index + 1).padStart(2, "0")}</span><span className="font-medium">{step.title}</span>{completed.includes(index) && <span className="ml-2 text-xs text-emerald-700">Reviewed</span>}</button></li>)}
      </ol>
      <div className="rounded-xl border border-border bg-background p-5 sm:p-7">
        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Step {active + 1} of {STEPS.length}</p>
        <h2 className="mt-2 text-2xl font-semibold">{current.title}</h2>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground">{current.body}</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href={current.href} target="_blank" rel="noreferrer" onClick={() => current.invite && trackDemoFunnel("invite_link_clicked")} className="rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground">{current.action}</Link>
          <button type="button" onClick={markDone} className="rounded-md border border-border px-4 py-2.5 text-sm font-medium">{active === STEPS.length - 1 ? "Finish guide" : "I finished this step"}</button>
          <button type="button" onClick={() => setActive(Math.max(0, active - 1))} disabled={active === 0} className="rounded-md px-3 py-2.5 text-sm text-muted-foreground disabled:opacity-40">Back</button>
        </div>
        <p className="mt-5 text-xs text-muted-foreground">Progress stays in this page state only. The “finished” label is your confirmation; it is not a verification of workspace actions.</p>
      </div>
    </section>
  );
}
