import { test, expect } from "@playwright/test";
import { expectSubscriptionAlignment } from "./fixtures/home-announcement";
test("an administrator previews the unsaved banner and selected Telegram emoji", async ({
  page,
  context,
}) => {
  await page.goto("/demo/runtime/admin/appearance");
  await page.getByRole("button", { name: "Редактировать баннер" }).first().click();
  const editor = page.getByRole("dialog").last();
  await editor.getByRole("combobox", { name: "Оформление" }).click();
  await page.getByRole("option", { name: "Предупреждение", exact: true }).click();
  await editor.getByRole("textbox", { name: "Заголовок", exact: true }).fill("Проверка черновика");
  await page.locator("button").filter({ hasText: "Выбрать эмодзи" }).last().click();
  const picker = page.getByRole("dialog").last();
  await picker.locator(".picker-tabs button").nth(1).click();
  await picker.locator("button[data-emoji]").first().click();
  await picker.getByRole("button", { name: "Выбрать", exact: true }).click();
  const popup = context.waitForEvent("page");
  await editor.getByRole("button", { name: "Посмотреть в кабинете" }).click();
  const cabinet = await popup;
  const banner = cabinet.locator("article.announcement").filter({ hasText: "Проверка черновика" });
  await expect(banner).toHaveAttribute("data-tone", "warning");
  await expect(banner.locator(".announcement-icon img")).toBeVisible();
  const preview = new URL(cabinet.url());
  for (const compact of [false, true]) {
    if (compact) {
      preview.searchParams.set("mock", "compact");
      await cabinet.goto(preview.href);
    }
    for (const width of [390, 1440]) {
      await cabinet.setViewportSize({ width, height: 900 });
      await expectSubscriptionAlignment(banner);
    }
  }
  await expect(editor).toBeVisible();
});
