"use client";

import Link from "next/link";
import { AppLayout } from "@/components/layout/AppLayout";
import { PageHeader } from "@/components/primitives";
import { Button } from "@/components/ui/button";

const STEPS = [
  {
    title: "Create a workflow",
    body: "Define the graph you want agents to run.",
    href: "/workflows",
    cta: "Open Workflows",
  },
  {
    title: "Start a run",
    body: "Execute a workflow and inspect status, timing, and recovery.",
    href: "/runs",
    cta: "Open Runs",
  },
  {
    title: "Handle approvals",
    body: "Approve or deny proposed effects before they execute.",
    href: "/approvals",
    cta: "Open Approvals",
  },
];

export default function GettingStartedPage() {
  return (
    <AppLayout>
      <PageHeader
        title="Getting started"
        description="Three primary tasks — you do not need every module to be productive."
        crumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Getting started" },
        ]}
      />
      <ol className="space-y-4" aria-label="Getting started journey">
        {STEPS.map((step, index) => (
          <li
            key={step.href}
            className="flex flex-col gap-3 rounded-lg border border-border bg-[hsl(var(--surface-muted))] p-4 sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Step {index + 1}
              </p>
              <h2 className="text-lg font-semibold">{step.title}</h2>
              <p className="text-sm text-muted-foreground">{step.body}</p>
            </div>
            <Button asChild>
              <Link href={step.href}>{step.cta}</Link>
            </Button>
          </li>
        ))}
      </ol>
      <p className="mt-6 text-sm text-muted-foreground">
        Agents, MCP, plugins, and integrations live under{" "}
        <Link href="/settings" className="underline">
          Settings
        </Link>
        . Press ⌘/Ctrl+K for global search.
      </p>
    </AppLayout>
  );
}
