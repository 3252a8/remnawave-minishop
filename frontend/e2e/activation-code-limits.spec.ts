import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`paid activation limits survive create and edit at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/demo/runtime/admin/promos");
    await page.locator('[data-admin-action="create-code"]').click();
    const create = page.locator(".admin-promo-create-dialog");
    const selector = page.getByRole("combobox", { name: "Применений на человека" });
    const count = page.getByRole("spinbutton", { name: "Лимит на человека" });
    const submit = create.getByRole("button", { name: "Создать", exact: true });
    await create.getByPlaceholder("AUTO", { exact: true }).fill(`LIMIT_${width}`);
    await create.getByRole("spinbutton", { name: "Макс. активаций" }).fill("100");
    await expect(selector).toHaveCount(0);
    const discount = create.getByRole("checkbox", { name: "Скидка", exact: true });
    await discount.click();
    await expect(selector).toContainText("Одно применение");
    await selector.click();
    await page.getByRole("option", { name: "Задать лимит" }).click();
    await count.fill("1");
    await expect(submit).toBeDisabled();
    await count.fill("3");
    await expect(submit).toBeEnabled();
    await discount.click();
    await expect(selector).toHaveCount(0);
    await discount.click();
    await expect(selector).toContainText("Одно применение");
    await selector.click();
    await page.getByRole("option", { name: "Без ограничения", exact: true }).click();
    await submit.click();
    await expect(create).toBeHidden();

    const open = page.locator('[data-admin-action="open-code-settings"]').first();
    const edit = page.locator(".admin-promo-edit-dialog");
    await open.click();
    await expect(selector).toContainText("Без ограничения");
    await selector.click();
    await page.getByRole("option", { name: "Задать лимит" }).click();
    await count.fill("3");
    await edit.getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(edit).toBeHidden();
    await open.click();
    await expect(count).toHaveValue("3");
  });
}
