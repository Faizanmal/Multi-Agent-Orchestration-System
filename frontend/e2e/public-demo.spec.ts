import { expect, test } from "@playwright/test";

test("public synthetic document demo shows a truthful result or an explicit outage", async ({ page }, testInfo) => {
  await page.goto("/demo");
  await expect(page.getByText("DEMO · WRITE-DENIED")).toBeVisible();
  await page.getByRole("button", { name: /Run synthetic invoice/ }).click();

  const completed = page.getByText(/Actual parser result · demo fixture/);
  const unavailable = page.getByRole("alert");
  await expect(completed.or(unavailable)).toBeVisible({ timeout: 30_000 });
  if (await completed.isVisible()) {
    await expect(page.getByText(/proposes 0 external effects and executes 0/i)).toBeVisible();
    await expect(page.getByText("Cedar Peak Supplies")).toBeVisible();
  } else {
    await expect(unavailable).toContainText(/unavailable|failed|timeout/i);
    await expect(page.getByText(/Actual parser result · demo fixture/)).toHaveCount(0);
  }

  await testInfo.attach("synthetic-demo-screen", { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });
});
