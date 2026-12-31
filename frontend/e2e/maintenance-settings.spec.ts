import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

import { expectNothingToSave } from "./settingsSave";

const locales: Record<"ru" | "en", Record<string, string>> = {
  ru: JSON.parse(readFileSync("../locales/ru.json", "utf8")),
  en: JSON.parse(readFileSync("../locales/en.json", "utf8")),
};

for (const width of [1280, 390]) {
  for (const language of ["ru", "en"] as const) {
    test(`automatic maintenance controls save without changing manual mode at ${width}px in ${language}`, async ({
      page,
    }, testInfo) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((lang) => {
        localStorage.setItem("rw_minishop_demo_language", lang);
      }, language);
      await page.goto("/demo/runtime/admin/settings/operation?theme_preview=dark");
      const copy = locales[language];
      const manual = page.locator(
        '[data-settings-anchor="settings-field:MAINTENANCE_MODE_ENABLED"]'
      );
      const automatic = page.locator(
        '[data-settings-anchor="settings-field:MAINTENANCE_MODE_AUTO_ENABLED"]'
      );
      const delay = page.locator(
        '[data-settings-anchor="settings-field:MAINTENANCE_MODE_AUTO_DELAY_SECONDS"]'
      );
      const manualToggle = manual.getByRole("switch").or(manual.getByRole("checkbox"));
      const automaticToggle = automatic.getByRole("switch").or(automatic.getByRole("checkbox"));
      const originalManual = await manualToggle.getAttribute("aria-checked");
      await expect(automaticToggle).toHaveAccessibleName(
        copy.admin_settings_name_maintenance_mode_auto_enabled
      );
      await expect(automaticToggle).toHaveAttribute("aria-checked", "false");
      await automaticToggle.click();
      await expect(automaticToggle).toHaveAttribute("aria-checked", "true");
      const duration = delay.getByRole("spinbutton");
      await expect(duration).toHaveAccessibleName(
        copy.admin_settings_name_maintenance_mode_auto_delay_seconds
      );
      await duration.fill("120");
      const save = page
        .locator("header")
        .getByRole("button", { name: copy.admin_save, exact: true });
      await save.click();
      const saving = page
        .locator("header")
        .getByRole("button", { name: copy.admin_saving, exact: true });
      await expect(saving).toHaveCount(0);
      await expectNothingToSave(page);
      await expect(automaticToggle).toHaveAttribute("aria-checked", "true");
      await expect(duration).toHaveValue("120");
      expect(await manualToggle.getAttribute("aria-checked")).toBe(originalManual);
      await automatic.scrollIntoViewIfNeeded();
      await delay.scrollIntoViewIfNeeded();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      ).toBeLessThanOrEqual(2);
      await page.screenshot({
        path: testInfo.outputPath(`automatic-maintenance-${width}-${language}.png`),
      });
    });

    test(`dashboard reflects saved manual maintenance at ${width}px in ${language}`, async ({
      page,
    }, testInfo) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((lang) => {
        localStorage.setItem("rw_minishop_demo_language", lang);
      }, language);
      await page.goto("/demo/runtime/admin/stats?theme_preview=dark");

      const copy = locales[language];
      const dashboard = page.locator('[data-admin-active-section="stats"]');
      const warning = dashboard
        .getByRole("status")
        .filter({ hasText: copy.admin_settings_maintenance_active });
      await expect(dashboard.locator(".admin-stats-audience-card").first()).toBeVisible();
      await expect(warning).toHaveCount(0);

      for (const enabled of [true, false]) {
        const menu = page.locator(".admin-mobile-toggle");
        if (await menu.isVisible()) await menu.click();
        await page.locator('[data-admin-section="settings"]').click();
        await page.locator('.settings-rail [data-step="operation"]').click();
        const manual = page.locator(
          '[data-settings-anchor="settings-field:MAINTENANCE_MODE_ENABLED"]'
        );
        await manual.getByRole("switch").or(manual.getByRole("checkbox")).click();
        const save = page
          .locator("header")
          .getByRole("button", { name: copy.admin_save, exact: true });
        await save.click();
        await expectNothingToSave(page);

        if (await menu.isVisible()) await menu.click();
        await page.locator('[data-admin-section="stats"]').click();
        if (enabled) {
          await expect(warning).toBeInViewport();
          await page.screenshot({
            path: testInfo.outputPath(`dashboard-maintenance-${width}-${language}.png`),
          });
        } else {
          await expect(warning).toHaveCount(0);
        }
      }
    });
  }
}
