import { expect, test, type Page } from "@playwright/test";

import { mediaUploaded, mediaWindow } from "./checkoutEditor";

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

    const caption = editor.getByRole("textbox", { name: "Надпись в кабинете" });
    await caption.fill("Быстрый платёж");
    await editor.getByText("English", { exact: true }).click();
    await caption.fill("Pay by QR");
    if (width < 900) await page.locator("[data-open-preview]").click();
    const preview = page.locator('[data-settings-preview="payments"]:visible');
    await expect(preview.locator(".sp-method.is-selected")).toHaveText("Pay by QR");
    if (width < 900) await page.keyboard.press("Escape");
    await editor.getByText("Русский", { exact: true }).click();
    if (width < 900) await page.locator("[data-open-preview]").click();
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

for (const width of [390, 320])
  test(`a phone at ${width}px keeps every control in words and in sight`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto(url());
    // Over the list: the search, the problems and the variables, each by its name.
    await expect(page.locator("[data-settings-problems]")).toHaveText(/^Проблемы: \d+$/);
    await expect(page.locator("[data-settings-keys]")).toHaveText("Переменные .env");
    await expect(headerSave(page)).toHaveCount(0);

    await page.locator('.settings-rail [data-step="general"]').click();
    // A screen keeps the search; the rest of the bar is over the list.
    await expect(page.locator("[data-settings-problems]")).toBeHidden();
    await expect(page.locator("[data-settings-keys]")).toBeHidden();
    await page.locator(".admin-settings-search input").fill("SMTP_HOST");
    await page.locator(".admin-settings-search-results button").first().click();
    await expect(page.locator(row("SMTP_HOST"))).toBeFocused();
    await page.goBack();
    const header = page.locator(".admin-header");
    const height = (await header.boundingBox())!.height;
    await page.locator(`${row("WEBAPP_TITLE")} input`).fill("Новый магазин");
    await expect(page.locator("[data-settings-changes]")).toHaveText("Изменено: 1");
    await expect(headerSave(page)).toBeInViewport({ ratio: 1 });
    const save = (await headerSave(page).boundingBox())!;
    const changes = (await page.locator("[data-settings-changes]").boundingBox())!;
    expect(changes.height).toBe(save.height);
    expect(changes.y).toBe(save.y);
    expect((await header.boundingBox())!.height).toBe(height);
    await page.locator("[data-settings-changes]").click();
    const box = (await page.locator(".settings-popover").boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(8);
    expect(box.x + box.width).toBeLessThanOrEqual(width - 8);
    await page.keyboard.press("Escape");
    await headerSave(page).click();
    await expect(page.locator(".admin-header-save.is-idle")).toBeHidden();
    await expect(page.getByRole("heading", { name: "Настройки", exact: true })).toBeVisible();

    await page.goto(url("/payments"));
    const tabs = page.locator(".settings-tab");
    await expect(tabs).toHaveCount(4);
    for (const tab of await tabs.all()) await expect(tab).toBeInViewport({ ratio: 1 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    ).toBeLessThanOrEqual(0);
  });

for (const width of [1440, 390])
  test(`payment buttons are named right in their order at ${width}px`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url("/payments/order"));
    const order = page.locator(".payment-method-order");
    const rowOf = order.locator(".payment-method-order-row").filter({ hasText: "platega_sbp" });
    const changes = page.locator("[data-settings-changes]");
    const field = rowOf.getByRole("textbox");
    await expect(field).not.toHaveValue("");
    const before = await field.inputValue();
    const height = (await rowOf.boundingBox())!.height;

    // Every row is known by the logo of its payment system.
    const marks = order.locator(".payment-mark");
    await expect(marks.locator("img")).toHaveCount(await marks.count());
    await expect(rowOf.locator(".payment-mark img")).toHaveJSProperty("complete", true);
    expect(
      await rowOf.locator("img").evaluate((node) => (node as HTMLImageElement).naturalWidth)
    ).toBeGreaterThan(0);

    await field.fill("Быстрый платёж");
    await expect(changes).toHaveText("Изменено: 1");
    expect((await rowOf.boundingBox())!.height).toBe(height);
    if (width > 900)
      await expect(page.locator('[data-settings-preview="payments"] .sp-method')).toContainText([
        "Быстрый платёж",
      ]);
    // Telegram repeats the cabinet until it has a text of its own.
    await order.getByRole("button", { name: "Telegram", exact: true }).click();
    await expect(field).toHaveValue("Быстрый платёж");
    await field.fill("СБП в один тап");
    await expect(changes).toHaveText("Изменено: 2");
    await order.getByRole("button", { name: "Кабинет", exact: true }).click();
    await expect(field).toHaveValue("Быстрый платёж");
    // The former text typed again, or an emptied field, is no change.
    await field.fill(before);
    await expect(changes).toHaveText("Изменено: 1");
    await field.fill("");
    await expect(field).toHaveValue("");
    await field.blur();
    await expect(field).toHaveValue(before);
    await expect(changes).toHaveText("Изменено: 1");

    await rowOf.getByRole("button", { name: /Значок, эмодзи и доступ/ }).click();
    const editor = page.locator('[data-provider-editor="Platega"]');
    await expect(editor).toHaveAttribute("data-step", "sbp");
    await expect(editor.getByRole("textbox", { name: "Надпись в Telegram" })).toHaveValue(
      "СБП в один тап"
    );
    expect(errors).toEqual([]);
  });

test("the language and the currency are chosen, a currency of one's own is typed", async ({
  page,
}) => {
  await page.goto(url("/general"));
  const language = page.locator(row("DEFAULT_LANGUAGE")).getByRole("combobox");
  await language.click();
  await page.getByRole("option", { name: "English" }).click();
  await expect(language).toHaveText("English");
  const currency = page.locator(row("DEFAULT_CURRENCY_SYMBOL")).getByRole("combobox");
  await currency.click();
  // The whole list opens beside the chosen one; typing narrows it.
  await expect(page.getByRole("option")).toHaveCount(15);
  await currency.fill("евро");
  await page.getByRole("option", { name: "EUR · евро" }).click();
  await expect(currency).toHaveValue("EUR");
  await currency.fill("TON");
  await expect(page.locator(".admin-combobox-status")).toHaveText(
    "Такого кода нет в списке. Сохранится введённый."
  );
  await page.keyboard.press("Tab");
  await expect(currency).toHaveValue("TON");
  await expect(page.locator("[data-settings-changes]")).toHaveText("Изменено: 2");
  await headerSave(page).click();
  await expect(page.locator("[data-settings-changes]")).toHaveCount(0);
  await expect(currency).toHaveValue("TON");
});

test("every change is undone at once, the look of the bot's menu too", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/menu-buttons"));
  const blue = page.getByRole("button", { name: "Синий", exact: true });
  await blue.click();
  await expect(blue).toHaveAttribute("aria-pressed", "true");
  const changes = page.locator("[data-settings-changes]");
  await expect(changes).toHaveText("Изменено: 1");
  await changes.click();
  // One change has its own way back.
  await expect(page.locator("[data-undo-all]")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.locator('.settings-rail [data-step="general"]').click();
  await page.locator(`${row("WEBAPP_TITLE")} input`).fill("Новый магазин");
  await expect(changes).toHaveText("Изменено: 2");
  await changes.click();
  await page.locator("[data-undo-all]").click();
  await expect(changes).toHaveCount(0);
  await expect(page.locator(`${row("WEBAPP_TITLE")} input`)).toHaveValue("/minishop");
  await page.locator('.settings-rail [data-step="menu-buttons"]').click();
  await expect(blue).toHaveAttribute("aria-pressed", "false");
});

for (const width of [1440, 390])
  test(`the translations keep one Save and a list of changes at ${width}px`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/demo/runtime/admin/translations?theme_preview=dark");
    const search = page.locator(".admin-translations-search input");
    await search.fill("wa_nav_home");
    const locales = page.locator('[data-admin-translation-locale^="wa_nav_home:"]');
    await page.locator("[data-admin-translation-group]").first().click();
    for (const [index, text] of ["Старт", "Start"].entries()) {
      await locales.nth(index).click();
      await page.locator(".admin-translation-textarea").nth(index).fill(text);
    }
    const changes = page.locator("[data-settings-changes]");
    await expect(changes).toHaveText("Изменено: 2");
    await expect(page.getByRole("button", { name: "Сохранить", exact: true })).toHaveCount(1);
    const save = (await headerSave(page).boundingBox())!;
    expect((await changes.boundingBox())!.height).toBe(save.height);

    // The list leads to a text wherever it is hidden.
    await search.fill("wa_nav_devices");
    await expect(locales).toHaveCount(0);
    await changes.click();
    await page
      .locator(".settings-popover")
      .getByRole("button", { name: /Start$/ })
      .click();
    await expect(page.locator('[data-admin-translation-locale="wa_nav_home:en"]')).toBeFocused();
    await changes.click();
    await page.locator("[data-undo-all]").click();
    await expect(changes).toHaveCount(0);
    await expect(headerSave(page)).toHaveCount(width > 560 ? 1 : 0);
    expect(errors).toEqual([]);
  });

test("a screen that needs attention says why and leads to the setting", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/email"));
  await expect(page.locator('.settings-rail [data-step="email"] small')).toHaveClass(/is-warning/);
  await expect(page.locator('.settings-rail [data-step="payments"] small')).toHaveClass(/is-error/);
  const notice = page.locator("[data-settings-screen-problems]");
  await expect(notice).toContainText("SMTP");
  await notice.getByRole("button", { name: "К настройке" }).click();
  await expect(page.locator(row("SMTP_HOST"))).toBeFocused();
  await page.locator('.settings-rail [data-step="support"]').click();
  await expect(notice).toHaveCount(0);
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

for (const width of [1440, 390])
  test(`a payment button takes its picture from the media library at ${width}px`, async ({
    page,
  }) => {
    const errors = watchErrors(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url("/payments/platega/sbp"));
    const editor = page.locator('[data-provider-editor="Platega"]');
    const icon = editor.locator(row("PAYMENT_PLATEGA_SBP_WEBAPP_ICON"));
    const trigger = icon.locator(".admin-icon-picker-trigger");
    const picker = page.locator(".admin-icon-picker-dialog");

    // The set of icons and its search stay as they were.
    await trigger.click();
    await picker.getByPlaceholder("Поиск").fill("walletc");
    await expect(picker.locator(".admin-icon-picker-option")).toHaveText(["WalletCards"]);
    await picker.locator(".admin-icon-picker-option").click();
    await expect(trigger).toHaveText("WalletCards");

    // A picture of one's own is chosen in the library, whose window stands over this one.
    await trigger.click();
    await expect(picker.locator(".admin-icon-picker-option").first()).not.toHaveText("WalletCards");
    await picker.locator("[data-payment-icon-library]").click();
    const library = mediaWindow(page);
    await expect(library).toContainText("Значок кнопки «");
    await library.locator('[data-media-tab="figures"]').click();
    await expect(library.locator("[data-media-off]")).toBeVisible();
    await library.locator('[data-media-tab="uploaded"]').click();
    await library.locator('input[type="file"]').setInputFiles({
      name: "mark.svg",
      mimeType: "image/svg+xml",
      buffer: Buffer.from(
        '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" rx="9" fill="#e0a"/></svg>'
      ),
    });
    await expect(mediaUploaded(page)).toHaveAttribute("aria-pressed", "true");
    await library.locator("[data-media-choose]").click();
    await expect(library).toHaveCount(0);
    await expect(picker).toHaveCount(0);
    await expect(trigger).toHaveText("Своё изображение");
    await expect(trigger.locator("img")).toBeVisible();
    if (width < 900) await page.locator("[data-open-preview]").click();
    const preview = page.locator('[data-settings-preview="payments"]:visible');
    await expect(preview.locator(".sp-method.is-selected img")).toBeVisible();
    if (width < 900) await page.keyboard.press("Escape");

    // Saved, it is held: the library names the button and does not delete the picture.
    const frame = page.locator(".cb-editor-dialog");
    await frame.getByRole("button", { name: /^Сохранить/ }).click();
    await expect(frame.locator("[data-settings-changes]")).toHaveCount(0);
    await trigger.click();
    await picker.locator("[data-payment-icon-library]").click();
    await expect(library.locator("[data-media-info]")).toContainText("Кнопка оплаты");
    await library.getByRole("button", { name: "Удалить…" }).click();
    const ask = page.locator(".cb-picture-delete");
    await expect(ask.locator("[data-delete-blocked]")).toBeVisible();
    await expect(ask.getByRole("button", { name: "Удалить", exact: true })).toBeDisabled();
    expect(errors).toEqual([]);
  });

test("a picture deleted from the library leaves an unsaved choice", async ({ page }) => {
  await page.goto(url("/payments/platega/sbp"));
  const trigger = page.locator(
    `${row("PAYMENT_PLATEGA_SBP_WEBAPP_ICON")} .admin-icon-picker-trigger`
  );
  const before = await trigger.innerText();
  const library = mediaWindow(page);
  const openLibrary = async () => {
    await trigger.click();
    await page.locator("[data-payment-icon-library]").click();
  };
  await openLibrary();
  await library.locator('input[type="file"]').setInputFiles({
    name: "mark.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>'),
  });
  await expect(mediaUploaded(page)).toHaveAttribute("aria-pressed", "true");
  await library.locator("[data-media-choose]").click();
  await expect(trigger).toHaveText("Своё изображение");
  await openLibrary();
  await library.getByRole("button", { name: "Удалить…" }).click();
  await page
    .locator(".cb-picture-delete")
    .getByRole("button", { name: "Удалить", exact: true })
    .click();
  await expect(mediaUploaded(page)).toHaveCount(0);
  await expect(trigger).toHaveText(before);
});
