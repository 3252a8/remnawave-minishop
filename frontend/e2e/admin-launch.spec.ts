import { expect, test } from "@playwright/test";

import { expectNothingToSave } from "./settingsSave";

test("the root opens admin by default and the setting can restore the user account start", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem("rw_minishop_demo_language", "ru"));
  await page.goto("/demo/runtime");
  await expect(page).toHaveURL(/\/demo\/runtime\/admin\/stats$/);

  await page.locator(".admin-mobile-toggle").click();
  await page.getByRole("button", { name: "Кабинет пользователя", exact: true }).click();
  await expect(page).toHaveURL(/\/demo\/runtime\/settings$/);
  await page.reload();
  await expect(page).toHaveURL(/\/demo\/runtime\/settings$/);

  await page.goto("/demo/runtime/admin/settings/general");
  const setting = page.getByRole("switch", { name: "Администратору сразу открывать админку" });
  await expect(setting).toBeChecked();
  await setting.click();
  const save = page.locator("header").getByRole("button", { name: "Сохранить", exact: true });
  await save.click();
  await expectNothingToSave(page);

  await page.goto("/demo/runtime");
  await expect(page).toHaveURL(/\/demo\/runtime\/home$/);
  await page.goto("/demo/runtime/admin/stats");
  await expect(page.locator('[data-admin-active-section="stats"]')).toBeVisible();
});
