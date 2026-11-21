"use client";

import { cn } from "@/lib/utils";
import type { CostProvenance } from "./types";

export function CostLabel({
  amount,
  currency = "USD",
  provenance,
  className,
}: {
  amount: number | string;
  currency?: string;
  provenance: CostProvenance;
  className?: string;
}) {
  const isEstimate = provenance === "estimate";
  return (
    <span
      className={cn(
        "inline-flex items-baseline gap-1.5 font-mono text-sm tabular-nums",
        isEstimate
          ? "text-[hsl(var(--cost-estimate))]"
          : "text-[hsl(var(--cost-recorded))]",
        className
      )}
      data-provenance={provenance}
      title={isEstimate ? "Estimate — not billed" : "Recorded / confirmed usage"}
    >
      <span>
        {typeof amount === "number"
          ? new Intl.NumberFormat(undefined, {
              style: "currency",
              currency,
              maximumFractionDigits: 4,
            }).format(amount)
          : amount}
      </span>
      <span className="font-sans text-[10px] uppercase tracking-wider opacity-80">
        {isEstimate ? "est." : "recorded"}
      </span>
    </span>
  );
}
