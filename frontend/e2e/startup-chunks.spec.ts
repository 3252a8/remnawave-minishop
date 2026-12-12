import { expect, test } from "@playwright/test";

// The customer's first screen must not pay for code it does not show: the rich
// text editor belongs to the support screens and the admin table cells to
// payment history. A static import of either screen's dependencies once put
// both, and the chart library with them, into every first load.
const HEAVY_CHUNK =
  /\/subscription_webapp(?:_docs_demo)?\.(?:richtext|RichTextEditor|admin)\.[^/]*\.js$/;

const loadedChunks = (page: import("@playwright/test").Page) =>
  page.evaluate(() => performance.getEntriesByType("resource").map((entry) => entry.name));

test("the account and admin home screens defer unused dependencies", async ({ page }) => {
  await page.goto("/demo/runtime/app/");
  await expect(page.locator(".bottom-nav")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect((await loadedChunks(page)).filter((name) => HEAVY_CHUNK.test(name))).toEqual([]);

  await page.goto("/demo/runtime/settings/payments");
  await expect(page.locator(".bottom-nav")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect((await loadedChunks(page)).some((name) => /\.admin\.[^/]*\.js$/.test(name))).toBe(true);

  const adminEditor = /\/subscription_webapp_admin\.richtext\.[^/]*\.js$/;
  await page.goto("/demo/runtime/admin/stats");
  await expect(page.locator(".admin-config-alerts")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect((await loadedChunks(page)).some((name) => adminEditor.test(name))).toBe(false);

  await page.goto("/demo/runtime/admin/broadcast");
  await expect(page.locator(".ProseMirror").first()).toBeVisible();
  expect((await loadedChunks(page)).some((name) => adminEditor.test(name))).toBe(true);
});
