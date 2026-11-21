import { beforeEach, describe, expect, it } from "vitest";
import { getRecentPaths, pushRecentPath } from "./recent-items";

describe("recent items", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  it("records recent paths without using them for authz", () => {
    pushRecentPath("/runs");
    pushRecentPath("/workflows");
    pushRecentPath("/runs");
    expect(getRecentPaths()[0]).toBe("/runs");
    expect(getRecentPaths()).toContain("/workflows");
  });

  it("ignores login paths", () => {
    pushRecentPath("/login");
    expect(getRecentPaths()).toEqual([]);
  });
});
