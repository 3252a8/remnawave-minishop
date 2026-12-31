import { expect, type Page } from "@playwright/test";

/** Nothing is left to save: the header's Save rests, and a phone does not show it at all. */
export async function expectNothingToSave(page: Page): Promise<void> {
  const save = page.locator(".admin-header-save.is-idle");
  await expect(save).toBeDisabled();
  if ((page.viewportSize()?.width ?? 1280) <= 560) await expect(save).toBeHidden();
  else await expect(save).toBeVisible();
}
