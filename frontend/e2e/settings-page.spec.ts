import { expect, test, type Page } from "@playwright/test";

// The Settings page: screens with their state, one list of changes over all of them, a payment
// system in its own editor and the preview on both devices.

const url = (path = "") => `/demo/runtime/admin/settings${path}?theme_preview=dark`;
const row = (key: string) => `[data-settings-anchor="settings-field:${key}"]`;
const headerSave = (page: Page) =>
  page.locator("header").getByRole("button", { name: "Сохранить", exact: true });

function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
}

test("changes of several screens gather in one list and save together", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/general"));
  await page.locator(`${row("WEBAPP_TITLE")} input`).fill("Новый магазин");
  await page.locator('.settings-rail [data-step="support"]').click();
  await expect(page).toHaveURL(/\/admin\/settings\/support/);
  await page.locator(`${row("SUPPORT_TICKETS_ENABLED")} [role="switch"]`).click();

  const changes = page.locator("[data-settings-changes]");
  await expect(changes).toHaveText("Изменено: 2");
  await expect(page.locator('.settings-rail [data-step="support"] small')).toHaveClass(
    /is-changed/
  );
  await changes.click();
  await page
    .locator(".settings-popover")
    .getByRole("button", { name: /^Название магазина/ })
    .click();
  const title = page.locator(row("WEBAPP_TITLE"));
  await expect(title).toBeFocused();
  await title.locator('[data-setting-back="undo"]').click();
  await expect(title.locator("input")).toHaveValue("/minishop");
  await expect(changes).toHaveText("Изменено: 1");
  await headerSave(page).click();
  await expect(changes).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a value of the panel goes back to .env", async ({ page }) => {
  await page.goto(url("/general"));
  const title = page.locator(row("WEBAPP_TITLE"));
  await expect(title.locator("code")).toHaveCount(0);
  await page.locator("[data-settings-keys]").click();
  await expect(title.locator("code")).toHaveText("WEBAPP_TITLE");
  await title.locator('[data-setting-back="env"]').click();
  await headerSave(page).click();
  await expect(title.locator("[data-setting-back]")).toHaveCount(0);
  await page.reload();
  await expect(title.locator("code")).toBeVisible();
});

for (const [from, to] of [
  ["/system/server_status", "server-status"],
  ["/general/api-tokens", "api_tokens"],
  ["/email/email_security", "brute-force"],
  ["/devices", "limits"],
] as const)
  test(`the former address ${from} leads to its settings`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(url(from));
    await expect(page.locator(`[data-settings-block="${to}"]`)).toBeInViewport();
  });

for (const width of [1440, 390])
  test(`a payment system is set up button by button at ${width}px`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url("/payments/platega/sbp"));
    const editor = page.locator('[data-provider-editor="Platega"]');
    await expect(editor).toHaveAttribute("data-step", "sbp");
    const audience = editor.getByRole("combobox", { name: "Кто видит" });
    await audience.click();
    await page.getByRole("option", { name: "Только администраторы" }).click();
    // On the server these are two switches, of which one may be on.
    await page.locator(".cb-editor-dialog [data-settings-changes]").click();
    const changed = page.locator(".settings-popover li");
    await expect(changed).toHaveCount(2);
    // The list stands over the editor: a press reaches it.
    await changed.first().getByRole("button").first().click({ trial: true });
    await page.keyboard.press("Escape");
    await expect(editor).toBeVisible();
    await expect(editor.locator('.cb-rail-item[data-step="sbp"] small')).toHaveText("Для админов");
    await audience.click();
    await page.getByRole("option", { name: "Все клиенты" }).click();

    await editor.getByRole("textbox", { name: "Надпись в кабинете" }).fill("Быстрый платёж");
    if (width < 900) await page.locator("[data-open-preview]").click();
    const preview = page.locator('[data-settings-preview="payments"]:visible');
    await expect(preview.locator(".sp-method.is-selected")).toHaveText("Быстрый платёж");
    await preview.getByRole("button", { name: "Компьютер" }).click();
    await expect(preview).toHaveAttribute("data-device", "desktop");
    await expect(preview.locator(".sp-method.is-selected")).toBeInViewport();
    expect(errors).toEqual([]);
  });

test("the preview opens over the page and closes back", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/bot"));
  const aside = page.locator(".settings-aside");
  await aside.getByRole("button", { name: "Компьютер" }).click();
  await expect(page.locator(".settings-page")).toHaveClass(/is-wide/);
  await aside.locator("[data-preview-large]").click();
  const over = page.locator(".cb-preview-over");
  await expect(over.locator('[data-settings-preview="bot"]')).toHaveAttribute(
    "data-device",
    "desktop"
  );
  await page.keyboard.press("Escape");
  await expect(over).toHaveCount(0);
  await expect(aside).toBeVisible();
});

test("a phone shows the list of screens and opens one in its place", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url());
  const rail = page.locator(".settings-rail");
  await expect(rail).toBeVisible();
  await expect(page.locator(".settings-main")).toBeHidden();
  await rail.locator('[data-step="email"]').click();
  await expect(rail).toBeHidden();
  await expect(page.getByRole("heading", { name: "Почта" })).toBeVisible();
  await page.getByRole("button", { name: "Все разделы" }).click();
  await expect(rail).toBeVisible();
  await expect(page).toHaveURL(/\/admin\/settings(\?|$)/);
});

test("a problem leads to where it is put right", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url());
  await page.locator("[data-settings-problems]").click();
  await page.locator(".settings-popover").getByRole("button", { name: /Wata/ }).click();
  await expect(page.locator('[data-provider-editor="Wata"]')).toBeVisible();
});

test("time is typed in the unit the owner chooses", async ({ page }) => {
  await page.goto(url("/protection"));
  const field = page.locator(row("BRUTE_FORCE_LOCK_SECONDS"));
  await field.locator("input").fill("90");
  await field.getByRole("combobox").click();
  await page.getByRole("option", { name: "мин", exact: true }).click();
  await expect(field.locator("input")).toHaveValue("90");
  const saved = page.waitForFunction(
    () => !document.querySelector("[data-settings-changes]"),
    undefined
  );
  await headerSave(page).click();
  await saved;
  // Another screen and back: 5400 seconds read as 90 minutes, not as an hour and a half.
  await page.locator('.settings-rail [data-step="email"]').click();
  await expect(field).toHaveCount(0);
  await page.locator('.settings-rail [data-step="protection"]').click();
  await expect(field.locator("input")).toHaveValue("90");
  await expect(field.getByRole("combobox")).toContainText("мин");
});
