import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { zipSync } from "fflate";

const library = "/demo/runtime/app/?screen=admin&admin_section=appearance";
// A theme of the first contract with classes the core removed and ones it never had; the demo
// carries its report (scripts/export_theme_compat_demo.py).
const retro = path.resolve("../tests/fixtures/themes/retro");

async function importRetro(page: Page) {
  const files = Object.fromEntries(
    ["theme.json", "style.css"].map((name) => [
      `retro/${name}`,
      new Uint8Array(readFileSync(path.join(retro, name))),
    ])
  );
  const libraryPanel = page.locator(".appearance-library");
  await libraryPanel.getByRole("button", { name: "Добавить темы", exact: true }).click();
  const dialog = page.locator(".appearance-import-dialog");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "retro.zip",
    mimeType: "application/zip",
    buffer: Buffer.from(zipSync(files)),
  });
  await expect(dialog.locator(".import-candidate")).toHaveCount(1);
  await dialog.getByRole("button", { name: /Установить/ }).click();
  await expect(dialog).toBeHidden();
}
const updater = "/demo/runtime/admin/stats/updater";

for (const viewport of [
  { width: 1280, height: 900 },
  { width: 390, height: 844 },
]) {
  test(`a theme card says what an update took and opens the report ${viewport.width}`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto(library);
    // Built-in themes: the core draws them from settings, nothing to say of an update.
    for (const key of ["dark", "windows95", "ascii"]) {
      await expect(page.locator(`[data-theme-key="${key}"]`)).toBeVisible();
      await expect(page.locator(`[data-theme-key="${key}"] .theme-compat`)).toHaveCount(0);
    }

    await importRetro(page);
    const old = page.locator('[data-theme-key="retro"] .theme-compat');
    await expect(old).toHaveAttribute("data-level", "broken");
    await expect(old).toContainText("Контракт 1 · 2 правила перестали действовать");
    await old.getByRole("button", { name: "Отчёт о совместимости темы «Ретро»" }).click();
    const report = page.getByRole("dialog", { name: "Совместимость: Ретро" });
    await expect(report.locator("[data-theme-report=retro]")).toBeVisible();
    await expect(report.locator(".admin-kpi-tile")).toHaveCount(5);
    await expect(report.locator(".admin-kpi-tile[data-tone=danger]")).toContainText("2");
    const missing = report.locator('details[data-verdict="missing"]');
    await expect(missing).toHaveAttribute("open", "");
    await expect(missing).toContainText(".addon-expanded");
    const absent = report.locator('details[data-verdict="absent"]');
    await expect(absent).not.toHaveAttribute("open");
    await expect(absent).toContainText(".support-new-ticket-icon");
    await expect(report.locator('[data-warning="important"]')).toContainText("!important");
    await report.locator('details[data-verdict="protected"] summary').click();
    await expect(report.locator('details[data-verdict="protected"] li').first()).toBeVisible();
    expect(await report.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(report).toHaveCount(0);
  });
}

test("the address opens the report of a theme once", async ({ page }) => {
  await page.goto("/demo/runtime/admin/appearance?theme_report=ascii");
  const report = page.getByRole("dialog", { name: "Совместимость: ASCII" });
  await expect(report.locator("[data-theme-report=ascii]")).toBeVisible();
  expect(new URL(page.url()).searchParams.has("theme_report")).toBe(false);
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(page.locator(".appearance-library")).toBeVisible();
  await expect(page.getByRole("dialog", { name: "Совместимость: ASCII" })).toHaveCount(0);
});

for (const width of [390, 1440]) {
  test(`the updater warns about themes the update breaks at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
    await page.goto(updater + "?mock=core-update-themes&theme_preview=dark");
    const dialog = page.getByRole("dialog", { name: "Minishop updates" });
    await dialog.getByRole("textbox").fill("dev");
    await dialog.getByRole("button", { name: "Check", exact: true }).click();
    await dialog.getByRole("button", { name: "View changes" }).click();
    const notes = page.getByRole("dialog", { name: "What’s changing" });
    const warning = notes.locator('[data-theme-warning="retro"]');
    await expect(warning).toContainText("Retro (active): 1 rule will stop working.");
    await expect(warning).toContainText(".install-app-button");
    const link = warning.getByRole("link", { name: "Open the report of “Retro”" });
    await expect(link).toHaveAttribute("href", "/demo/runtime/admin/appearance?theme_report=retro");
    expect(await notes.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  });
}

test("the updater shows no theme line when nothing breaks", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "en"));
  await page.goto(updater + "?mock=core-update&theme_preview=dark");
  const dialog = page.getByRole("dialog", { name: "Minishop updates" });
  await dialog.getByRole("textbox").fill("dev");
  await dialog.getByRole("button", { name: "Check", exact: true }).click();
  await dialog.getByRole("button", { name: "View changes" }).click();
  const notes = page.getByRole("dialog", { name: "What’s changing" });
  await expect(notes.getByRole("listitem").first()).toBeVisible();
  await expect(notes.locator("[data-theme-warning]")).toHaveCount(0);
});
