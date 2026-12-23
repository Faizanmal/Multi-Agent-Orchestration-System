import { expect, test } from "@playwright/test";
import { apiBase, credentials, expectNoExternalWrite, loadDefaultWorkspace, signUpThroughUI, uniqueEmail, testPassword } from "./helpers";

test("signup, login, reload, and workspace invitation persist on the server", async ({ page, request }, testInfo) => {
  const account = await signUpThroughUI(page);
  const workspace = await loadDefaultWorkspace(request, page);
  const headers = workspace.headers;

  // Verify session rehydration and a fresh server login, not just client state.
  await page.evaluate(() => { localStorage.removeItem("access_token"); localStorage.removeItem("refresh_token"); localStorage.removeItem("auth_token"); });
  await page.goto("/login");
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });
  await page.reload();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });

  const inviteeEmail = uniqueEmail("invitee");
  const invitee = await request.post(`${apiBase}/api/auth/v2/register/`, {
    data: { email: inviteeEmail, password: testPassword, first_name: "Synthetic", last_name: "Invitee" },
  });
  expect(invitee.status()).toBe(200);

  await page.goto("/settings/team");
  await page.getByRole("button", { name: "Create team workspace" }).click();
  await page.getByRole("button", { name: "Invite member" }).click();
  await page.getByLabel("Email address").fill(inviteeEmail);
  await page.getByRole("button", { name: "Send invite" }).click();
  await expect(page.getByText(inviteeEmail)).toBeVisible({ timeout: 20_000 });

  const sessions = await request.get(`${apiBase}/agents/api/collaboration/list_sessions/`, { headers });
  expect(sessions.ok()).toBeTruthy();
  const sessionRows = (await sessions.json()).sessions;
  const invitedSession = sessionRows[0];
  const members = await request.get(`${apiBase}/agents/api/collaboration/${invitedSession.session_id}/team_members/`, { headers });
  expect(members.ok()).toBeTruthy();
  expect(JSON.stringify(await members.json())).toContain(inviteeEmail);

  await testInfo.attach("workspace-invite-screen", { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });
});

test("document intake, review, and mock export are persisted and write-denied", async ({ page, request }, testInfo) => {
  await signUpThroughUI(page);
  const workspace = await loadDefaultWorkspace(request, page);
  await page.reload();
  await page.goto("/documents");
  await page.getByRole("button", { name: "Use sample invoice" }).click();
  await page.getByRole("button", { name: "Approve reviewed fields" }).waitFor({ timeout: 30_000 });
  await testInfo.attach("synthetic-inspector-before-review", { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });

  await page.getByRole("button", { name: "Approve reviewed fields" }).click();
  await page.getByRole("button", { name: "Create mock export receipt" }).waitFor({ timeout: 20_000 });
  await page.getByRole("button", { name: "Create mock export receipt" }).click();

  const list = await request.get(`${apiBase}/workflow-builder/api/documents/`, { headers: workspace.headers });
  expect(list.ok()).toBeTruthy();
  const cases = (await list.json()).cases;
  const sample = cases.find((row: { filename: string }) => row.filename === "sample-invoice.txt");
  expect(sample, "sample case should survive a server read after navigation").toBeTruthy();
  const detail = await request.get(`${apiBase}/workflow-builder/api/documents/${sample.id}/`, { headers: workspace.headers });
  expect(detail.ok()).toBeTruthy();
  const persisted = await detail.json();
  expect(persisted.status).toBe("exported");
  expect(persisted.review?.decision).toBe("approved");
  expect(persisted.exports).toHaveLength(1);
  expect(persisted.exports[0].mode).toBe("mock_read_only");
  expect(persisted.exports[0].verification.payload_digest_matches).toBe(true);
  expect(persisted.exports[0].receipt.external_write).toBe(false);
  await expectNoExternalWrite({ json: async () => persisted.exports[0].receipt });

  await testInfo.attach("persisted-document-export-screen", { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });
});

test("workflow designer blocks publish when a required release gate has no evidence", async ({ page, request }, testInfo) => {
  await signUpThroughUI(page);
  const workspace = await loadDefaultWorkspace(request, page);
  const headers = { ...workspace.headers, "Content-Type": "application/json" };
  const created = await request.post(`${apiBase}/workflow-builder/api/workflows/`, {
    headers,
    data: {
      name: `Phase 25 gated ${Date.now()}`,
      description: "Synthetic regression-gate E2E fixture",
      nodes: [{ id: "trigger", type: "default", position: { x: 80, y: 100 }, data: { label: "Trigger", nodeType: "trigger", payload: {} } }],
      edges: [], variables: {}, settings: { cost_budget: 1 },
    },
  });
  expect(created.status()).toBe(201);
  const workflow = await created.json();
  const gate = await request.put(`${apiBase}/workflow-builder/api/release-gates/${workflow.id}/policy/`, {
    headers,
    data: { workspace_id: workspace.id, expected_revision: 0, required_case_ids: [], enabled: true, block_unknown: true, minimum_pass_ratio: 1 },
  });
  expect(gate.ok()).toBeTruthy();

  await page.evaluate((id) => localStorage.setItem("ia_workspace_hint_v1", id), workspace.id);
  await page.goto("/workflows");
  await page.getByLabel("Open workflow").selectOption(workflow.id);
  await expect(page.getByText("No cases configured. An enabled gate blocks publish until proof exists.")).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept("Phase 25 gated publish test"));
  await page.getByRole("button", { name: "Publish version" }).click();
  await expect(page.getByText(/No mandatory regression cases are configured/)).toBeVisible({ timeout: 20_000 });

  const persisted = await request.get(`${apiBase}/workflow-builder/api/workflows/${workflow.id}/`, { headers });
  expect(persisted.ok()).toBeTruthy();
  expect((await persisted.json()).published_version).toBeNull();
  await testInfo.attach("gated-publish-screen", { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });
});

test("billing page uses verified server state and does not attempt a live checkout", async ({ page }) => {
  await signUpThroughUI(page);
  await page.goto("/settings/billing");
  await expect(page.getByRole("heading", { name: "Billing & Usage" })).toBeVisible();
  await expect(page.getByText(/Verified usage is unavailable|measured/i).first()).toBeVisible({ timeout: 20_000 });
  // Stripe checkout/cancellation is intentionally not opened by this suite.
});
