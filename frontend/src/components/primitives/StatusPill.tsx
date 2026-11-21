"use client";

import { cn } from "@/lib/utils";
import type { EffectVisualState } from "./types";

const LABELS: Record<EffectVisualState, string> = {
  pending: "Pending",
  proposed: "Proposed",
  approved: "Approved",
  executed: "Executed",
  failed: "Failed",
  denied: "Denied",
};

const STYLES: Record<EffectVisualState, string> = {
  pending:
    "bg-[hsl(var(--status-pending)/0.15)] text-[hsl(var(--status-pending))] border-[hsl(var(--status-pending)/0.35)]",
  proposed:
    "bg-[hsl(var(--status-proposed)/0.15)] text-[hsl(var(--status-proposed))] border-[hsl(var(--status-proposed)/0.35)]",
  approved:
    "bg-[hsl(var(--status-approved)/0.15)] text-[hsl(var(--status-approved))] border-[hsl(var(--status-approved)/0.35)]",
  executed:
    "bg-[hsl(var(--status-executed)/0.15)] text-[hsl(var(--status-executed))] border-[hsl(var(--status-executed)/0.35)]",
  failed:
    "bg-[hsl(var(--status-failed)/0.15)] text-[hsl(var(--status-failed))] border-[hsl(var(--status-failed)/0.35)]",
  denied:
    "bg-[hsl(var(--status-denied)/0.15)] text-[hsl(var(--status-denied))] border-[hsl(var(--status-denied)/0.35)]",
};

export function StatusPill({
  state,
  className,
}: {
  state: EffectVisualState;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-wide",
        STYLES[state],
        className
      )}
      data-state={state}
    >
      {LABELS[state]}
    </span>
  );
}
