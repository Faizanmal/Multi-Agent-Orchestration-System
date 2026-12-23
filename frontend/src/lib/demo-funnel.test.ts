import { afterEach, describe, expect, it, vi } from "vitest";
import {
  hasDemoAnalyticsConsent,
  setDemoAnalyticsConsent,
  trackDemoFunnel,
} from "./demo-funnel";

afterEach(() => {
  window.sessionStorage.clear();
  window.localStorage.clear();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("demo funnel privacy controls", () => {
  it("records and sends nothing before explicit session consent", () => {
    const fetchSpy = vi.spyOn(window, "fetch").mockResolvedValue(new Response());
    vi.stubEnv("NEXT_PUBLIC_ANALYTICS_ENDPOINT", "https://analytics.example/events");

    trackDemoFunnel("demo_open");

    expect(window.sessionStorage.getItem("demo_funnel_events")).toBeNull();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("sends only the selected event and timestamp without credentials or identifiers", async () => {
    window.localStorage.setItem("access_token", "must-not-be-forwarded");
    const fetchSpy = vi.spyOn(window, "fetch").mockResolvedValue(new Response());
    vi.stubEnv("NEXT_PUBLIC_ANALYTICS_ENDPOINT", "https://analytics.example/events");
    setDemoAnalyticsConsent(true);

    trackDemoFunnel("completed_run");

    const [url, request] = fetchSpy.mock.calls[0];
    expect(url).toBe("https://analytics.example/events");
    expect(request?.credentials).toBe("omit");
    expect(new Headers(request?.headers).has("Authorization")).toBe(false);
    expect(JSON.parse(String(request?.body))).toEqual({
      event: "completed_run",
      recorded_at: expect.any(String),
    });
    expect(hasDemoAnalyticsConsent()).toBe(true);
  });

  it("clears session records when consent is withdrawn", () => {
    setDemoAnalyticsConsent(true);
    trackDemoFunnel("demo_open");
    setDemoAnalyticsConsent(false);

    expect(hasDemoAnalyticsConsent()).toBe(false);
    expect(window.sessionStorage.getItem("demo_funnel_events")).toBeNull();
  });
});
