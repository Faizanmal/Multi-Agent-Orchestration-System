export type DemoFunnelEvent =
  | "demo_open"
  | "first_run"
  | "completed_run"
  | "comparison_viewed"
  | "invite_link_clicked"
  | "paid_trial_cta_clicked";

const CONSENT_KEY = "demo_funnel_consent";
const EVENTS_KEY = "demo_funnel_events";

export function hasDemoAnalyticsConsent(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.sessionStorage.getItem(CONSENT_KEY) === "yes";
  } catch {
    return false;
  }
}

export function setDemoAnalyticsConsent(enabled: boolean): void {
  if (typeof window === "undefined") return;
  try {
    if (enabled) window.sessionStorage.setItem(CONSENT_KEY, "yes");
    else {
      window.sessionStorage.removeItem(CONSENT_KEY);
      window.sessionStorage.removeItem(EVENTS_KEY);
    }
  } catch {
    // Consent controls stay usable if browser storage is disabled.
  }
}

export function trackDemoFunnel(event: DemoFunnelEvent): void {
  if (!hasDemoAnalyticsConsent()) return;
  const recordedAt = new Date().toISOString();
  try {
    const previous = JSON.parse(window.sessionStorage.getItem(EVENTS_KEY) || "[]") as Array<{event:string;recordedAt:string}>;
    window.sessionStorage.setItem(EVENTS_KEY, JSON.stringify([...previous, { event, recordedAt }].slice(-50)));
  } catch {
    // Session storage can be disabled; analytics must never block the demo.
  }

  const endpoint = process.env.NEXT_PUBLIC_ANALYTICS_ENDPOINT?.trim();
  if (!endpoint) return;
  void fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ event, recorded_at: recordedAt }),
    keepalive: true,
    credentials: "omit",
  }).catch(() => {});
}
