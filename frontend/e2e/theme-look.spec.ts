import { expect, test, type Page } from "@playwright/test";

// «Colours and logo» of a theme of somebody else's: the owner's values lie over the
// author's, each with a way back, and the theme stays what it was.
const url = "/demo/runtime/admin/appearance";

async function importTilt(page: Page) {
  const library = page.locator(".appearance-library");
  await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles("../examples/theme-effects/tilt.zip");
  // The question about its JavaScript stands under the theme, not in place of its name.
  const effects = dialog.locator(".candidate-effects");
  const [name, question] = [
    await dialog.locator(".candidate-name").boundingBox(),
    await effects.boundingBox(),
  ];
  expect(question!.y).toBeGreaterThanOrEqual(name!.y + name!.height);
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
}

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
]) {
  test(`the owner changes a theme of another author in place ${viewport.width}`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto(url);
    await importTilt(page);
    const card = page.locator('[data-theme-key="tilt"]');
    await card.locator("[data-theme-look-open]").click();
    const editor = page.locator('[data-theme-look="tilt"]');
    await expect(editor).toBeVisible();
    // Nothing of the owner's yet.
    await expect(editor.locator("[data-reset]")).toHaveCount(0);
    const dialog = page.locator(".cb-editor-dialog");
    await expect(dialog.locator("[data-save]")).toBeDisabled();

    // The corners: a value of the owner's own, with the way back beside it.
    await editor.locator('[data-step="type"]').click();
    const shape = editor.locator('[data-section="look-shape"]');
    const handle = shape.getByRole("slider").first();
    await handle.focus();
    await page.keyboard.press("End");
    await expect(shape.locator("[data-reset]")).toHaveCount(1);
    await expect(dialog.locator("[data-look-reset-all]")).toBeVisible();

    // The preview draws the theme with the value before it is saved.
    if (viewport.width < 900) await dialog.locator("[data-open-preview]").click();
    const shell = page.frameLocator(".theme-preview-frame").locator(".app-shell");
    await expect(shell).toHaveClass(/theme-key-tilt/);
    await expect
      .poll(() => shell.evaluate((el) => getComputedStyle(el).getPropertyValue("--radius").trim()))
      .toBe("32px");
    if (viewport.width < 900) {
      await page.locator(".cb-preview-over").getByRole("button", { name: "Закрыть" }).click();
    }
    await dialog.locator("[data-save]").click();
    await expect(dialog.locator(".cb-editor-state")).toHaveText("Сохранено");
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);

    // It is there after the window is opened again; «Reset» gives the author's back.
    await dialog.locator("[data-editor-back]").click();
    await expect(editor).toBeHidden();
    await card.locator("[data-theme-look-open]").click();
    await editor.locator('[data-step="type"]').click();
    await shape.locator("[data-reset]").click();
    await expect(editor.locator("[data-reset]")).toHaveCount(0);
    await dialog.locator("[data-save]").click();
    await expect(dialog.locator(".cb-editor-state")).toHaveText("Сохранено");
    // The theme is still the author's: no new one appeared.
    await dialog.locator("[data-editor-back]").click();
    await expect(page.locator(".library-theme-card")).toHaveCount(4);
  });
}

test("«Logo» of the page opens the settings of the active theme", async ({ page }) => {
  await page.goto(url);
  await importTilt(page);
  const card = page.locator('[data-theme-key="tilt"]');
  await card.getByRole("button", { name: "Активировать" }).click();
  await expect(card.getByRole("button", { name: "Выбрана" })).toBeVisible();
  await page.getByRole("button", { name: "Настройки и логотип" }).first().click();
  await page.locator("[data-open-logo]").click();
  const editor = page.locator('[data-theme-look="tilt"]');
  await expect(editor).toHaveAttribute("data-step", "logo");
  await expect(editor.locator('[data-section="logo"]')).toBeVisible();

  // The settings search leads to the same place, at the setting itself.
  await page.locator("[data-editor-back]").click();
  await page.locator('[data-admin-section="settings"]').click();
  await page.locator(".admin-settings-search-input").fill("WEBAPP_FAVICON_USE_CUSTOM");
  await page.getByRole("option").first().click();
  await expect(editor).toHaveAttribute("data-step", "logo");
  await expect(
    editor.locator('[data-settings-anchor="settings-field:WEBAPP_FAVICON_USE_CUSTOM"]')
  ).toBeFocused();
});

test("what is changed while the look is being saved stays", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url);
  await importTilt(page);
  await page.locator('[data-theme-key="tilt"] [data-theme-look-open]').click();
  const editor = page.locator('[data-theme-look="tilt"]');
  await editor.locator('[data-step="type"]').click();
  const font = editor.locator('[data-google-font="font_sans"]');
  await font.fill("Rubik");
  await font.blur();
  await page.evaluate(() => {
    document.querySelector<HTMLElement>("[data-save]")!.click();
    const input = document.querySelector<HTMLInputElement>('[data-google-font="font_logo"]')!;
    input.value = "Lobster";
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await expect(page.locator("[data-save]")).toBeEnabled();
  await expect(page.locator(".cb-editor-state")).toHaveText("Не сохранено");
  await expect(font).toHaveValue("Rubik");
  await expect(editor.locator('[data-google-font="font_logo"]')).toHaveValue("Lobster");
});

test("«Move into the editor» is a second action that says what is lost", async ({ page }) => {
  await page.goto(url);
  await importTilt(page);
  const card = page.locator('[data-theme-key="tilt"]');
  await card.getByRole("button", { name: /^Ещё о теме/ }).click();
  await page.locator("[data-theme-migrate-open]").click();
  await expect(page.locator(".theme-migrate-note")).toContainText("Обновления автора");
});
