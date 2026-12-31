import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { REFERRAL_SETTING_KEYS } from "../src/lib/admin/tariffSettings";

import { expectNothingToSave } from "./settingsSave";

const locales: Record<"ru" | "en", Record<string, string>> = {
  ru: JSON.parse(readFileSync("../locales/ru.json", "utf8")),
  en: JSON.parse(readFileSync("../locales/en.json", "utf8")),
};

for (const width of [1280, 390]) {
  test(`trial settings keep independent login method values at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/tariffs?theme_preview=dark");
    await page.getByRole("button", { name: /^Пробный период/ }).click();
    const content = page.locator("#admin-trial-settings-content");
    const methods = content.locator(".admin-settings-field-group").filter({
      has: page.getByText("Условия по способам входа", { exact: true }),
    });
    const select = methods.locator(".admin-select-trigger");
    const field = (key: string) =>
      methods
        .locator(".admin-setting")
        .filter({
          has: page.getByText(key, { exact: true }),
        })
        .getByRole("spinbutton");
    await field("TRIAL_EMAIL_DURATION_DAYS").fill("2");
    await select.click();
    await page.getByRole("option", { name: "Telegram", exact: true }).click();
    await field("TRIAL_TELEGRAM_DURATION_DAYS").fill("5");
    await field("TRIAL_TELEGRAM_TRAFFIC_LIMIT_GB").fill("0");
    await content.getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(content.locator(".admin-tariff-settings-save-row")).toHaveCount(0);
    await expect(field("TRIAL_TELEGRAM_DURATION_DAYS")).toHaveValue("5");
    await expect(field("TRIAL_TELEGRAM_TRAFFIC_LIMIT_GB")).toHaveValue("0");
    await select.click();
    await page.getByRole("option", { name: /^Email/ }).click();
    await expect(field("TRIAL_EMAIL_DURATION_DAYS")).toHaveValue("2");
    await expect(field("TRIAL_EMAIL_TRAFFIC_LIMIT_GB")).toHaveValue("");
    await expect(field("TRIAL_EMAIL_HWID_DEVICE_LIMIT")).toHaveValue("");
    expect(await methods.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(2);
  });

  test(`trial premium title can be saved and reset at ${width}px`, async ({ page }, testInfo) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/tariffs?theme_preview=dark");

    const trigger = page.getByRole("button", { name: /^Пробный период/ });
    await trigger.click();
    const content = page.locator("#admin-trial-settings-content");
    const general = content.locator(".admin-settings-field-group").filter({
      has: page.getByText("Общие настройки", { exact: true }),
    });
    const titleRow = general.locator(".admin-trial-setting-row").filter({
      has: page.locator("code", { hasText: "TRIAL_PREMIUM_TITLE" }),
    });
    const input = titleRow.getByRole("textbox", {
      name: "Название премиум-раздела пробного периода",
      exact: true,
    });
    const duration = general
      .locator(".admin-trial-setting-row")
      .filter({ has: page.locator("code", { hasText: "TRIAL_DURATION_DAYS" }) })
      .getByRole("spinbutton");
    const save = content.getByRole("button", { name: "Сохранить", exact: true });
    const saveRow = content.locator(".admin-tariff-settings-save-row");

    await expect(input).toBeVisible();
    await expect(input).toHaveValue("");
    await expect(titleRow).toContainText("на языке пользователя");
    await expect(general.getByRole("spinbutton")).toHaveCount(4);
    const originalDuration = await duration.inputValue();
    const title = "Обход блокировок — пробный доступ";

    await input.fill("Не сохранено");
    await titleRow.getByRole("button", { name: "Сбросить", exact: true }).click();
    await expect(input).toHaveValue("");
    await expect(titleRow.getByRole("button", { name: "Сбросить", exact: true })).toHaveCount(0);

    await input.fill(title);
    await duration.fill(String(Number(originalDuration) + 1));
    await save.click();
    await expect(saveRow).toHaveCount(0);
    await expect(input).toHaveValue(title);
    await trigger.click();
    await expect(content).toHaveCount(0);
    await trigger.click();
    await expect(input).toHaveValue(title);
    await expect(duration).toHaveValue(String(Number(originalDuration) + 1));

    await input.scrollIntoViewIfNeeded();
    const bounds = await input.boundingBox();
    expect(bounds).not.toBeNull();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
    expect(
      await general.evaluate((element) => element.scrollWidth - element.clientWidth)
    ).toBeLessThanOrEqual(2);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    ).toBeLessThanOrEqual(2);
    await input.fill("");
    await duration.fill(originalDuration);
    await save.click();
    await expect(saveRow).toHaveCount(0);
    await trigger.click();
    await expect(content).toHaveCount(0);
    await trigger.click();
    await expect(input).toHaveValue("");
    await expect(duration).toHaveValue(originalDuration);
    await page.screenshot({
      path: testInfo.outputPath(`trial-settings-${width}.png`),
      fullPage: true,
    });
    expect(errors).toEqual([]);
  });
}

for (const width of [1280, 390]) {
  for (const language of ["ru", "en"] as const) {
    test(`gift activation referral rule can be saved and reset at ${width}px in ${language}`, async ({
      page,
    }, testInfo) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((lang) => {
        localStorage.setItem("rw_minishop_demo_language", lang);
      }, language);
      await page.goto("/demo/runtime/admin/settings/referral?theme_preview=dark");

      const copy = locales[language];
      const content = page.locator('[data-settings-program="referral"]');
      const trigger = page.locator('[data-settings-tab="partner"]');
      const giftRow = content.locator(".admin-setting").filter({
        has: page.getByText("REFERRAL_GIFT_ACTIVATION_ENABLED", { exact: true }),
      });
      const rules = giftRow.locator("xpath=..");
      const giftSwitch = giftRow.getByRole("switch", {
        name: copy.admin_tariffs_referral_gift_activation_enabled,
        exact: true,
      });
      const reset = giftRow.getByRole("button", { name: copy.admin_settings_undo, exact: true });
      const saving = page.getByRole("button", { name: copy.admin_saving, exact: true });
      const save = page.locator("header").getByRole("button", {
        name: copy.admin_save,
        exact: true,
      });

      await expect(giftSwitch).toBeVisible();
      await expect(giftSwitch).toBeChecked();
      await expect(giftRow.locator("small")).toHaveText(
        copy.admin_tariffs_referral_gift_activation_enabled_hint
      );
      await expect(
        content.getByRole("switch", {
          name: copy.admin_tariffs_referral_one_bonus_per_referee,
          exact: true,
        })
      ).toBeVisible();

      await giftSwitch.click();
      await expect(giftSwitch).not.toBeChecked();
      await expect(save).toBeEnabled();
      await reset.click();
      await expect(giftSwitch).toBeChecked();
      await expect(reset).toHaveCount(0);
      await expectNothingToSave(page);

      await giftSwitch.focus();
      await page.keyboard.press("Space");
      await expect(giftSwitch).not.toBeChecked();
      await save.click();
      await expect(saving).toHaveCount(0);
      await expectNothingToSave(page);
      await expect(content).toBeVisible();
      await trigger.click();
      await expect(content).toHaveCount(0);
      await page.locator('[data-settings-tab="referral"]').click();
      await expect(giftSwitch).not.toBeChecked();
      await expect(reset).toHaveCount(0);

      await giftSwitch.click();
      await expect(giftSwitch).toBeChecked();
      await reset.click();
      await expect(giftSwitch).not.toBeChecked();
      await expectNothingToSave(page);

      const bounds = await giftSwitch.boundingBox();
      expect(bounds).not.toBeNull();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
      expect(
        await rules.evaluate((element) => element.scrollWidth - element.clientWidth)
      ).toBeLessThanOrEqual(2);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      ).toBeLessThanOrEqual(2);
      await rules.screenshot({
        path: testInfo.outputPath(`gift-referral-${width}-${language}.png`),
      });

      await giftSwitch.click();
      await save.click();
      await expect(saving).toHaveCount(0);
      await expectNothingToSave(page);
      await expect(content).toBeVisible();
      await trigger.click();
      await expect(content).toHaveCount(0);
      await page.locator('[data-settings-tab="referral"]').click();
      await expect(giftSwitch).toBeChecked();
      expect(errors).toEqual([]);
    });
  }
}

for (const width of [1280, 390]) {
  for (const language of ["ru", "en"] as const) {
    test(`welcome bonus trial switch can be saved and reset at ${width}px in ${language}`, async ({
      page,
    }, testInfo) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((lang) => {
        localStorage.setItem("rw_minishop_demo_language", lang);
      }, language);
      await page.goto("/demo/runtime/admin/settings/referral?theme_preview=dark");

      const copy = locales[language];
      const content = page.locator('[data-settings-program="referral"]');
      const trigger = page.locator('[data-settings-tab="partner"]');
      const trialRow = content.locator(".admin-setting").filter({
        has: page.getByText("REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL", { exact: true }),
      });
      const welcome = trialRow.locator("xpath=..");
      const trialSwitch = trialRow.getByRole("switch", {
        name: copy.admin_settings_field_referral_welcome_bonus_adds_to_trial_label,
        exact: true,
      });
      const reset = trialRow.getByRole("button", { name: copy.admin_settings_undo, exact: true });
      const saving = page.getByRole("button", { name: copy.admin_saving, exact: true });
      const save = page.locator("header").getByRole("button", {
        name: copy.admin_save,
        exact: true,
      });

      await expect(trialSwitch).toBeVisible();
      await expect(trialSwitch).not.toBeChecked();
      await expect(trialRow.locator("small")).toHaveText(
        copy.admin_settings_field_referral_welcome_bonus_adds_to_trial_description
      );
      await expect(
        welcome.locator(".admin-setting").filter({
          has: page.getByText("REFERRAL_WELCOME_BONUS_DAYS", { exact: true }),
        })
      ).toBeVisible();

      await trialSwitch.click();
      await expect(trialSwitch).toBeChecked();
      await expect(save).toBeEnabled();
      await reset.click();
      await expect(trialSwitch).not.toBeChecked();
      await expect(reset).toHaveCount(0);
      await expectNothingToSave(page);

      await trialSwitch.focus();
      await page.keyboard.press("Space");
      await expect(trialSwitch).toBeChecked();
      await save.click();
      await expect(saving).toHaveCount(0);
      await expectNothingToSave(page);
      await expect(content).toBeVisible();
      await trigger.click();
      await expect(content).toHaveCount(0);
      await page.locator('[data-settings-tab="referral"]').click();
      await expect(trialSwitch).toBeChecked();
      await expect(reset).toHaveCount(0);

      const bounds = await trialSwitch.boundingBox();
      expect(bounds).not.toBeNull();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
      expect(
        await welcome.evaluate((element) => element.scrollWidth - element.clientWidth)
      ).toBeLessThanOrEqual(2);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      ).toBeLessThanOrEqual(2);
      await welcome.screenshot({
        path: testInfo.outputPath(`welcome-trial-${width}-${language}.png`),
      });
      expect(errors).toEqual([]);
    });
  }
}

for (const width of [1280, 390]) {
  for (const language of ["ru", "en"] as const) {
    test(`settings search finds every referral setting by name and visible label at ${width}px in ${language}`, async ({
      page,
    }, testInfo) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((lang) => {
        localStorage.setItem("rw_minishop_demo_language", lang);
      }, language);
      await page.goto("/demo/runtime/admin/settings/referral?theme_preview=dark");

      const copy = locales[language];
      const search = page.getByRole("searchbox", {
        name: copy.admin_settings_search_aria,
        exact: true,
      });
      const content = page.locator('[data-settings-program="referral"]');
      const trigger = page.locator('[data-settings-tab="partner"]');
      const labels = new Map<string, string>();
      for (const key of REFERRAL_SETTING_KEYS) {
        const row = content.locator(".admin-setting").filter({
          has: page.getByText(key, { exact: true }),
        });
        labels.set(key, await row.locator("strong").first().innerText());
      }
      await trigger.click();
      await expect(content).toHaveCount(0);

      for (const key of REFERRAL_SETTING_KEYS) {
        const label = labels.get(key)!;
        const result = page.getByRole("option").filter({
          has: page.getByText(key, { exact: true }),
        });
        for (const query of [key, label]) {
          // On a phone the search stands over the list of screens.
          if (width < 760)
            await page.getByRole("button", { name: copy.admin_settings_all_screens }).click();
          await search.fill(query);
          await expect(result).toHaveCount(1);
          await expect(result.locator("strong")).toHaveText(label);
          if (query === label && key === "REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL") {
            await page.locator("#admin-settings-search-results").screenshot({
              path: testInfo.outputPath(`settings-search-${width}-${language}.png`),
            });
          }
          if (query === key) await search.press("Enter");
          else await result.click();

          const row = content.locator(".admin-setting").filter({
            has: page.getByText(key, { exact: true }),
          });
          await expect(row).toHaveClass(/is-search-highlighted/);
          await expect(row).toBeInViewport();
          if (query === label && key === "REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL") {
            await row.screenshot({
              path: testInfo.outputPath(`settings-search-hit-${width}-${language}.png`),
            });
          }
          await trigger.click();
          await expect(content).toHaveCount(0);
        }
      }
      expect(errors).toEqual([]);
    });
  }
}
