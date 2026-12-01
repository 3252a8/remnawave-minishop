import { expect, test } from "@playwright/test";

for (const width of [390, 1440]) {
  test(`audience criteria and their members share the same view at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/audiences?theme_preview=dark");
    const create = page.locator('.admin-header-actions [data-admin-action="create-audiences"]');
    const builtIn = page.getByRole("table", { name: "Автоматические" });
    await expect(builtIn.getByRole("row").filter({ hasText: "Все активные" })).toBeVisible();
    await create.focus();
    await page.keyboard.press("Enter");
    const detail = page.locator("section[aria-labelledby=audience-editor-title]");
    await expect(create).toHaveCount(0);
    await detail.getByRole("combobox", { name: "Приложение", exact: true }).click();
    await page.getByRole("option", { name: "Happ", exact: true }).click();
    // Phones show a two-line card list instead of the table.
    const phone = width <= 720;
    const table = phone
      ? detail.getByRole("list", { name: "Участники" })
      : detail.getByRole("table", { name: "Участники" });
    await expect(table.getByText(/Happ/i).first()).toBeVisible();
    if (phone) {
      await expect(detail.getByRole("table", { name: "Участники" })).toBeHidden();
      await expect(detail.getByRole("combobox", { name: "Сортировка" })).toBeVisible();
    } else {
      await expect(table.locator('td[data-label="Статус"]').first()).toBeVisible();
    }
    await detail.getByRole("button", { name: "К списку аудиторий" }).click();
    await expect(create).toBeFocused();
    await builtIn
      .getByRole("row")
      .filter({ hasText: "Все активные" })
      .getByRole("button", { name: "Участники" })
      .click();
    await expect(detail.getByRole("definition").first()).toHaveText("Не забанены");
    await expect(detail.getByRole("textbox")).toHaveCount(0);
    await expect(detail.getByRole("button", { name: "Сохранить" })).toHaveCount(0);
    await expect(
      phone ? table.getByText("Платежи").first() : table.locator('td[data-label="Платежи"]').first()
    ).toBeVisible();
    if (!phone) {
      // The order covers the whole audience, so it lives in the request, not in the page.
      const userHeader = table.locator("th").filter({ hasText: "Пользователь" });
      await userHeader.getByRole("button").click();
      await expect(userHeader).toHaveAttribute("aria-sort", "ascending");
      await expect(detail.locator(".admin-pagination-pages")).toBeVisible();
    }
    await detail.getByRole("button", { name: "К списку аудиторий" }).click();
    const deviceGroup = builtIn
      .getByRole("row")
      .filter({ has: page.getByText("Android", { exact: true }) });
    await deviceGroup.getByRole("button", { name: "Участники" }).click();
    await expect(detail.getByRole("definition").filter({ hasText: "Android" })).toBeVisible();
    await expect(table.getByText(/Android/).first()).toBeVisible();
  });
}
