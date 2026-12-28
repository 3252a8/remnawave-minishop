import { test, expect } from "@playwright/test";

import { editTemplate, openStep, url, watchErrors } from "./checkoutEditor";

test("a template is shown in a theme of the library by the real Mini App", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto(url);
  const editor = await editTemplate(page, "Компактный");
  const choice = editor.getByRole("combobox", { name: "Показать в теме" });
  await expect(choice).toContainText("Без темы");
  await expect(editor.locator(".cb-theme-frame")).toHaveCount(0);

  // Every theme of the library is offered.
  await choice.click();
  await expect(page.getByRole("option")).toHaveText([
    "Без темы",
    "По умолчанию",
    "Windows 95",
    "ASCII",
  ]);
  await page.getByRole("option", { name: "Windows 95", exact: true }).click();
  const app = editor.frameLocator(".cb-theme-frame");
  const window = app.locator(".checkout-preview-overlay .checkout-layout-preview");
  await expect(window).toHaveAttribute("data-scenario", "first_purchase");
  await openStep(editor, "renewal");
  await expect(window).toHaveAttribute("data-scenario", "renewal");
  // The window wears the scheme the theme is drawn in: its light rules hang on the class.
  const tone = await app
    .locator(".app-shell")
    .evaluate((shell) => [...shell.classList].find((name) => /^theme-(light|dark)$/.test(name)));
  await expect(app.locator(`.checkout-preview-overlay.${tone}`)).toBeVisible();

  // The special style speaks of the theme shown and reaches the window in it.
  await openStep(editor, "style");
  await editor.getByRole("button", { name: /^Особый стиль Несколько/ }).click();
  await editor.locator('[data-add="palette"]').click();
  await expect(editor.locator('[data-section="style-differences"]')).toContainText(
    "в теме «Windows 95»"
  );
  await editor
    .locator('[data-style="palette"]')
    .getByRole("button", { name: "Студия", exact: true })
    .click();
  await expect(window.locator('[data-palette="studio"]').first()).toBeAttached();

  // Without a theme the editor draws the window itself again.
  await choice.click();
  await page.getByRole("option", { name: "Без темы", exact: true }).click();
  await expect(editor.locator(".cb-theme-frame")).toHaveCount(0);
  await expect(editor.locator(".cb-preview .checkout-layout-preview")).toBeVisible();
  expect(errors).toEqual([]);
});
