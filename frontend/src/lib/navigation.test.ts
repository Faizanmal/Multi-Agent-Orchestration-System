import { describe, expect, it } from "vitest";
import {
  ALL_MAIN_DESTINATIONS,
  LEGACY_REDIRECTS,
  PRIMARY_NAV,
  SECONDARY_NAV,
  resolveLegacyPath,
} from "./navigation";

describe("information architecture navigation", () => {
  it("exposes the primary workflow, document, run, and approval tasks", () => {
    expect(PRIMARY_NAV.map((i) => i.title)).toEqual([
      "Document intake",
      "Workflows",
      "Runs",
      "Approvals",
    ]);
    expect(PRIMARY_NAV.map((i) => i.href)).toEqual([
      "/documents",
      "/workflows",
      "/runs",
      "/approvals",
    ]);
  });

  it("keeps artifacts and comparisons as secondary context", () => {
    expect(SECONDARY_NAV.map((i) => i.href)).toEqual([
      "/artifacts",
      "/comparisons",
    ]);
  });

  it("maps every legacy path to a recoverable destination", () => {
    for (const [from, to] of Object.entries(LEGACY_REDIRECTS)) {
      expect(to.startsWith("/")).toBe(true);
      expect(from).not.toEqual(to);
      expect(resolveLegacyPath(from)).toBe(to);
    }
  });

  it("rewrites nested /agents/* into settings", () => {
    expect(resolveLegacyPath("/agents/builder")).toBe(
      "/settings/agents/builder"
    );
    expect(resolveLegacyPath("/agents/custom-tool")).toBe(
      "/settings/agents/custom-tool"
    );
  });

  it("does not drop moved main destinations from the destination catalog", () => {
    const required = [
      "/workflows",
      "/runs",
      "/approvals",
      "/artifacts",
      "/comparisons",
      "/getting-started",
      "/settings/agents",
      "/settings/mcp",
      "/settings/plugins",
      "/settings/integrations",
      "/settings/team",
    ];
    for (const href of required) {
      expect(ALL_MAIN_DESTINATIONS).toContain(href);
    }
  });
});
