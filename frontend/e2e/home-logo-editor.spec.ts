import { test, expect } from "@playwright/test";
test("the operator adjusts the real home logo and applies the draft to the admin tab", async ({
  page,
  context,
}) => {
  await page.goto("/demo/runtime/admin/appearance");
  await page.getByRole("button", { name: "Настройки и логотип" }).click();
  const popup = context.waitForEvent("page");
  await page
    .locator(".appearance-brand-settings")
    .getByRole("button", { name: "Изменить границы на главной" })
    .click();
  const cabinet = await popup;
  const panel = cabinet.locator(".logo-editor-panel");
  await expect(panel).toBeVisible();
  const handle = cabinet.locator(".logo-grip").first();
  // The demo announcement loads asynchronously and reduces the space available for the logo.
  await expect(cabinet.locator("article.announcement").first()).toBeVisible();
  await handle.focus();
  const original = await handle.boundingBox();
  await cabinet.keyboard.press("ArrowRight");
  await cabinet.keyboard.press("ArrowRight");
  await expect.poll(async () => (await handle.boundingBox())?.x).toBeGreaterThan(original!.x);
  await panel.getByRole("button", { name: "Свернуть настройки логотипа" }).click();
  await expect(handle).toBeHidden();
  await panel.getByRole("button", { name: "Размер логотипа" }).click();
  await panel.getByRole("button", { name: "Применить к теме" }).click();
  await expect(panel.getByRole("status")).toContainText("переданы");
  await expect(cabinet).not.toHaveURL(/logo_editor=/);
  await cabinet.reload();
  await expect(cabinet.locator(".home-brand")).toBeVisible();
  await expect(panel).toHaveCount(0);
  await page.goto("/demo/runtime/home");
  await expect(page.locator(".home-brand")).toBeVisible();
  await expect(page.locator(".logo-editor-panel")).toHaveCount(0);
});
