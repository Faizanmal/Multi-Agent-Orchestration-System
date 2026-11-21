"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useAuth } from "@/contexts/AuthContext";

export type WorkspaceSummary = {
  id: string;
  name: string;
  slug?: string | null;
  role: "admin" | "member" | "viewer" | string;
  subscription_tier?: string;
};

type WorkspaceContextValue = {
  workspaces: WorkspaceSummary[];
  activeWorkspace: WorkspaceSummary | null;
  isLoading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  selectWorkspace: (workspaceId: string) => Promise<boolean>;
};

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(
  undefined
);

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const HINT_KEY = "ia_workspace_hint_v1";

function getHint(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem(HINT_KEY);
  } catch {
    return null;
  }
}

function setHint(id: string) {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(HINT_KEY, id);
  } catch {
    // ignore
  }
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const { accessToken, isAuthenticated } = useAuth();
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!isAuthenticated || !accessToken) {
      setWorkspaces([]);
      setActiveId(null);
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/auth/workspaces/`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!res.ok) {
        throw new Error(`workspaces_${res.status}`);
      }
      const data = (await res.json()) as {
        workspaces: WorkspaceSummary[];
        active_workspace_id?: string | null;
      };
      const list = data.workspaces || [];
      setWorkspaces(list);
      const authorized = new Set(list.map((w) => w.id));
      const hint = getHint();
      // Hint is only applied if still authorized by the backend list.
      const preferred =
        (hint && authorized.has(hint) && hint) ||
        (data.active_workspace_id &&
          authorized.has(data.active_workspace_id) &&
          data.active_workspace_id) ||
        list[0]?.id ||
        null;
      setActiveId(preferred);
      if (preferred) setHint(preferred);
    } catch (err) {
      setError(err instanceof Error ? err.message : "workspace_load_failed");
      setWorkspaces([]);
      setActiveId(null);
    } finally {
      setIsLoading(false);
    }
  }, [accessToken, isAuthenticated]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      if (cancelled) return;
      await refresh();
    })();
    return () => {
      cancelled = true;
    };
  }, [refresh]);

  const selectWorkspace = useCallback(
    async (workspaceId: string) => {
      if (!accessToken) return false;
      const res = await fetch(`${API_BASE}/api/auth/workspaces/select/`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ workspace_id: workspaceId }),
      });
      if (!res.ok) return false;
      const data = (await res.json()) as {
        active_workspace_id: string;
        workspace: WorkspaceSummary;
      };
      // Re-validate against membership list after select.
      setActiveId(data.active_workspace_id);
      setHint(data.active_workspace_id);
      setWorkspaces((prev) => {
        const exists = prev.some((w) => w.id === data.workspace.id);
        return exists
          ? prev.map((w) =>
              w.id === data.workspace.id ? data.workspace : w
            )
          : [...prev, data.workspace];
      });
      return true;
    },
    [accessToken]
  );

  const activeWorkspace = useMemo(
    () => workspaces.find((w) => w.id === activeId) || null,
    [workspaces, activeId]
  );

  const value = useMemo(
    () => ({
      workspaces,
      activeWorkspace,
      isLoading,
      error,
      refresh,
      selectWorkspace,
    }),
    [workspaces, activeWorkspace, isLoading, error, refresh, selectWorkspace]
  );

  return (
    <WorkspaceContext.Provider value={value}>
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
