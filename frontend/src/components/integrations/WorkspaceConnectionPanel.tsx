"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import apiClient from "@/lib/api";
import { useWorkspace } from "@/contexts/WorkspaceContext";

type Integration = { id: string; name: string; status?: string };
type ToolDefinition = {
  name: string;
  description?: string;
  provider?: string;
  integration_id?: string;
};
type Connection = {
  id: string;
  integration_id: string | null;
  provider: string;
  scopes: string[];
  allowed_tools: string[];
  status: string;
  health: string;
  expires_at: string | null;
  last_used_at: string | null;
  rate_limit: Record<string, number>;
  budget_limit: string | null;
};

function isReadTool(name: string) {
  const action = name.split(".").slice(1).join(".").toLowerCase();
  return /^(get_|list_|read_|search_|fetch_|query_|check_|find_)/.test(action) ||
    ["get", "list", "read", "search", "query", "fetch"].includes(action);
}

export function WorkspaceConnectionPanel() {
  const { activeWorkspace } = useWorkspace();
  const [integrations, setIntegrations] = useState<Integration[]>([]);
  const [tools, setTools] = useState<ToolDefinition[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [integrationId, setIntegrationId] = useState("");
  const [selectedTools, setSelectedTools] = useState<string[]>([]);
  const [credential, setCredential] = useState("");
  const [maxCalls, setMaxCalls] = useState("60");
  const [windowSeconds, setWindowSeconds] = useState("60");
  const [budget, setBudget] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [working, setWorking] = useState(false);
  const [message, setMessage] = useState("");
  const isAdmin = activeWorkspace?.role === "admin";

  const reload = useCallback(async () => {
    if (!activeWorkspace) return;
    const [integrationData, toolResponse, connectionData] = await Promise.all([
      apiClient.getAPIIntegrations(),
      apiClient.getIntegrationTools(),
      apiClient.getWorkspaceConnections(),
    ]);
    const rawIntegrations = Array.isArray(integrationData)
      ? integrationData
      : integrationData.results || integrationData.integrations || [];
    setIntegrations(rawIntegrations as Integration[]);
    setTools((toolResponse.data?.results || []) as ToolDefinition[]);
    setConnections((connectionData.results || []).filter(
      (item) => item.workspace_id === activeWorkspace.id,
    ) as Connection[]);
  }, [activeWorkspace]);

  useEffect(() => {
    void Promise.resolve()
      .then(reload)
      .catch(() => setMessage("Could not load workspace connections."));
  }, [reload]);

  const selectedIntegration = integrations.find((item) => item.id === integrationId);
  const availableTools = useMemo(
    () => tools.filter((tool) => tool.integration_id === integrationId),
    [tools, integrationId],
  );

  async function saveAndTest() {
    if (!activeWorkspace || !selectedIntegration || !credential.trim() || !selectedTools.length) {
      setMessage("Choose an integration and at least one permitted tool, then enter its credential.");
      return;
    }
    setWorking(true);
    setMessage("");
    try {
      const provider = availableTools[0]?.provider;
      if (!provider) throw new Error("Provider metadata is unavailable.");
      const scopes = Array.from(new Set(selectedTools.map((name) =>
        `${provider}.${isReadTool(name) ? "read" : "write"}`,
      )));
      await apiClient.createWorkspaceConnection({
        workspace_id: activeWorkspace.id,
        integration_id: selectedIntegration.id,
        provider,
        scopes,
        allowed_tools: selectedTools,
        credentials: { api_key: credential },
        rate_limit: { max_calls: Number(maxCalls), window_seconds: Number(windowSeconds) },
        budget_limit: budget || null,
        expires_at: expiresAt ? new Date(expiresAt).toISOString() : null,
      });
      setCredential("");
      const test = await apiClient.testAPIIntegration(selectedIntegration.id);
      setMessage(test.success ? "Connection saved and tested successfully." : "Connection saved, but the test failed.");
      await reload();
    } catch {
      setCredential("");
      setMessage("Connection could not be saved or tested. Check provider credentials and workspace permissions.");
    } finally {
      setWorking(false);
    }
  }

  async function disconnect(id: string) {
    setWorking(true);
    try {
      await apiClient.revokeWorkspaceConnection(id);
      await reload();
      setMessage("Connection disconnected and its stored credential removed.");
    } catch {
      setMessage("Could not disconnect this connection.");
    } finally {
      setWorking(false);
    }
  }

  async function rotate(id: string) {
    setWorking(true);
    try {
      await apiClient.rotateWorkspaceConnection(id);
      await reload();
      setMessage("Credential encryption key was rewrapped with the active KMS key version.");
    } catch {
      setMessage("Key rotation requires a configured KMS backed connection.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <section id="workspace-connection-panel" className="rounded-xl border bg-card p-5 space-y-5" aria-labelledby="workspace-connections-title">
      <div>
        <h2 id="workspace-connections-title" className="text-lg font-semibold">Workspace connection permissions</h2>
        <p className="text-sm text-muted-foreground">Credentials are write only. Review each provider tool and its read or write permission before connecting.</p>
      </div>

      {isAdmin ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-3">
            <label className="block text-sm font-medium" htmlFor="connection-integration">Provider connection</label>
            <select id="connection-integration" className="w-full rounded-md border bg-background p-2 text-sm" value={integrationId} onChange={(event) => { setIntegrationId(event.target.value); setSelectedTools([]); }}>
              <option value="">Choose an existing provider integration</option>
              {integrations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <label className="block text-sm font-medium" htmlFor="connection-secret">Provider credential</label>
            <input id="connection-secret" type="password" autoComplete="new-password" className="w-full rounded-md border bg-background p-2 text-sm" value={credential} onChange={(event) => setCredential(event.target.value)} placeholder="Enter a new credential" />
            <p className="text-xs text-muted-foreground">This value is sent once for encryption and is never returned to the page.</p>
            <div className="grid grid-cols-3 gap-2">
              <label className="text-xs">Calls per window<input aria-label="Maximum calls" className="mt-1 w-full rounded-md border bg-background p-2" type="number" min="1" value={maxCalls} onChange={(event) => setMaxCalls(event.target.value)} /></label>
              <label className="text-xs">Window seconds<input aria-label="Rate window seconds" className="mt-1 w-full rounded-md border bg-background p-2" type="number" min="1" value={windowSeconds} onChange={(event) => setWindowSeconds(event.target.value)} /></label>
              <label className="text-xs">Budget limit<input aria-label="Budget limit" className="mt-1 w-full rounded-md border bg-background p-2" type="number" min="0" step="0.01" value={budget} onChange={(event) => setBudget(event.target.value)} placeholder="Optional" /></label>
            </div>
            <label className="block text-xs">Credential expiration (optional)<input aria-label="Credential expiration" className="mt-1 w-full rounded-md border bg-background p-2" type="datetime-local" value={expiresAt} onChange={(event) => setExpiresAt(event.target.value)} /></label>
            <button className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50" disabled={working || !activeWorkspace} onClick={() => void saveAndTest()}>
              {working ? "Working…" : "Save and test connection"}
            </button>
          </div>

          <fieldset className="min-w-0 space-y-2">
            <legend className="mb-1 text-sm font-medium">Allowed provider tools</legend>
            {availableTools.length ? availableTools.map((tool) => (
              <label key={tool.name} className="flex cursor-pointer items-start gap-2 rounded-md border p-2 text-sm">
                <input type="checkbox" checked={selectedTools.includes(tool.name)} onChange={(event) => setSelectedTools((current) => event.target.checked ? [...current, tool.name] : current.filter((name) => name !== tool.name))} />
                <span><span className="font-medium">{tool.name}</span><span className="ml-2 rounded bg-muted px-1.5 py-0.5 text-xs">{isReadTool(tool.name) ? "read" : "write"}</span><span className="mt-1 block text-xs text-muted-foreground">{tool.description}</span></span>
              </label>
            )) : <p className="rounded-md border border-dashed p-4 text-sm text-muted-foreground">Choose a provider integration to review its tool permissions.</p>}
          </fieldset>
        </div>
      ) : <p className="text-sm text-muted-foreground">Workspace administrators manage connection credentials and permissions.</p>}

      {message && <p role="status" aria-live="polite" className="text-sm">{message}</p>}
      <div className="space-y-2">
        <h3 className="text-sm font-medium">Current workspace connections</h3>
        {connections.length ? connections.map((connection) => (
          <div key={connection.id} className="flex flex-col justify-between gap-3 rounded-lg border p-3 sm:flex-row sm:items-center">
            <div className="min-w-0">
              <p className="font-medium">{connection.provider} · {connection.status} · {connection.health}</p>
              <p className="text-xs text-muted-foreground">Scopes: {connection.scopes.join(", ") || "none"}</p>
              <p className="text-xs text-muted-foreground">Tools: {connection.allowed_tools.join(", ") || "none"}</p>
              <p className="text-xs text-muted-foreground">Last used: {connection.last_used_at ? new Date(connection.last_used_at).toLocaleString() : "Never"}{connection.expires_at ? ` · Expires ${new Date(connection.expires_at).toLocaleString()}` : ""}</p>
            </div>
            {isAdmin && <div className="flex gap-2"><button className="rounded-md border px-3 py-1.5 text-xs" disabled={working} onClick={() => void rotate(connection.id)}>Rotate key</button><button className="rounded-md border border-destructive/40 px-3 py-1.5 text-xs text-destructive" disabled={working} onClick={() => void disconnect(connection.id)}>Disconnect</button></div>}
          </div>
        )) : <p className="rounded-md border border-dashed p-4 text-sm text-muted-foreground">No scoped connections for this workspace yet.</p>}
      </div>
    </section>
  );
}
