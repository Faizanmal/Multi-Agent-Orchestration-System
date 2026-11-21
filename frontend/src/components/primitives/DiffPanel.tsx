"use client";

import { cn } from "@/lib/utils";

function lines(text: string): string[] {
  return text.length ? text.split("\n") : [""];
}

export function DiffPanel({
  leftLabel = "Before",
  rightLabel = "After",
  left,
  right,
  className,
}: {
  leftLabel?: string;
  rightLabel?: string;
  left: string;
  right: string;
  className?: string;
}) {
  const leftLines = lines(left);
  const rightLines = lines(right);
  const max = Math.max(leftLines.length, rightLines.length);

  return (
    <div
      className={cn(
        "grid gap-3 md:grid-cols-2",
        className
      )}
      role="region"
      aria-label="Diff panel"
    >
      {[
        { label: leftLabel, rows: leftLines, side: "left" as const },
        { label: rightLabel, rows: rightLines, side: "right" as const },
      ].map((col) => (
        <div
          key={col.side}
          className="overflow-hidden rounded-lg border border-border bg-[hsl(var(--code-bg))]"
        >
          <div className="border-b border-border px-3 py-2 text-xs font-medium text-muted-foreground">
            {col.label}
          </div>
          <pre className="max-h-80 overflow-auto p-3 font-mono text-xs leading-relaxed text-[hsl(var(--code-fg))]">
            {Array.from({ length: max }, (_, i) => {
              const value = col.rows[i] ?? "";
              const other =
                col.side === "left" ? rightLines[i] ?? "" : leftLines[i] ?? "";
              const changed = value !== other;
              return (
                <div
                  key={`${col.side}-${i}`}
                  className={cn(
                    changed &&
                      (col.side === "left"
                        ? "bg-[hsl(var(--status-failed)/0.12)]"
                        : "bg-[hsl(var(--status-executed)/0.12)]")
                  )}
                >
                  {value || " "}
                </div>
              );
            })}
          </pre>
        </div>
      ))}
    </div>
  );
}
