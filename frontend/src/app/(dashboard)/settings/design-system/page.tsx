"use client";

import { useState } from "react";
import { toast } from "sonner";
import { AppLayout } from "@/components/layout/AppLayout";
import { Button } from "@/components/ui/button";
import {
  ApprovalDrawer,
  CostLabel,
  DiffPanel,
  EmptyState,
  ErrorPanel,
  InlineRetry,
  PageHeader,
  SideDrawer,
  StatusPill,
  TraceRow,
  type EffectVisualState,
} from "@/components/primitives";

const STATES: EffectVisualState[] = [
  "pending",
  "proposed",
  "approved",
  "executed",
  "failed",
  "denied",
];

export default function DesignSystemGalleryPage() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [approvalOpen, setApprovalOpen] = useState(false);

  return (
    <AppLayout>
      <PageHeader
        title="Design system"
        description="Documented UI gallery for shared primitives. No Storybook dependency — this route is the source of truth."
        crumbs={[
          { label: "Settings", href: "/settings" },
          { label: "Design system" },
        ]}
      />

      <div className="space-y-10">
        <section className="space-y-3" aria-labelledby="status-heading">
          <h2 id="status-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Status pills
          </h2>
          <div className="flex flex-wrap gap-2">
            {STATES.map((state) => (
              <StatusPill key={state} state={state} />
            ))}
          </div>
        </section>

        <section className="space-y-3" aria-labelledby="cost-heading">
          <h2 id="cost-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Cost provenance
          </h2>
          <div className="flex flex-wrap gap-6">
            <CostLabel amount={0.0042} provenance="estimate" />
            <CostLabel amount={0.0038} provenance="recorded" />
          </div>
        </section>

        <section className="space-y-3" aria-labelledby="feedback-heading">
          <h2 id="feedback-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Feedback
          </h2>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              onClick={() =>
                toast.success("Saved", {
                  action: {
                    label: "Undo",
                    onClick: () => toast.message("Undo is local-only in this gallery."),
                  },
                })
              }
            >
              Toast + undo
            </Button>
            <InlineRetry onRetry={() => toast.message("Retry invoked")} />
            <Button type="button" size="sm" variant="outline" onClick={() => setDrawerOpen(true)}>
              Open side drawer
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={() => setApprovalOpen(true)}>
              Open approval drawer
            </Button>
          </div>
          <ErrorPanel
            message="Example recoverable failure for gallery only."
            onRetry={() => toast.message("Retry")}
          />
          <EmptyState
            title="Example empty state"
            description="Use when adapters return zero rows — never invent charts."
            actionLabel="Go to workflows"
            onAction={() => {
              window.location.assign("/workflows");
            }}
          />
        </section>

        <section className="space-y-3" aria-labelledby="trace-heading">
          <h2 id="trace-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Trace + diff
          </h2>
          <div className="max-w-xl space-y-0 rounded-lg border border-border p-2">
            <TraceRow
              title="Intake document"
              detail="Artifact kind=source_document"
              state="executed"
              timestamp="2026-11-22T00:00:00Z"
            />
            <TraceRow
              title="Propose export"
              detail="EffectIntent awaiting approval"
              state="proposed"
              active
            />
          </div>
          <DiffPanel
            leftLabel="Verified effects"
            rightLabel="Replay proposed"
            left={'{\n  "send_email": false\n}'}
            right={'{\n  "send_email": true\n}'}
          />
        </section>
      </div>

      <SideDrawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        title="Side drawer"
        description="Focus is trapped by Radix Sheet; Escape closes."
      >
        <p className="text-sm text-muted-foreground">
          Use for inspectors and secondary detail without leaving the page.
        </p>
      </SideDrawer>

      <ApprovalDrawer
        open={approvalOpen}
        onOpenChange={setApprovalOpen}
        integration="fixture.export"
        method="write.csv"
        payloadDigest="abcdef0123456789"
        summary="Gallery demo — buttons are local only."
        onApprove={() => {
          toast.success("Approved (gallery)");
          setApprovalOpen(false);
        }}
        onDeny={() => {
          toast.message("Denied (gallery)");
          setApprovalOpen(false);
        }}
      />
    </AppLayout>
  );
}
