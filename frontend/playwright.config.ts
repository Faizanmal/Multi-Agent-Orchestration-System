import { defineConfig, devices } from "@playwright/test";

const environment = (process.env.E2E_ENV || "local").toLowerCase();
const baseURL = process.env.E2E_BASE_URL || "http://127.0.0.1:3000";
const apiURL = process.env.E2E_API_BASE_URL || "http://127.0.0.1:8000";
const target = new URL(baseURL);
const allowedHosts = new Set(
  (process.env.E2E_ALLOWED_HOSTS || "127.0.0.1,localhost")
    .split(",")
    .map((host) => host.trim().toLowerCase())
    .filter(Boolean),
);

if (!new Set(["local", "staging"]).has(environment)) {
  throw new Error("E2E_ENV must be local or staging; production browser tests are disabled.");
}
if (!allowedHosts.has(target.hostname.toLowerCase())) {
  throw new Error("E2E_BASE_URL host must exactly match an E2E_ALLOWED_HOSTS entry.");
}
if (environment === "local" && !new Set(["127.0.0.1", "localhost", "::1"]).has(target.hostname)) {
  throw new Error("Local E2E can only target loopback.");
}
if (target.hostname.split(".").some((label) => ["prod", "production"].includes(label.toLowerCase()))) {
  throw new Error("Production hosts are prohibited by the E2E runner.");
}

process.env.E2E_API_BASE_URL = apiURL;

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : 1,
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
  outputDir: "test-results/e2e",
  use: {
    baseURL,
    channel: "chrome",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    actionTimeout: 10_000,
    navigationTimeout: 30_000,
  },
  projects: [
    { name: "desktop-chrome", use: { ...devices["Desktop Chrome"], channel: "chrome" } },
    {
      name: "mobile-chrome-public-smoke",
      testMatch: "**/public-demo.spec.ts",
      use: { ...devices["Pixel 7"], channel: "chrome" },
    },
  ],
  // Backend and frontend servers are deliberately not auto-launched here: the
  // runner must point at an explicitly allowlisted local or isolated staging deployment.
});
