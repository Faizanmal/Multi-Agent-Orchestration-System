"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AppLayout } from "@/components/layout/AppLayout";
import {
  DataTable,
  ErrorPanel,
  InlineRetry,
  PageHeader,
  StatusPill,
  type EffectVisualState,
} from "@/components/primitives";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  loadRuns,
  listSavedRunViews,
  saveRunView,
  type RunListItem,
  type RunsFilterParams,
  type SavedRunView,
} from "@/lib/runs-adapter";

function mapStatus(status: string): EffectVisualState {
  const s = status.toLowerCase();
  if (s.includes("fail")) return "failed";
  if (s.includes("complete") || s.includes("success")) return "executed";
  if (s.includes("queue") || s.includes("pending")) return "pending";
  if (s.includes("run")) return "proposed";
  return "pending";
}

const DEFAULT_FILTERS: RunsFilterParams = {
  status: "",
  workflow: "",
  initiator: "",
  created_after: "",
  created_before: "",
  approval_required: false,
  risk: "",
  page: 1,
  page_size: 20,
};

export default function RunsPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [count, setCount] = useState(0);
  const [filters, setFilters] = useState<RunsFilterParams>(DEFAULT_FILTERS);
  const [draft, setDraft] = useState<RunsFilterParams>(DEFAULT_FILTERS);
  const [savedViews, setSavedViews] = useState<SavedRunView[]>([]);

  const applyResult = useCallback(async (next: RunsFilterParams) => {
    const result = await loadRuns(next);
    if (!result.ok) {
      setError(result.error);
      setRuns([]);
      setCount(0);
    } else {
      setError(null);
      setRuns(result.runs);
      setCount(result.count);
    }
    setLoading(false);
  }, []);

  const refresh = useCallback(() => {
    setLoading(true);
    void applyResult(filters);
  }, [applyResult, filters]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const views = listSavedRunViews();
      if (!cancelled) setSavedViews(views);
      setLoading(true);
      const result = await loadRuns(filters);
      if (cancelled) return;
      if (!result.ok) {
        setError(result.error);
        setRuns([]);
        setCount(0);
      } else {
        setError(null);
        setRuns(result.runs);
        setCount(result.count);
      }
      setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [filters]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void applyResult(filters);
    }, 8000);
    return () => window.clearInterval(timer);
  }, [applyResult, filters]);

  const applyDraft = () => {
    setFilters({ ...draft, page: 1, page_size: draft.page_size || 20 });
  };

  const totalPages = Math.max(1, Math.ceil(count / (filters.page_size || 20)));
  const page = filters.page || 1;

  return (
    <AppLayout>
      <PageHeader
        title="Runs"
        description="Filter and inspect workflow executions — status, timing, and recovery entry points."
        crumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Runs" },
        ]}
        actions={<InlineRetry onRetry={() => void refresh()} disabled={loading} />}
      />

      <section
        aria-label="Run filters"
        className="mb-4 grid gap-3 rounded-lg border border-border bg-[hsl(var(--surface-muted))] p-4 md:grid-cols-3 lg:grid-cols-6"
      >
        <div className="space-y-1">
          <Label htmlFor="run-status">Status</Label>
          <Input
            id="run-status"
            placeholder="running, queued…"
            value={draft.status || ""}
            onChange={(e) => setDraft((d) => ({ ...d, status: e.target.value }))}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="run-risk">Risk</Label>
          <select id="run-risk" className="h-10 w-full rounded-md border bg-background px-3 text-sm" value={draft.risk || ""} onChange={(e) => setDraft((d) => ({ ...d, risk: e.target.value }))}>
            <option value="">All risks</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="run-workflow">Workflow ID</Label>
          <Input
            id="run-workflow"
            placeholder="uuid"
            value={draft.workflow || ""}
            onChange={(e) =>
              setDraft((d) => ({ ...d, workflow: e.target.value }))
            }
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="run-initiator">Initiator</Label>
          <Input
            id="run-initiator"
            placeholder="user id"
            value={draft.initiator || ""}
            onChange={(e) =>
              setDraft((d) => ({ ...d, initiator: e.target.value }))
            }
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="run-after">Created after</Label>
          <Input
            id="run-after"
            type="datetime-local"
            value={draft.created_after || ""}
            onChange={(e) =>
              setDraft((d) => ({ ...d, created_after: e.target.value }))
            }
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="run-before">Created before</Label>
          <Input
            id="run-before"
            type="datetime-local"
            value={draft.created_before || ""}
            onChange={(e) =>
              setDraft((d) => ({ ...d, created_before: e.target.value }))
            }
          />
        </div>
        <div className="flex flex-col justify-end gap-2">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={Boolean(draft.approval_required)}
              onChange={(e) =>
                setDraft((d) => ({
                  ...d,
                  approval_required: e.target.checked,
                }))
              }
            />
            Approval required
          </label>
          <div className="flex gap-2">
            <Button type="button" size="sm" onClick={applyDraft}>
              Apply
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                const name = window.prompt("Name this saved view");
                if (!name) return;
                const view = saveRunView(name, { ...draft, page: 1 });
                setSavedViews(listSavedRunViews());
                setFilters(view.filters);
                setDraft(view.filters);
              }}
            >
              Save view
            </Button>
          </div>
        </div>
      </section>

      {savedViews.length > 0 ? (
        <div className="mb-4 flex flex-wrap gap-2" aria-label="Saved run views">
          {savedViews.map((view) => (
            <Button
              key={view.id}
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => {
                setDraft(view.filters);
                setFilters({ ...view.filters, page: 1 });
              }}
            >
              {view.name}
            </Button>
          ))}
        </div>
      ) : null}

      {error ? (
        <ErrorPanel message={error} onRetry={() => void refresh()} />
      ) : (
        <>
          <DataTable
            caption="Workflow runs"
            loading={loading}
            rows={runs}
            emptyTitle="No runs match these filters."
            emptyDescription="Start a workflow from Workflows, or clear filters. This list never invents rows."
            emptyActionLabel="Open Workflows"
            onEmptyAction={() => router.push("/workflows")}
            columns={[
              {
                id: "workflow",
                header: "Workflow",
                cell: (row) => (
                  <Link
                    href={`/runs/${row.id}`}
                    className="hover:underline"
                  >
                    {row.workflowName}
                  </Link>
                ),
              },
              {
                id: "status",
                header: "Status",
                cell: (row) => <StatusPill state={mapStatus(row.status)} />,
              },
              { id: "risk", header: "Risk", cell: (row) => row.risk },
              {
                id: "started",
                header: "Started",
                cell: (row) => (
                  <span className="font-mono text-xs text-muted-foreground">
                    {row.startedAt ?? "—"}
                  </span>
                ),
              },
            ]}
          />
          <div className="mt-4 flex items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">
              {count} total · page {page} of {totalPages}
            </p>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={page <= 1 || loading}
                onClick={() =>
                  setFilters((f) => ({ ...f, page: Math.max(1, (f.page || 1) - 1) }))
                }
              >
                Previous
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={page >= totalPages || loading}
                onClick={() =>
                  setFilters((f) => ({ ...f, page: (f.page || 1) + 1 }))
                }
              >
                Next
              </Button>
            </div>
          </div>
        </>
      )}
    </AppLayout>
  );
}
