"use client";

import { useCallback, useEffect, useState } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import {
  ApprovalDrawer,
  EmptyState,
  ErrorPanel,
  InlineRetry,
  PageHeader,
  StatusPill,
} from "@/components/primitives";
import {
  loadApprovals,
  type ApprovalListItem,
} from "@/lib/approvals-adapter";

export default function ApprovalsPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [items, setItems] = useState<ApprovalListItem[]>([]);
  const [reason, setReason] = useState<string | undefined>();
  const [active, setActive] = useState<ApprovalListItem | null>(null);

  const refresh = useCallback(() => {
    setLoading(true);
    void (async () => {
      const result = await loadApprovals();
      if (!result.ok) {
        setError(result.error);
        setItems([]);
      } else {
        setError(null);
        setItems(result.approvals);
        setReason(result.unavailableReason);
      }
      setLoading(false);
    })();
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const result = await loadApprovals();
      if (cancelled) return;
      if (!result.ok) {
        setError(result.error);
        setItems([]);
      } else {
        setItems(result.approvals);
        setReason(result.unavailableReason);
      }
      setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <AppLayout>
      <PageHeader
        title="Approvals"
        description="Consequential effects pause here until granted or denied."
        crumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Approvals" },
        ]}
        actions={<InlineRetry onRetry={() => void refresh()} disabled={loading} />}
      />
      {error ? (
        <ErrorPanel message={error} onRetry={() => void refresh()} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No pending approvals."
          description={
            reason ??
            "When the policy gateway proposes an effect, it will show as Proposed until you decide."
          }
        />
      ) : (
        <ul className="space-y-2">
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="flex w-full items-center justify-between rounded-lg border border-border px-4 py-3 text-left hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => setActive(item)}
              >
                <span className="text-sm font-medium">
                  {item.integration} · {item.method}
                </span>
                <StatusPill
                  state={
                    item.status === "pending"
                      ? "proposed"
                      : item.status === "granted"
                        ? "approved"
                        : item.status === "denied"
                          ? "denied"
                          : "pending"
                  }
                />
              </button>
            </li>
          ))}
        </ul>
      )}
      <ApprovalDrawer
        open={Boolean(active)}
        onOpenChange={(open) => {
          if (!open) setActive(null);
        }}
        integration={active?.integration ?? ""}
        method={active?.method ?? ""}
        payloadDigest={active?.payloadDigest ?? ""}
        state="proposed"
      />
    </AppLayout>
  );
}
