import { expect, test, type Page } from "@playwright/test";

import { mediaUploaded, mediaWindow } from "./checkoutEditor";

// The Settings page: screens with their state, one list of changes over all of them, a payment
// system in its own editor and the preview on both devices.

const url = (path = "") => `/demo/runtime/admin/settings${path}?theme_preview=dark`;
const row = (key: string) => `[data-settings-anchor="settings-field:${key}"]`;
/** The menu of the settings stands in the panel's sidebar; a phone has the overview for it. */
const menuItem = (page: Page, screen: string) =>
  page.locator(`.admin-sidebar [data-settings-item="${screen}"]`);
const overviewItem = (page: Page, screen: string) =>
  page.locator(`.settings-screens [data-settings-item="${screen}"]`);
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
  await menuItem(page, "support").click();
  await expect(page).toHaveURL(/\/admin\/settings\/support/);
  await page.locator(`${row("SUPPORT_TICKETS_ENABLED")} [role="switch"]`).click();

  const changes = page.locator("[data-settings-changes]");
  await expect(changes).toHaveText("Изменено: 2");
  await expect(menuItem(page, "support").locator(".admin-nav-changed")).toBeVisible();
  await expect(menuItem(page, "general").locator(".admin-nav-changed")).toBeVisible();
  await expect(menuItem(page, "payments").locator(".admin-nav-changed")).toHaveCount(0);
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
  await page.goto(url("/menu/bot"));
  const aside = page.locator(".settings-aside");
  const before = (await page.locator(".settings-main").boundingBox())!;
  await aside.getByRole("button", { name: "Компьютер" }).click();
  // Another device changes the preview alone: the settings keep their place and width.
  expect(await page.locator(".settings-main").boundingBox()).toEqual(before);
  await aside.locator("[data-preview-large]").click();
  const over = page.locator(".cb-preview-over");
  await expect(over.locator('[data-settings-preview="menu"]')).toHaveAttribute(
    "data-device",
    "desktop"
  );
  await page.keyboard.press("Escape");
  await expect(over).toHaveCount(0);
  await expect(aside).toBeVisible();
});

test("the settings open with an overview that leads to what is worth doing", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url());
  const overview = page.locator(".admin-sidebar [data-settings-overview]");
  await expect(overview).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".settings-main")).toBeHidden();
  await expect(page.locator("[data-settings-attention]")).toContainText("Каталог бэкапов");

  // A tip goes when its setting is set, and comes back with the former value.
  const tips = page.locator("[data-settings-tip]");
  const backups = page.locator('[data-settings-tip="auto_maintenance"]');
  await backups.getByRole("button", { name: "Настроить" }).click();
  const field = page.locator(row("MAINTENANCE_MODE_AUTO_ENABLED"));
  await expect(field).toBeFocused();
  await field.getByRole("switch").click();
  await overview.click();
  await expect(tips.first()).toBeVisible();
  await expect(backups).toHaveCount(0);
  await expect(overviewItem(page, "general")).toContainText("Есть изменения");

  // One of no use to the shop is put aside, also after a reload, and can be brought back.
  const aside = (await tips.first().getAttribute("data-settings-tip"))!;
  const first = page.locator(`[data-settings-tip="${aside}"]`);
  await first.getByRole("button", { name: "Скрыть подсказку" }).click();
  await expect(first).toHaveCount(0);
  await page.reload();
  await expect(tips.first()).toBeVisible();
  await expect(first).toHaveCount(0);
  await page.getByRole("button", { name: /^Вернуть скрытые: 1$/ }).click();
  await expect(first).toBeVisible();

  await overviewItem(page, "payments").click();
  await expect(page).toHaveURL(/\/admin\/settings\/payments(\?|$)/);
  await expect(menuItem(page, "payments")).toHaveAttribute("aria-current", "page");
  expect(errors).toEqual([]);
});

test("the sidebar turns from the settings to the sections and back", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/bot"));
  const sidebar = page.locator(".admin-sidebar");
  await expect(sidebar.locator('[data-admin-section="users"]')).toHaveCount(0);
  await sidebar.locator("[data-admin-main-menu]").click();
  await expect(sidebar.locator('[data-admin-section="users"]')).toBeVisible();
  await expect(page.locator('[data-settings-screen="menu"]')).toBeVisible();
  await sidebar.locator('[data-admin-section="settings"]').click();
  await expect(sidebar.locator("[data-settings-overview]")).toHaveAttribute("aria-current", "page");
  // The look of the shop stands in the same menu and keeps it open.
  await sidebar.locator('[data-admin-section="appearance"]').click();
  await expect(page).toHaveURL(/\/admin\/appearance/);
  await expect(menuItem(page, "menu")).toBeVisible();
});

test("the menu follows the open page after the sections were asked for", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/support"));
  const sections = page.locator(".admin-sidebar [data-admin-main-menu]");
  const entry = (id: string) => page.locator(`.admin-sidebar [data-admin-section="${id}"]`);
  await sections.click();
  await entry("users").click();
  await expect(page).toHaveURL(/\/admin\/users/);
  await page.goBack();
  // The same screen again: its own menu is back, not the sections asked for before.
  await expect(menuItem(page, "support")).toHaveAttribute("aria-current", "page");

  await sections.click();
  await entry("settings").press("Enter");
  await expect(page).toHaveURL(/\/admin\/settings(\?|$)/);
  await expect(page.locator(".settings-screens")).toBeVisible();
  await expect(page.locator(".admin-sidebar [data-settings-overview]")).toBeFocused();
});

test("the former address of the backups opens the archives", async ({ page }) => {
  await page.goto("/demo/runtime/admin/backups?theme_preview=dark");
  await expect(menuItem(page, "data")).toHaveAttribute("aria-current", "page");
  await expect(page.locator('[data-settings-screen="data"]').getByRole("radio")).toHaveCount(2);
});

test("every screen has the same frame", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/general"));
  const frame = async () => {
    const nav = (await page.locator(".admin-sidebar").boundingBox())!;
    const body = (await page.locator(".settings-page").boundingBox())!;
    return [nav.x, nav.width, body.x, body.width];
  };
  const first = await frame();
  const preview: number[][] = [];
  for (const screen of [
    "payments",
    "login-methods",
    "connection",
    "notifications",
    "support",
    "programs",
    "menu",
    "remnawave",
    "access",
    "data",
  ]) {
    await menuItem(page, screen).click();
    await expect(page.locator(`[data-settings-screen="${screen}"]`)).toBeVisible();
    expect(await frame(), screen).toEqual(first);
    const aside = page.locator(".settings-aside .cb-preview-phone");
    if (await aside.count()) {
      const box = (await aside.first().boundingBox())!;
      preview.push([box.x, box.y, box.width, box.height].map(Math.round));
    }
  }
  expect(preview).toHaveLength(3);
  for (const box of preview) expect(box).toEqual(preview[0]);
});

test("the preview of the sign-in follows its compact look", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url());
  await page.locator(".admin-settings-search input").fill("WEBAPP_COMPACT_LOGIN_ENABLED");
  await page.getByRole("option").first().click();
  const compact = page.locator(row("WEBAPP_COMPACT_LOGIN_ENABLED"));
  await expect(compact).toBeFocused();
  await expect(menuItem(page, "login-methods")).toHaveAttribute("aria-current", "page");
  await expect(compact.getByRole("switch")).toHaveAttribute("aria-checked", "true");

  // The preview is the sign-in screen itself: the same buttons in the same look.
  const login = page.frameLocator(".settings-aside iframe");
  const method = (id: string) => login.locator(`[data-auth-provider="${id}"]`);
  const small = /auth-provider-compact/;
  const mail = login.locator('input[type="email"]');
  await expect(method("telegram")).toHaveClass(small);
  await expect(method("google")).toHaveClass(small);
  await expect(mail).toBeVisible();

  // What stays wide is one line beside the switch: it names the choice, the list is under it.
  const wide = (key: string) =>
    page.locator(`${row(`${key}_LOGIN_WIDE_BUTTON`)} [role="checkbox"]`);
  const fold = page.getByRole("button", { name: /^Широкими остаются/ });
  const summary = page.locator("[data-login-wide-summary]");
  await expect(fold).toHaveAttribute("aria-expanded", "false");
  await expect(summary).toHaveText("Email");
  await expect(wide("TELEGRAM")).toHaveCount(0);
  await fold.click();
  await wide("TELEGRAM").click();
  await expect(summary).toHaveText("Telegram, Email");
  await wide("GOOGLE").click();
  await expect(summary).toHaveText("Все: значков не будет");
  await page.locator(row("GOOGLE_LOGIN_WIDE_BUTTON")).locator('[data-setting-back="undo"]').click();
  await fold.click();
  await expect(fold).toContainText("Изменено: 1");
  await fold.click();
  await wide("EMAIL").click();
  await expect(method("telegram")).not.toHaveClass(small);
  await expect(method("email")).toHaveClass(small);
  await expect(mail).toHaveCount(0);
  await compact.getByRole("switch").click();
  await expect(wide("TELEGRAM")).toBeDisabled();
  await expect(summary).toHaveText("Компактный вид выключен: сейчас широкие все");
  await expect(method("google")).not.toHaveClass(small);
  await expect(mail).toBeVisible();

  // A method that is on and lacks its keys has no button yet.
  await page.locator('[data-settings-block="method-google"]').click();
  await page.locator(`${row("GOOGLE_OIDC_CLIENT_ID")} input`).fill("");
  await expect(method("google")).toHaveCount(0);
  const notReady = "Не настроено, на экране входа не видно";
  await expect(page.locator('[data-login-method="google"] small').first()).toHaveText(notReady);
  await expect(page.locator(row("GOOGLE_LOGIN_WIDE_BUTTON"))).toContainText("Не настроено");
  await expect(wide("GOOGLE")).toHaveAccessibleDescription("Не настроено");
  for (const id of ["telegram", "email"])
    await page.locator(`[data-login-method="${id}"]`).getByRole("switch").first().click();
  await expect(summary).toHaveText("Ни один способ входа из списка не работает");
});

test("the search leads to a wide button of a method that is off", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/login-methods"));
  await expect(page.locator(row("QR_LOGIN_WIDE_BUTTON"))).toHaveCount(0);
  const search = page.locator(".admin-settings-search input");
  // The name of the list finds them all.
  await search.fill("широкими остаются");
  await expect(page.getByRole("option")).toHaveCount(7);
  const find = async () => {
    await search.fill("QR_LOGIN_WIDE_BUTTON");
    await page.getByRole("option").first().click();
    await expect(page.locator(row("QR_LOGIN_WIDE_BUTTON"))).toBeFocused();
  };
  await find();
  await expect(page.locator(row("QR_LOGIN_WIDE_BUTTON"))).toContainText("Выключено");
  // The list it opened is folded back at once, and the same search opens it again.
  await page.getByRole("button", { name: /^Широкими остаются/ }).click();
  await expect(page.locator(row("QR_LOGIN_WIDE_BUTTON"))).toHaveCount(0);
  await find();
});

test("the former addresses of the bot and the menu lead to their tabs", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const tab = (name: string) => page.getByRole("tab", { name });
  await page.goto(url("/bot"));
  await expect(tab("Telegram-бот")).toHaveAttribute("aria-selected", "true");
  await expect(page).toHaveURL(/\/admin\/settings\/menu\/bot(\?|$)/);
  await page.goto(url("/menu_buttons"));
  await expect(tab("Кнопки меню")).toHaveAttribute("aria-selected", "true");
  await expect(page).toHaveURL(/\/admin\/settings\/menu(\?|$)/);
});

for (const width of [1440, 390])
  test(`an own button is seen everywhere it will stand, before saving at ${width}px`, async ({
    page,
  }) => {
    const errors = watchErrors(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto(url("/menu-buttons"));
    const editor = page.locator(".menu-buttons-editor");
    await editor.getByRole("button", { name: "Добавить кнопку" }).click();
    const own = editor.locator(".menu-buttons-row").last();
    await own.getByPlaceholder(/example\.com/).fill("https://example.com/news");
    await own.getByPlaceholder(/Текст кнопки/).fill("Новости магазина");
    await own.getByRole("checkbox", { name: "Обычный браузер" }).click();
    if (width < 900) await page.locator("[data-open-preview]").click();
    const preview = page.locator('[data-settings-preview="menu"]:visible');
    await expect(preview.locator(".telegram-keyboard")).toContainText("Новости магазина");

    const place = preview.getByRole("combobox", { name: "Где показать кнопки" });
    const cabinet = preview.frameLocator("iframe");
    await place.click();
    await page.getByRole("option", { name: "Telegram Mini App" }).click();
    await expect(cabinet.locator(".settings-menu-buttons")).toContainText("Новости магазина");
    // The cabinet is the admin's own: «Sign out» in it would be real.
    await expect(cabinet.locator("body")).toHaveJSProperty("inert", true);
    await place.click();
    await page.getByRole("option", { name: "Обычный браузер" }).click();
    await expect(cabinet.locator(".settings-list").first()).toBeVisible();
    await expect(cabinet.locator(".settings-menu-buttons")).toHaveCount(0);
    expect(errors).toEqual([]);
  });

test("the look of an own button opens once it is saved", async ({ page }) => {
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/menu-buttons"));
  const editor = page.locator(".menu-buttons-editor");
  await editor.getByRole("button", { name: "Добавить кнопку" }).click();
  const own = editor.locator(".menu-buttons-row").last();
  await own.getByPlaceholder(/example\.com/).fill("https://example.com/news");
  await own.getByPlaceholder(/Текст кнопки/).fill("Новости магазина");
  const preview = page.locator('[data-settings-preview="menu"]:visible');
  const button = preview.locator(".telegram-keyboard").getByText("Новости магазина");
  const saveFirst = preview.getByText("Сохраните кнопку");
  await button.click();
  await expect(saveFirst).toBeVisible();
  await headerSave(page).click();
  await expect(saveFirst).toHaveCount(0);
  await button.click();
  await expect(page.locator(".button-editor")).toContainText("Новости магазина");
  await expect(saveFirst).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("Escape closes the preview after a click in it", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url("/login-methods"));
  await page.locator("[data-open-preview]").click();
  const frame = page.locator("[data-settings-preview]:visible iframe");
  await expect(frame.contentFrame().locator(".auth-card-wrap")).toBeVisible();
  await frame.click({ position: { x: 20, y: 20 } });
  await page.keyboard.press("Escape");
  await expect(frame).toHaveCount(0);
});

test("a phone shows the overview and opens a screen in its place", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url());
  const list = page.locator(".settings-screens");
  await expect(list).toBeVisible();
  await expect(page.locator(".settings-main")).toBeHidden();
  await overviewItem(page, "remnawave").click();
  await expect(list).toBeHidden();
  await expect(page.getByRole("heading", { name: "Remnawave и почта" })).toBeVisible();
  await page.getByRole("button", { name: "Все разделы" }).click();
  await expect(list).toBeVisible();
  await expect(page).toHaveURL(/\/admin\/settings(\?|$)/);

  // The way back leads to the same place of the list, and the focus to the button of the menu.
  const last = overviewItem(page, "data");
  await last.click();
  await expect(page.locator('[data-settings-screen="data"]')).toBeVisible();
  await page.getByRole("button", { name: "Все разделы" }).click();
  await expect(last).toBeInViewport();
  await expect(page.locator(".admin-mobile-toggle")).toBeFocused();
});

for (const width of [390, 320])
  test(`a phone at ${width}px keeps every control in words and in sight`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto(url());
    // On the overview: the search, the problems and the variables, each by its name.
    await expect(page.locator("[data-settings-attention] li").first()).toBeVisible();
    await expect(page.locator("[data-settings-keys]")).toHaveText("Переменные .env");
    await expect(headerSave(page)).toHaveCount(0);

    await overviewItem(page, "general").click();
    // A screen keeps the search; the rest of the bar is on the overview.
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
    await expect(page.getByRole("heading", { name: "Основное", exact: true })).toBeVisible();

    await page.goto(url("/payments"));
    const tabs = page.locator(".settings-tab");
    await expect(tabs).toHaveCount(3);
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
  await menuItem(page, "general").click();
  await page.locator(`${row("WEBAPP_TITLE")} input`).fill("Новый магазин");
  await expect(changes).toHaveText("Изменено: 2");
  await changes.click();
  await page.locator("[data-undo-all]").click();
  await expect(changes).toHaveCount(0);
  await expect(page.locator(`${row("WEBAPP_TITLE")} input`)).toHaveValue("/minishop");
  await menuItem(page, "menu").click();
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
  await page.goto(url("/data"));
  await expect(menuItem(page, "data").locator(".admin-nav-problem")).not.toHaveClass(/is-error/);
  await expect(menuItem(page, "payments").locator(".admin-nav-problem")).toHaveClass(/is-error/);
  const notice = page.locator("[data-settings-screen-problems]");
  await expect(notice).toContainText("Каталог бэкапов");
  await menuItem(page, "payments").click();
  await expect(notice).toContainText("Wata");
  await notice.getByRole("button", { name: "К настройке" }).click();
  await expect(page.locator('[data-provider-editor="Wata"]')).toBeVisible();
  await page.keyboard.press("Escape");
  await menuItem(page, "support").click();
  await expect(notice).toHaveCount(0);
});

test("a problem leads to where it is put right", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(url("/general"));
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
  await menuItem(page, "remnawave").click();
  await expect(field).toHaveCount(0);
  await menuItem(page, "access").click();
  await page.getByRole("tab", { name: "Защита" }).click();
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
