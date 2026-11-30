import { expect, test } from "@playwright/test";

for (const width of [390, 1440]) {
  test(`audience criteria and their members share the same view at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/audiences?theme_preview=dark");
    const create = page.locator('.admin-header-actions [data-admin-action="create-audiences"]');
    await create.focus();
    await page.keyboard.press("Enter");
    const detail = page.locator("section[aria-labelledby=audience-editor-title]");
    await expect(create).toHaveCount(0);
    await detail.getByRole("combobox", { name: "Приложение", exact: true }).click();
    await page.getByRole("option", { name: "Happ", exact: true }).click();
    const table = detail.getByRole("table", { name: "Участники" });
    await expect(table.getByText(/Happ/i).first()).toBeVisible();
    await expect(table.locator('td[data-label="Статус"]').first()).toBeVisible();
    await detail.getByRole("button", { name: "К списку аудиторий" }).click();
    await expect(create).toBeFocused();
    await page
      .locator(".aud-row")
      .filter({ hasText: "Все активные" })
      .getByRole("button", { name: "Участники" })
      .click();
    await expect(detail.getByRole("textbox")).toBeDisabled();
    await expect(detail.getByRole("button", { name: "Сохранить" })).toHaveCount(0);
    await expect(table.getByText(/Оплат:/).first()).toBeVisible();
    await detail.getByRole("button", { name: "К списку аудиторий" }).click();
    const deviceGroup = page
      .locator(".aud-row")
      .filter({ has: page.getByText("Android", { exact: true }) });
    await deviceGroup.getByRole("button", { name: "Участники" }).click();
    await expect(detail.getByRole("textbox", { name: "Операционная система" })).toHaveValue(
      "Android"
    );
    await expect(table.getByText(/Android/).first()).toBeVisible();
  });
}
