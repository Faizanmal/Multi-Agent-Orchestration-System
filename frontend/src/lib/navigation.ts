/**
 * Information architecture — single source for primary/secondary nav and legacy redirects.
 */

export type NavBadge = "Experimental" | "Beta";

export type NavItemConfig = {
  title: string;
  href: string;
  /** Landmark / SR hint */
  description?: string;
  badge?: NavBadge;
  /** If set, RequireRole must match (frontend only — backend still enforces). */
  requireRole?: "admin" | "user" | "viewer";
};

/** Three primary tasks. */
export const PRIMARY_NAV: NavItemConfig[] = [
  { title: "Document intake", href: "/documents", description: "Review extracted invoice fields and mock exports" },
  {
    title: "Workflows",
    href: "/workflows",
    description: "Create and version workflows",
  },
  { title: "Runs", href: "/runs", description: "Inspect and recover runs" },
  {
    title: "Approvals",
    href: "/approvals",
    description: "Approve or deny proposed effects",
  },
];

/** Contextual secondary (artifacts / comparisons). */
export const SECONDARY_NAV: NavItemConfig[] = [
  {
    title: "Artifacts",
    href: "/artifacts",
    description: "Run artifacts and exports",
  },
  {
    title: "Comparisons",
    href: "/comparisons",
    description: "Revision and effect diffs",
  },
];

/** Moved under Settings — old paths redirect here. */
export const SETTINGS_TOOLS_NAV: NavItemConfig[] = [
  { title: "Agents", href: "/settings/agents" },
  { title: "Agent builder", href: "/settings/agents/builder" },
  { title: "Integrations", href: "/settings/integrations" },
  {
    title: "MCP tools",
    href: "/settings/mcp",
    badge: "Experimental",
  },
  {
    title: "Plugins",
    href: "/settings/plugins",
    badge: "Experimental",
  },
  {
    title: "Webhooks",
    href: "/settings/webhooks",
    badge: "Experimental",
  },
  {
    title: "Pipelines",
    href: "/settings/pipelines",
    badge: "Experimental",
  },
  {
    title: "Coordination",
    href: "/settings/coordination",
    badge: "Experimental",
  },
  {
    title: "Intelligence",
    href: "/settings/intelligence",
    badge: "Experimental",
  },
  { title: "Automations", href: "/settings/automations" },
  { title: "Chat", href: "/settings/chat" },
  { title: "Analytics", href: "/settings/analytics" },
  { title: "Analytics privacy", href: "/settings/analytics-privacy" },
  { title: "Reports", href: "/settings/reports" },
  { title: "Notifications", href: "/settings/notifications" },
  { title: "Team", href: "/settings/team", requireRole: "admin" },
  { title: "Audit trail", href: "/settings/audit", requireRole: "admin" },
  { title: "Operations health", href: "/settings/operations", requireRole: "admin" },
  {
    title: "Product analytics",
    href: "/settings/product-analytics",
    requireRole: "admin",
  },
  { title: "Billing", href: "/settings/billing" },
  { title: "Design system", href: "/settings/design-system" },
];

export const UTILITY_NAV: NavItemConfig[] = [
  { title: "Getting started", href: "/getting-started" },
  { title: "Dashboard", href: "/dashboard" },
  { title: "Settings", href: "/settings" },
];

/** Old path → new path (client + next.config must stay in sync). */
export const LEGACY_REDIRECTS: Record<string, string> = {
  "/agents": "/settings/agents",
  "/agents/builder": "/settings/agents/builder",
  "/integrations": "/settings/integrations",
  "/mcp": "/settings/mcp",
  "/plugins": "/settings/plugins",
  "/webhooks": "/settings/webhooks",
  "/pipelines": "/settings/pipelines",
  "/coordination": "/settings/coordination",
  "/intelligence": "/settings/intelligence",
  "/automations": "/settings/automations",
  "/chat": "/settings/chat",
  "/analytics": "/settings/analytics",
  "/reports": "/settings/reports",
  "/notifications": "/settings/notifications",
  "/workspace": "/dashboard",
};

export function resolveLegacyPath(pathname: string): string | null {
  if (LEGACY_REDIRECTS[pathname]) return LEGACY_REDIRECTS[pathname];
  // Prefix match for nested agent routes
  if (pathname.startsWith("/agents/")) {
    return `/settings${pathname}`;
  }
  return null;
}

export const ALL_MAIN_DESTINATIONS: string[] = [
  ...PRIMARY_NAV.map((i) => i.href),
  ...SECONDARY_NAV.map((i) => i.href),
  ...SETTINGS_TOOLS_NAV.map((i) => i.href),
  ...UTILITY_NAV.map((i) => i.href),
];
