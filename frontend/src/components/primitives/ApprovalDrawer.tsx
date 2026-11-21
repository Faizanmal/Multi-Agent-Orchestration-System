"use client";

import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { SideDrawer } from "./SideDrawer";
import { StatusPill } from "./StatusPill";
import type { EffectVisualState } from "./types";

export function ApprovalDrawer({
  open,
  onOpenChange,
  integration,
  method,
  payloadDigest,
  state = "proposed",
  summary,
  onApprove,
  onDeny,
  busy,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  integration: string;
  method: string;
  payloadDigest: string;
  state?: EffectVisualState;
  summary?: ReactNode;
  onApprove?: () => void;
  onDeny?: () => void;
  busy?: boolean;
}) {
  return (
    <SideDrawer
      open={open}
      onOpenChange={onOpenChange}
      title="Review proposed effect"
      description="Approvals bind workspace, actor, integration, method, and payload digest."
    >
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <StatusPill state={state} />
          <span className="font-mono text-xs text-muted-foreground">
            {payloadDigest.slice(0, 12)}…
          </span>
        </div>
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-muted-foreground">Integration</dt>
            <dd className="font-medium">{integration}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-muted-foreground">Method</dt>
            <dd className="font-mono text-xs">{method}</dd>
          </div>
        </dl>
        {summary ? (
          <div className="rounded-md border border-border bg-muted/40 p-3 text-sm">
            {summary}
          </div>
        ) : null}
        <div className="flex gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            disabled={busy || !onDeny}
            onClick={onDeny}
            className="flex-1"
          >
            Deny
          </Button>
          <Button
            type="button"
            disabled={busy || !onApprove}
            onClick={onApprove}
            className="flex-1"
          >
            Approve
          </Button>
        </div>
      </div>
    </SideDrawer>
  );
}
