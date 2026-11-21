"use client";

import { cn } from "@/lib/utils";
import { StatusPill } from "./StatusPill";
import type { EffectVisualState } from "./types";

export function TraceRow({
  title,
  detail,
  state,
  timestamp,
  active,
  onSelect,
}: {
  title: string;
  detail?: string;
  state: EffectVisualState;
  timestamp?: string;
  active?: boolean;
  onSelect?: () => void;
}) {
  const className = cn(
    "relative flex w-full gap-3 border-l-2 border-[hsl(var(--timeline-rail))] py-3 pl-4 text-left",
    active && "border-l-[hsl(var(--timeline-marker))]",
    onSelect &&
      "rounded-r-md hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
  );

  if (onSelect) {
    return (
      <button type="button" onClick={onSelect} className={className}>
      <span
        className="absolute -left-[5px] top-4 h-2.5 w-2.5 rounded-full bg-[hsl(var(--timeline-marker))]"
        aria-hidden
      />
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm font-medium text-foreground">{title}</p>
            <StatusPill state={state} />
          </div>
          {detail ? (
            <p className="text-sm text-muted-foreground">{detail}</p>
          ) : null}
          {timestamp ? (
            <p className="font-mono text-[11px] text-muted-foreground">
              {timestamp}
            </p>
          ) : null}
        </div>
      </button>
    );
  }

  return (
    <div className={className}>
      <span
        className="absolute -left-[5px] top-4 h-2.5 w-2.5 rounded-full bg-[hsl(var(--timeline-marker))]"
        aria-hidden
      />
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-sm font-medium text-foreground">{title}</p>
          <StatusPill state={state} />
        </div>
        {detail ? (
          <p className="text-sm text-muted-foreground">{detail}</p>
        ) : null}
        {timestamp ? (
          <p className="font-mono text-[11px] text-muted-foreground">
            {timestamp}
          </p>
        ) : null}
      </div>
    </div>
  );
}
