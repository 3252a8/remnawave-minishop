import { test, expect, type Page } from "@playwright/test";

// «Move into the editor» (backend/config/theme_packages/migrate.py): a theme of the older
// format becomes a new theme of the editor; the original stays. The demo moves its
// examples as the server does (scripts/export_theme_migration_demo.py).
const url = "/demo/runtime/app/?screen=admin&admin_section=appearance";

async function importTilt(page: Page) {
  const library = page.locator(".appearance-library");
  await library.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles("../examples/theme-effects/tilt.zip");
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
}

/** «Move into the editor»: the item of the card's «⋮», or the compatibility report's. */
async function openMove(page: Page, key: string, from: "card" | "report" = "card") {
  const card = page.locator(`[data-theme-key="${key}"]`);
  if (from === "card") {
    await card.getByRole("button", { name: /^Ещё о теме/ }).click();
    await page.locator("[data-theme-migrate-open]").click();
  } else {
    await card.locator(".theme-compat").getByRole("button").click();
    const report = page.locator(".appearance-compat-report");
    await report.locator("[data-compat-migrate]").getByRole("button").click();
    await expect(report).toHaveCount(0);
  }
  const dialog = page.locator(".theme-migrate-dialog");
  await expect(dialog.locator(`[data-theme-migrate="${key}"]`)).toBeVisible();
  return dialog;
}

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
]) {
  test(`a theme of the older format moves into the editor ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto(url);
    await importTilt(page);
    const dialog = await openMove(page, "tilt");
    await expect(dialog.locator(".admin-kpi-tile")).toHaveCount(3);
    // The script is listed, in plain words; the rules only in the detail.
    const script = dialog.locator('[data-left="script"]');
    await expect(script).toContainText("Скрипт темы не переносится");
    await expect(dialog.locator("[data-migration-left] details code").first()).toBeHidden();
    const name = dialog.locator("[data-migrate-name]");
    await expect(name).toHaveValue(/\(редактор\)$/);
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await dialog.locator("[data-migrate]").click();

    const editor = page.locator(".cb-editor");
    await expect(editor).toHaveAttribute("data-theme-editor", /tilt/);
    // Tilt has one scheme: so has the new theme, and the cabinet offers no choice of mode.
    await page.locator('.cb-rail-item[data-step="colors"]').click();
    await expect(editor.locator("[data-scheme-unused]")).toBeVisible();
    await page.locator('.cb-rail-item[data-step="css"]').click();
    await expect(editor.locator('[data-section="migrated-css"] textarea')).toHaveValue(
      /\.theme-key-tilt-/
    );
    await expect(
      editor.locator('[data-section="migration-left"] [data-left="script"]')
    ).toBeVisible();
    // Tilt's script is like no effect of «Background and effects»: nothing is offered.
    await expect(editor.locator('[data-left="script"] button')).toHaveCount(0);
    await page.locator("[data-editor-back]").click();

    // The original stays; moving again never takes the earlier copy's name.
    await expect(page.locator('[data-theme-key="tilt"]')).toBeVisible();
    const again = await openMove(page, "tilt", "report");
    await expect(again.locator("[data-migrate-name]")).toHaveValue(/\(редактор 2\)$/);
  });
}
