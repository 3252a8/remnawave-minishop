import { test, expect } from "@playwright/test";
test("the operator adjusts the real home logo and the sliders of the theme editor follow", async ({
  page,
  context,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/demo/runtime/admin/appearance");
  await page.getByRole("button", { name: "Настройки и логотип" }).first().click();
  // The logo is the theme editor's: the group leads there.
  await page.locator("[data-open-logo]").click();
  await page.locator('[data-expand="logo"]').click();
  const logo = page.locator('[data-section="logo"]');
  const width = logo.locator(".cb-steps").nth(3).locator("button.is-on");
  const before = parseInt((await width.innerText()) || "0");
  const popup = context.waitForEvent("page");
  await logo.getByRole("button", { name: "Изменить границы на главной" }).click();
  const cabinet = await popup;
  await cabinet.setViewportSize({ width: 1440, height: 900 });
  const panel = cabinet.locator(".logo-editor-panel");
  await expect(panel).toBeVisible();
  const handle = cabinet.locator(".logo-grip").first();
  // The demo announcement loads asynchronously and reduces the space available for the logo.
  await expect(cabinet.locator("article.announcement").first()).toBeVisible();
  const original = await handle.boundingBox();
  // Dragged by the edge, then by the arrows.
  await cabinet.mouse.move(original!.x + 14, original!.y + 14);
  await cabinet.mouse.down();
  await cabinet.mouse.move(original!.x + 34, original!.y + 14, { steps: 4 });
  await cabinet.mouse.up();
  await expect.poll(async () => (await handle.boundingBox())?.x).toBeGreaterThan(original!.x);
  await handle.focus();
  await cabinet.keyboard.press("ArrowRight");
  await cabinet.keyboard.press("ArrowRight");
  const chosen = await panel.locator('input[type="number"]').first().inputValue();
  expect(Number(chosen)).toBeGreaterThan(before);
  await panel.getByRole("button", { name: "Свернуть настройки логотипа" }).click();
  await expect(handle).toBeHidden();
  await panel.getByRole("button", { name: "Размер логотипа" }).click();
  await panel.getByRole("button", { name: "Применить к теме" }).click();
  await expect(panel.getByRole("status")).toContainText("переданы");
  // The same value: the slider shows what the handles set.
  await expect(width).toHaveText(`${chosen}%`);
  await expect(page.locator(".cb-editor-state")).toContainText("Не сохранено");
  await expect(cabinet).not.toHaveURL(/logo_editor=/);
  await cabinet.reload();
  await expect(cabinet.locator(".home-brand")).toBeVisible();
  await expect(panel).toHaveCount(0);
  await cabinet.goto("/demo/runtime/home");
  await expect(cabinet.locator(".home-brand")).toBeVisible();
  await expect(cabinet.locator(".logo-editor-panel")).toHaveCount(0);
});

for (const width of [390, 1440]) {
  test(`the page is grouped, and the first group saves the shop's settings ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/appearance");
    const jumps = page.locator(".appearance-jumps button");
    await expect(jumps).toHaveText([
      "Настройки и логотип",
      "Темы",
      "Оформление покупки",
      "Баннеры",
    ]);
    for (const [index, id] of [
      "appearance-settings",
      "appearance-themes",
      "appearance-checkout",
      "appearance-banners",
    ].entries()) {
      await jumps.nth(index).click();
      await expect(page.locator(`#${id}`)).toBeFocused();
      await expect(page.locator(`#${id}`)).toBeInViewport();
    }
    const group = page.locator("#appearance-settings");
    const save = group.getByRole("button", { name: "Сохранить" });
    const choice = group.getByRole("switch", { name: "Выбор режима темы пользователем" });
    await expect(save).toBeDisabled();
    await choice.click();
    await save.click();
    await expect(save).toBeDisabled();
    await expect(choice).not.toBeChecked();
    // What a theme decides is in its editor.
    await expect(group).not.toContainText("Компактная главная");
    expect(await group.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
    // The banners are created beside their list.
    await expect(
      page.locator("#appearance-banners").getByRole("button", { name: "Создать баннер" })
    ).toBeVisible();
  });
}
