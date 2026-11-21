import type { NextConfig } from "next";

/** Keep in sync with frontend/src/lib/navigation.ts LEGACY_REDIRECTS. */
const LEGACY_REDIRECTS: Record<string, string> = {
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

const nextConfig: NextConfig = {
  images: { unoptimized: true },
  output: "standalone",
  async redirects() {
    return Object.entries(LEGACY_REDIRECTS).map(([source, destination]) => ({
      source,
      destination,
      permanent: false,
    }));
  },
};

export default nextConfig;
