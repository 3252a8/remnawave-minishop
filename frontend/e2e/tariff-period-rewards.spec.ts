import { expect, test } from "@playwright/test";

test("period rewards apply to one period and cancel restores the price editor", async ({
  page,
}) => {
  await page.goto("/demo/runtime/admin/tariffs?theme_preview=light&lang=ru");
  const editorButton = page.locator('[data-admin-action="open-tariff-editor"]').first();
  await editorButton.click();
  const editor = page.getByRole("dialog").first();
  await editor.getByRole("tab", { name: "Цены", exact: true }).click();
  const actions = editor.locator(".period-reward-action");
  const summaries = editor.locator(".period-reward-strip");
  const adjacent = await summaries.nth(1).innerText();
  await actions.first().click();
  const dialog = page.getByRole("dialog", { name: /^Награды за / });
  const regular = dialog
    .getByRole("group", { name: "Обычный трафик, ГБ" })
    .getByRole("spinbutton", { name: "Пригласившему" });
  const premium = dialog
    .getByRole("group", { name: "Премиум-трафик, ГБ" })
    .getByRole("spinbutton", { name: "Приглашённому" });
  const days = dialog
    .getByRole("group", { name: "Дни", exact: true })
    .getByRole("spinbutton", { name: "Пригласившему" });
  const balance = dialog.getByRole("group", { name: "Баланс, ₽", exact: true });
  const initial = await days.inputValue();
  await days.fill("77");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await actions.first().click();
  await expect(days).toHaveValue(initial);
  await days.fill("9");
  await balance.getByRole("spinbutton", { name: "Пригласившему" }).fill("12.99");
  await regular.fill("3.125");
  await premium.fill("1.5");
  await balance.getByRole("spinbutton", { name: "Приглашённому" }).fill("25.10");
  await dialog.getByRole("button", { name: "Применить к периоду" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(
    editor.locator(".period-reward-strip").first().getByText("Баланс", { exact: true })
  ).toBeVisible();
  const badges = summaries.first().locator(".admin-badge");
  // Admins type major units like tariff prices; the summary keeps .00 like other admin money.
  await expect(badges.filter({ hasText: "Баланс" })).toContainText("12.99 / 25.10 ₽");
  await expect(badges.filter({ hasText: "Обычный трафик" })).toContainText("3.125 / 0 ГБ");
  await expect(badges.filter({ hasText: "Премиум-трафик" })).toContainText("0 / 1.5 ГБ");
  for (const width of [320, 390, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    const height = (await actions.first().boundingBox())!.height;
    for (const badge of await badges.all()) {
      const rect = (await badge.boundingBox())!;
      expect(rect.height).toBe(height);
      expect(rect.x + rect.width).toBeLessThanOrEqual(width);
    }
  }
  await expect(summaries.nth(1)).toHaveText(adjacent);
  await editor.locator(".admin-dialog-actions").getByRole("button").last().click();
  await expect(editor).toHaveCount(0);
  await editorButton.click();
  await editor.getByRole("tab", { name: "Цены", exact: true }).click();
  await actions.first().click();
  for (const width of [320, 390, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    const pair = dialog.getByRole("group", { name: "Обычный трафик, ГБ" }).getByRole("spinbutton");
    const geometry = await pair.evaluateAll((fields) =>
      fields.map((field) => {
        const rect = field.getBoundingClientRect();
        return { top: rect.top, left: rect.left, right: rect.right };
      })
    );
    expect(geometry).toHaveLength(2);
    expect(Math.abs(geometry[0].top - geometry[1].top)).toBeLessThan(2);
    expect(geometry[0].right).toBeLessThanOrEqual(geometry[1].left);
    expect(geometry[1].right).toBeLessThanOrEqual(width);
  }
  await expect(days).toHaveValue("9");
  await expect(balance.getByRole("spinbutton", { name: "Пригласившему" })).toHaveValue("12.99");
  await expect(balance.getByRole("spinbutton", { name: "Приглашённому" })).toHaveValue("25.1");
  await expect(regular).toHaveValue("3.125");
  await expect(premium).toHaveValue("1.5");
});

test("the referral storefront shows the friend's balance only for eligible periods", async ({
  page,
}) => {
  await page.addInitScript(() => {
    sessionStorage.setItem(
      "minishop-demo-settings-changes",
      JSON.stringify([["USER_BALANCE_ENABLED", { value: true, deleted: false }]])
    );
  });
  await page.goto("/demo/runtime/invite?theme_preview=dark&lang=ru");
  await page.locator(".referral-bonus-summary").click();
  const grouped = page.locator(".referral-tariff-dropdown").first();
  const summary = grouped.locator("summary");
  if (!(await grouped.evaluate((el) => (el as HTMLDetailsElement).open))) await summary.click();
  const terms = grouped.locator(".referral-bonus-row");
  const friendCash = /Другу: [^А-Яа-я]*на баланс/;
  await expect(terms.first()).toContainText(friendCash);
  await expect(terms.first()).toContainText(/Другу: 25(?:[,.]00)?\s₽ на баланс/);
  await expect(terms.nth(1)).not.toContainText(friendCash);
});
