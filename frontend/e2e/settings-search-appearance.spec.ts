import { expect, test, type Page } from "@playwright/test";

// The settings search leads to where a setting of the look is now: the logo and the tab's
// icon are in the editor of the active theme, the shop's behaviour is on the page itself.

async function search(page: Page, key: string) {
  await page.goto("/demo/runtime/admin/settings");
  await page.locator(".admin-settings-search-input").fill(key);
  await page.getByRole("option").filter({ hasText: key }).first().click();
}
const row = (key: string) => `[data-settings-anchor="settings-field:${key}"]`;

for (const viewport of [
  { width: 390, height: 460 },
  { width: 1280, height: 720 },
])
  test(`the search opens the logo in the theme editor at ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await search(page, "WEBAPP_LOGO_URL");
    const editor = page.locator('[data-theme-editor="dark"][data-step="home"]');
    await expect(editor.locator(row("WEBAPP_LOGO_URL"))).toBeFocused();
    await expect(editor.locator("[data-logo-library]")).toBeInViewport();
    // The request is spent: the editor does not come back with a reload.
    await page.locator("[data-editor-back]").click();
    await expect(editor).toBeHidden();
    await page.reload();
    await expect(page.locator("#appearance-themes")).toBeVisible();
    await expect(page.locator(".cb-editor")).toHaveCount(0);

    // An icon of the shop's own is off: the search leads to the switch it appears with.
    await search(page, "WEBAPP_FAVICON_URL");
    const icon = editor.locator(row("WEBAPP_FAVICON_USE_CUSTOM"));
    await expect(icon).toBeFocused();
    await expect(icon.getByRole("switch")).toBeInViewport({ ratio: 1 });
  });

test("the search opens the group of the shop's behaviour at the setting", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 460 });
  for (const key of [
    "WEBAPP_USER_THEME_MODE_ENABLED",
    "WEBAPP_COMPACT_LOGIN_ENABLED",
    "WEBAPP_ADMIN_THEME_EFFECTS_ENABLED",
  ]) {
    await search(page, key);
    const setting = page.locator(`#appearance-settings ${row(key)}`);
    await expect(setting).toBeFocused();
    await expect(setting.getByRole("switch")).toBeInViewport({ ratio: 1 });
  }
  await search(page, "WEBAPP_DEFAULT_THEME");
  await expect(page.locator("#appearance-themes")).toBeFocused();
  // The library is taller than the screen: it is shown from its heading, not from its middle.
  await expect(page.locator("#appearance-themes .library-title")).toBeInViewport();
});
