import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

export const apiBase = process.env.E2E_API_BASE_URL || "http://127.0.0.1:8000";
const emailDomain = process.env.E2E_EMAIL_DOMAIN || "example.test";
export const testPassword = `E2e-${randomUUID()}-Qa7!`;

export function uniqueEmail(prefix = "phase25") {
  return `${prefix}-${randomUUID()}@${emailDomain}`;
}

export async function signUpThroughUI(page: Page) {
  const email = uniqueEmail();
  await page.goto("/register");
  await page.getByLabel("First Name").fill("Synthetic");
  await page.getByLabel("Last Name").fill("Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Password", { exact: true }).fill(testPassword);
  await page.getByLabel("Confirm Password").fill(testPassword);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create Account" }).click();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });
  return { email, password: testPassword };
}

export async function credentials(page: Page) {
  const origin = new URL(page.url()).origin;
  const response = await page.context().request.post(`${apiBase}/api/auth/refresh/`, {
    data: {},
    headers: { Origin: origin, "X-Auth-Transport": "cookie" },
  });
  expect(response.ok(), "the HttpOnly refresh cookie should establish a short-lived API token").toBeTruthy();
  const token = (await response.json()).access_token as string | undefined;
  expect(token, "refresh should return a short-lived access token").toBeTruthy();
  return { Authorization: `Bearer ${token}` };
}

export async function loadDefaultWorkspace(request: APIRequestContext, page: Page) {
  const headers = await credentials(page);
  const response = await request.get(`${apiBase}/api/auth/workspaces/`, { headers });
  expect(response.ok(), "workspace list should be server backed").toBeTruthy();
  const result = await response.json();
  expect(result.workspaces.length).toBeGreaterThan(0);
  const workspace = result.workspaces.find((row: { id: string }) => row.id === result.active_workspace_id) || result.workspaces[0];
  await page.evaluate((id) => localStorage.setItem("ia_workspace_hint_v1", id), workspace.id);
  return { ...workspace, headers: { ...headers, "X-Workspace-ID": workspace.id } };
}

export async function expectNoExternalWrite(response: { json(): Promise<Record<string, unknown>> }) {
  const body = await response.json();
  expect(body.effect_status).toBe("proposed");
  expect(body.external_write).not.toBe(true);
  return body;
}
