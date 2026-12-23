/**
 * Real data adapter for Runs — uses workflow-builder executions when available.
 * Returns typed empty/error states; never fabricates chart series.
 */

import apiClient from "@/lib/api";

export type RunListItem = {
  id: string;
  workflowName: string;
  workflowId?: string;
  status: string;
  risk: string;
  startedAt?: string | null;
  initiatorId?: string | null;
};

export type RunsFilterParams = {
  status?: string;
  workflow?: string;
  initiator?: string;
  created_after?: string;
  created_before?: string;
  approval_required?: boolean;
  risk?: string;
  page?: number;
  page_size?: number;
};

export type RunsLoadResult =
  | {
      ok: true;
      runs: RunListItem[];
      count: number;
      page: number;
      pageSize: number;
      next: string | null;
      previous: string | null;
    }
  | { ok: false; error: string };

function mapRuns(list: unknown[]): RunListItem[] {
  return list.map((item, index) => {
    const row = item as Record<string, unknown>;
    const workflow =
      (row.workflow as Record<string, unknown> | undefined) || undefined;
    return {
      id: String(row.id ?? `run-${index}`),
      workflowName: String(
        row.workflow_name ??
          row.workflowName ??
          workflow?.name ??
          row.name ??
          "Workflow"
      ),
      workflowId: row.workflow_id
        ? String(row.workflow_id)
        : workflow?.id
          ? String(workflow.id)
          : undefined,
      status: String(row.display_status ?? row.status ?? "unknown"),
      risk: String(row.risk_level ?? "low"),
      startedAt:
        (row.started_at as string | null | undefined) ??
        (row.startedAt as string | null | undefined) ??
        (row.created_at as string | null | undefined) ??
        null,
      initiatorId: row.initiator_id
        ? String(row.initiator_id)
        : workflow?.user
          ? String(workflow.user)
          : null,
    };
  });
}

export async function loadRuns(
  filters: RunsFilterParams = {}
): Promise<RunsLoadResult> {
  try {
    const client = apiClient as unknown as {
      getWorkflowExecutions?: (params?: Record<string, string | number | undefined>) => Promise<unknown>;
    };

    if (typeof client.getWorkflowExecutions === "function") {
      const page = filters.page || 1;
      const pageSize = filters.page_size || 20;
      const query: {
        status?: string;
        workflow?: string;
        initiator?: string;
        created_after?: string;
        created_before?: string;
        approval_required?: string;
        risk?: string;
        page?: number;
        page_size?: number;
      } = {
        status: filters.status || undefined,
        workflow: filters.workflow || undefined,
        initiator: filters.initiator || undefined,
        created_after: filters.created_after || undefined,
        created_before: filters.created_before || undefined,
        approval_required: filters.approval_required ? "true" : undefined,
        risk: filters.risk || undefined,
        page,
        page_size: pageSize,
      };
      const raw = await client.getWorkflowExecutions(query);
      // AxiosResponse or bare payload
      const payload =
        raw && typeof raw === "object" && "data" in (raw as object)
          ? (raw as { data: unknown }).data
          : raw;

      if (Array.isArray(payload)) {
        const runs = mapRuns(payload);
        return {
          ok: true,
          runs,
          count: runs.length,
          page,
          pageSize,
          next: null,
          previous: null,
        };
      }

      const paged = payload as {
        results?: unknown[];
        executions?: unknown[];
        count?: number;
        next?: string | null;
        previous?: string | null;
      };
      const list = Array.isArray(paged.results)
        ? paged.results
        : Array.isArray(paged.executions)
          ? paged.executions
          : [];
      const runs = mapRuns(list);
      return {
        ok: true,
        runs,
        count: typeof paged.count === "number" ? paged.count : runs.length,
        page,
        pageSize,
        next: paged.next ?? null,
        previous: paged.previous ?? null,
      };
    }

    return {
      ok: true,
      runs: [],
      count: 0,
      page: 1,
      pageSize: 20,
      next: null,
      previous: null,
    };
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Failed to load runs from API";
    return { ok: false, error: message };
  }
}

const SAVED_VIEWS_KEY = "ia_saved_run_views_v1";

export type SavedRunView = {
  id: string;
  name: string;
  filters: RunsFilterParams;
};

export function listSavedRunViews(): SavedRunView[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(SAVED_VIEWS_KEY);
    return raw ? (JSON.parse(raw) as SavedRunView[]) : [];
  } catch {
    return [];
  }
}

export function saveRunView(name: string, filters: RunsFilterParams): SavedRunView {
  const view: SavedRunView = {
    id: `view-${Date.now()}`,
    name,
    filters,
  };
  const next = [view, ...listSavedRunViews()].slice(0, 12);
  try {
    localStorage.setItem(SAVED_VIEWS_KEY, JSON.stringify(next));
  } catch {
    // ignore
  }
  return view;
}
