import type { Page } from "@playwright/test";

/**
 * Opens a section of the admin panel as a person does. The menu in the sidebar lists either the
 * sections or the screens of the settings; the look, the translations, the documents and the
 * plugins stand among the latter, and on a phone on the overview of the settings.
 */
export async function openAdminSection(page: Page, id: string): Promise<void> {
  await page.locator(".admin-header").waitFor();
  const toggle = page.locator(".admin-mobile-toggle");
  const back = page.locator('[data-admin-action="back-to-settings"]');
  // On a phone a screen of the settings has the way back in the place of the menu.
  if (await back.isVisible()) {
    await back.click();
    await toggle.waitFor();
  }
  const drawer = await toggle.isVisible();
  const sidebar = page.locator(".admin-sidebar");
  if (drawer) await toggle.click();
  const entry = sidebar.locator(`[data-admin-section="${id}"]`);
  const sections = sidebar.locator("[data-admin-main-menu]");
  if (!(await entry.count()) && (await sections.count())) await sections.click();
  if (!(await entry.count())) {
    await sidebar.locator('[data-admin-section="settings"]').click();
    if (drawer) {
      await page.locator(`.settings-screens [data-settings-item="${id}"]`).click();
      return;
    }
  }
  await entry.click();
}
