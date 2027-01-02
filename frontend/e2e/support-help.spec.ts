import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

import { openAdminSection } from "./adminNav";

const ru = JSON.parse(readFileSync("../locales/ru.json", "utf8")) as Record<string, string>;
const en = JSON.parse(readFileSync("../locales/en.json", "utf8")) as Record<string, string>;

const TOPICS = [
  { id: "connect", title: "Подключение", icon: "Plug" },
  { id: "payment", title: "Оплата", icon: "NoSuchIcon" },
];
const ARTICLES = [
  ["guides/install", "Как подключиться", "connect", "install"],
  ["no-sites", "Сайты не открываются", "connect", "none"],
  ["renew", "Как продлить подписку", "payment", "renew"],
  ["traffic", "Что входит в лимит", "payment", "traffic"],
].map(([slug, title, topic, action]) => ({ slug, title, topic, action, text: `Текст: ${slug}` }));
const TICKET = {
  ticket_id: 7,
  user_id: 42,
  subject: "Открытое обращение",
  category: "other",
  priority: "normal",
  status: "awaiting_user",
  unread_user_count: 0,
  unread_admin_count: 0,
  created_at: "2026-01-01T00:00:00Z",
};

/** The app against a server that is described here, not the demo. */
async function openShop(
  page: Page,
  { enabled = true, articles = ARTICLES, tickets = [] as object[], helpDelay = 0 } = {}
) {
  const requests: string[] = [];
  const created: Record<string, unknown>[] = [];
  const helped: object[] = [];
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/demo/runtime/**", async (route) => {
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const config = { authProviders: ["email"], emailAuthEnabled: false, defaultLanguage: "ru" };
    await route.fulfill({
      response,
      body: (await response.text()).replace(
        "</head>",
        `<script id="webapp-config" type="application/json">${JSON.stringify(config)}</script></head>`
      ),
    });
  });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    requests.push(path);
    let json: Record<string, unknown> = { ok: true };
    if (path === "/api/auth/session") json = { ok: true, authenticated: true, csrf_token: "x" };
    if (path.startsWith("/api/i18n")) json = { ok: true, i18n: { ru, en } };
    if (path === "/api/me")
      json = {
        ok: true,
        user: { id: 42, language_code: "ru", is_admin: false },
        settings: {
          support_tickets_enabled: true,
          support_help_enabled: enabled,
          subscription_guides_enabled: true,
        },
        subscription: { active: true },
        plans: [],
        payment_methods: [],
        referral: {},
      };
    if (path === "/api/support/help") {
      if (helpDelay) await new Promise((resolve) => setTimeout(resolve, helpDelay));
      json = { ok: true, topics: TOPICS, articles };
    }
    if (path.startsWith("/api/documents/")) {
      const slug = path.slice("/api/documents/".length);
      json = { ok: true, slug, title: slug, markdown: `Вступление.\n\n1. Шаг ${slug}\n2. Готово` };
    }
    if (path === "/api/support/tickets") {
      if (route.request().method() === "POST") {
        created.push(route.request().postDataJSON());
        json = { ok: true, ticket: { ...TICKET, status: "awaiting_admin" } };
      } else {
        const counts = { active: tickets.length, closed: 0, total: tickets.length };
        json = { ok: true, tickets, counts, plugin_categories: [] };
      }
    }
    if (path === "/api/support/tickets/7")
      json = { ok: true, ticket: TICKET, messages: [], unread: 0 };
    if (path === "/api/support/unread") json = { ok: true, unread: 0 };
    if (path === "/api/extensions/runtime") json = { ok: true, generation: 1, plugins: [] };
    if (path === "/api/gifts") json = { ok: true, enabled: false, gifts: [] };
    if (path === "/api/support/help/helped") {
      helped.push(route.request().postDataJSON());
      await route.fulfill({ status: 500, json: { ok: false, error: "internal_error" } });
      return;
    }
    await route.fulfill({ json });
  });
  return { requests, created, helped, errors };
}

const helpCard = (page: Page) => page.locator(".support-help-card");
const top = (page: Page, selector: string) =>
  page.locator(selector).evaluate((element) => element.getBoundingClientRect().top);

test.describe("a customer on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("finds an article, reads it and writes to support from it", async ({ page }) => {
    const { requests, created, errors } = await openShop(page);
    await page.goto("/demo/runtime/support");
    const card = helpCard(page);
    await expect(card.locator(".help-topic")).toHaveText([/Подключение\s*2 статьи/, /Оплата\s*2/]);
    await expect(card.locator(".help-start .help-row")).toHaveText([
      "Как подключиться",
      "Как продлить подписку",
      "Сайты не открываются",
    ]);
    // Without an open ticket the help comes first.
    expect(await top(page, ".support-help-card")).toBeLessThan(
      await top(page, ".support-list-card")
    );

    const search = card.getByRole("textbox", { name: ru.wa_help_search });
    await search.fill("роутер");
    await expect(card.getByRole("status")).toHaveText(ru.wa_help_not_found);
    await search.fill("сайт откр");
    await expect(card.getByRole("status")).toHaveText("Найдено: 1 статья");
    await card.locator(".help-row").click();
    await expect(page).toHaveURL(/\/support\/help\/no-sites/);
    await expect(page.locator(".information-markdown li").first()).toHaveText("Шаг no-sites");
    await expect(page.locator("[data-help-action]")).toHaveCount(0);

    // Back returns to the same search, forward to the article.
    await page.getByRole("button", { name: ru.wa_back, exact: true }).click();
    await expect(search).toHaveValue("сайт откр");
    await page.goForward();
    await page.getByRole("button", { name: ru.wa_help_write }).click();
    await expect(page).toHaveURL(/\/support\/new/);
    const subject = page.getByRole("textbox", { name: "Тема", exact: true });
    await expect(subject).toHaveValue("Сайты не открываются");
    await expect(page.locator("[data-help-note]")).toBeVisible();
    // The link outlives a reload together with the draft.
    await page.reload();
    await expect(page.locator("[data-help-note]")).toBeVisible();
    await page.locator(".ProseMirror").fill("Ничего не помогло");
    await page.locator(".ticket-composer-send").click();
    await expect(page).toHaveURL(/\/support\/7/);
    expect(created).toHaveLength(1);
    expect(created[0]).toMatchObject({ subject: "Сайты не открываются", help_article: "no-sites" });
    expect(requests.filter((path) => path === "/api/support/help")).toHaveLength(2);
    expect(errors).toEqual([]);
  });

  test("keeps what was typed while a suggested article is read", async ({ page }) => {
    const { created } = await openShop(page);
    await page.goto("/demo/runtime/support/new");
    const subject = page.getByRole("textbox", { name: "Тема", exact: true });
    await page.locator(".ProseMirror").fill("Мой текст");
    await subject.fill("Не могу продлить подписку");
    const suggestions = page.locator("[data-help-suggestions]");
    await expect(suggestions.locator(".help-row")).toHaveText(["Как продлить подписку"]);
    await suggestions.locator(".help-row").click();
    await expect(page).toHaveURL(/\/support\/help\/renew/);
    await page.goBack();
    await expect(subject).toHaveValue("Не могу продлить подписку");
    await expect(page.locator(".ProseMirror")).toHaveText("Мой текст");
    await expect(page.locator("[data-help-note]")).toHaveCount(0);

    // Writing from the article adds the link and leaves the customer's own subject.
    await suggestions.locator(".help-row").click();
    await page.getByRole("button", { name: ru.wa_help_write }).click();
    await expect(subject).toHaveValue("Не могу продлить подписку");
    // Also after a reload it is the customer's subject, not the title of the article.
    await page.reload();
    await expect(page.locator("[data-help-note]")).toBeVisible();
    await page.getByRole("button", { name: ru.wa_help_ticket_note_remove }).click();
    await expect(subject).toHaveValue("Не могу продлить подписку");
    await page.locator(".ticket-composer-send").click();
    await expect(page).toHaveURL(/\/support\/7/);
    expect(created[0].help_article).toBeNull();
  });

  test("opens a shared article, thanks and returns to the help", async ({ page }) => {
    const { helped } = await openShop(page);
    await page.goto("/demo/runtime/support/help/guides/install");
    await expect(page.getByRole("heading", { name: "Как подключиться" })).toBeVisible();
    await expect(page.locator('[data-help-action="install"]')).toHaveText(
      ru.wa_install_and_configure
    );
    // There is nothing behind a shared link, so back leads to the topic.
    await page.getByRole("button", { name: ru.wa_back, exact: true }).click();
    await expect(page).toHaveURL(/\/support\/topics\/connect/);
    // And from the topic up to the section, not down to the article again.
    await page.getByRole("button", { name: ru.wa_back, exact: true }).click();
    await expect(helpCard(page)).toBeVisible();
    await expect(page).toHaveURL(/\/support$/);
    await page.goto("/demo/runtime/support/topics/connect");
    await page.locator('[data-help-article="guides/install"]').click();
    // The thanks does not depend on the shop: here it has failed to count the answer.
    const failed = page.waitForResponse((response) => response.url().endsWith("/help/helped"));
    await page.getByRole("button", { name: ru.wa_help_helped }).click();
    await expect(page.getByText(ru.wa_help_thanks)).toBeVisible();
    await (await failed).finished();
    expect(helped).toEqual([{ slug: "guides/install" }]);
    await expect(page.getByRole("alert")).toHaveCount(0);
    await page.getByRole("button", { name: ru.wa_help_back }).click();
    await expect(helpCard(page)).toBeVisible();

    // The traffic cannot be topped up now, so its button is not offered.
    await page.goto("/demo/runtime/support/help/traffic");
    await expect(page.locator(".information-markdown")).toBeVisible();
    await expect(page.locator("[data-help-action]")).toHaveCount(0);
    await page.goto("/demo/runtime/support/help/removed");
    await expect(page.getByText(ru.wa_help_article_missing, { exact: true })).toBeVisible();
    await page.locator(".bottom-nav").getByRole("button", { name: "Поддержка" }).click();
    await expect(helpCard(page)).toBeVisible();
  });

  test("sees open tickets above the help and no help without articles", async ({ page }) => {
    await openShop(page, { tickets: [TICKET] });
    await page.goto("/demo/runtime/support");
    await expect(helpCard(page).locator(".help-topic")).toHaveCount(2);
    expect(await top(page, ".support-list-card")).toBeLessThan(
      await top(page, ".support-help-card")
    );
  });

  for (const [name, options] of [
    ["switched off", { enabled: false }],
    ["empty", { articles: [] }],
  ] as [string, { enabled?: boolean; articles?: [] }][]) {
    test(`the section is as before when the help is ${name}`, async ({ page }) => {
      const { requests } = await openShop(page, options);
      await page.goto("/demo/runtime/support");
      await expect(page.locator(".support-empty-state")).toBeVisible();
      await expect(helpCard(page)).toHaveCount(0);
      expect(requests.includes("/api/support/help")).toBe(options.enabled !== false);

      // With no help below it, the desktop inbox still fills the available space.
      await page.setViewportSize({ width: 1280, height: 1000 });
      await expect(page.locator(".support-help-desk")).toHaveCount(0);
      const list = page.locator(".support-list-card");
      await expect.poll(() => list.evaluate((el) => el.clientHeight)).toBeGreaterThan(500);
    });
  }

  test("a slow help keeps its place while it loads", async ({ page }) => {
    // The screen slides in; only the layout is measured here.
    await page.emulateMedia({ reducedMotion: "reduce" });
    await openShop(page, { helpDelay: 900 });
    await page.goto("/demo/runtime/support");
    await expect(helpCard(page)).toHaveAttribute("aria-busy", "true");
    await expect(page.locator(".support-empty-state")).toBeVisible();
    const before = await top(page, ".support-help-card");
    await expect(helpCard(page).locator(".help-topic")).toHaveCount(2);
    expect(await top(page, ".support-help-card")).toBe(before);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    ).toBeLessThanOrEqual(0);
  });
});

for (const { name, viewport } of [
  { name: "a phone", viewport: { width: 390, height: 844 } },
  { name: "a computer", viewport: { width: 1280, height: 1000 } },
])
  test(`on ${name} the list fits its tickets and stands right over the help`, async ({ page }) => {
    await page.setViewportSize(viewport);
    // The screen slides in; only the layout is measured here.
    await page.emulateMedia({ reducedMotion: "reduce" });
    await openShop(page, { tickets: [TICKET] });
    await page.goto("/demo/runtime/support");
    await expect(page.locator(".ticket-card")).toBeVisible();
    await expect(page.locator(".support-help-card, .support-help-desk")).toBeVisible();
    const box = async (selector: string) => (await page.locator(selector).boundingBox())!;
    const [row, tabs, card, help] = [
      await box(".ticket-card"),
      await box(".support-status-tabs-list"),
      await box(".support-list-card"),
      await box(".support-help-card, .support-help-desk"),
    ];
    expect(Math.abs(row.x - tabs.x)).toBeLessThanOrEqual(1);
    expect(Math.abs(row.width - tabs.width)).toBeLessThanOrEqual(1);
    // Under the last ticket there is only the padding of the card.
    const padding = card.y + card.height - row.y - row.height;
    const gap = help.y - card.y - card.height;
    expect(padding).toBeGreaterThanOrEqual(0);
    expect(padding).toBeLessThanOrEqual(24);
    expect(gap).toBeGreaterThanOrEqual(0);
    expect(gap).toBeLessThanOrEqual(24);
  });

test("ASCII ticket counts fit on one line and follow the selected tab color", async ({ page }) => {
  await page.goto("/demo/runtime/support?theme_preview=ascii");
  const tabs = page.locator(".support-status-tabs-trigger");
  await expect(tabs).toHaveCount(2);
  for (const index of [0, 1]) {
    await tabs.nth(index).click();
    await expect(tabs.nth(index)).toHaveAttribute("data-state", "active");
    for (const tab of await tabs.all()) {
      const count = tab.locator("b");
      await expect(count).toHaveCSS(
        "color",
        await tab.evaluate((el) => getComputedStyle(el).color)
      );
      expect(await count.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(
        1
      );
    }
  }
});

test("on a computer topics stay at the left of the article and the form", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 860 });
  await openShop(page);
  await page.goto("/demo/runtime/support");
  const desk = page.locator(".support-help-desk");
  const pane = desk.locator(".help-desk-pane");
  await expect(pane.locator(".help-row")).toHaveCount(2);
  await desk.locator('[data-help-topic="payment"]').click();
  await expect(desk.locator('[data-help-topic="payment"]')).toHaveAttribute("aria-current", "true");
  await pane.locator(".help-row").first().click();
  await expect(pane.locator(".information-markdown")).toBeVisible();
  await desk.getByRole("textbox", { name: ru.wa_help_search }).fill("подключ");
  await expect(pane.locator(".help-row")).toHaveCount(1);
  await pane.locator(".help-row").click();
  await expect(pane.getByRole("heading", { name: "Как подключиться" })).toBeVisible();
  await pane.getByRole("button", { name: ru.wa_help_write }).click();
  await expect(pane.locator("[data-help-note]")).toBeVisible();
  await expect(desk.locator(".help-desk-topic")).toHaveCount(2);
});

test.describe("the owner", () => {
  const rows = (page: Page) =>
    page
      .locator("[data-help-row]")
      .evaluateAll((items) => items.map((item) => item.getAttribute("data-help-row")));
  const toast = (page: Page, text: string) => expect(page.getByText(text)).toBeVisible();

  /** The demo answers after a moment; a reload before that would lose the change. */
  const saved = (
    page: Page,
    check: (help: { articles: { slug: string; enabled: boolean }[] }) => boolean
  ) =>
    expect
      .poll(async () => {
        const help = await page.evaluate(() => localStorage.getItem("minishop-demo-help"));
        return Boolean(help) && check(JSON.parse(String(help)));
      })
      .toBe(true);

  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 1000 });
    // Rows are measured for the drag, so they must not be sliding to their places.
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/demo/runtime/admin/documents");
    await expect(page.locator("[data-help-row]")).toHaveCount(12);
  });

  test("orders topics and articles with the keyboard and the mouse", async ({ page }) => {
    const handle = (name: string) => page.getByRole("button", { name, exact: true });
    const renew = handle("Переместить статью «Как продлить подписку»");
    await renew.focus();
    await page.keyboard.press("ArrowUp");
    await expect.poll(() => rows(page)).toEqual(expect.arrayContaining(["topic:payment"]));
    let order = await rows(page);
    expect(order.indexOf("article:renew-subscription")).toBe(order.indexOf("topic:payment") - 1);
    await expect(renew).toBeFocused();
    await page.keyboard.press("ArrowDown");
    order = await rows(page);
    expect(order.indexOf("article:renew-subscription")).toBe(order.indexOf("topic:payment") + 1);

    await handle("Переместить тему «Подключение»").focus();
    await page.keyboard.press("ArrowDown");
    order = await rows(page);
    expect(order[0]).toBe("topic:payment");
    expect(order[4]).toBe("article:how-to-connect");

    const from = await handle("Переместить статью «Низкая скорость: что проверить»").boundingBox();
    const to = await page.locator('[data-help-row="article:renew-subscription"]').boundingBox();
    if (!from || !to) throw new Error("rows are not on the screen");
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await page.mouse.down();
    await page.mouse.move(from.x + 20, from.y - 40, { steps: 4 });
    await page.mouse.move(from.x + 20, to.y + 4, { steps: 12 });
    await page.mouse.up();
    order = await rows(page);
    expect(order.slice(0, 3)).toEqual([
      "topic:payment",
      "article:slow-connection",
      "article:renew-subscription",
    ]);
    await saved(page, ({ articles }) => articles[0].slug === "slow-connection");
    await page.reload();
    await expect.poll(() => rows(page)).toEqual(order);
  });

  test("names a new topic and picks its icon while writing an article", async ({ page }) => {
    await page.locator('[data-help-topic-add="connect"]').click();
    const editor = page.locator(".admin-document-editor");
    await editor.getByRole("textbox", { name: ru.admin_help_question }).fill("Настройка роутера");
    await editor.getByRole("combobox", { name: "Тема", exact: true }).click();
    await page.getByRole("option", { name: ru.admin_help_topic_add_option }).click();
    await editor.getByRole("textbox", { name: ru.admin_help_topic_name }).fill("Роутеры");
    await editor.locator(".ProseMirror").fill("Откройте настройки роутера.");
    await editor.getByRole("button", { name: ru.admin_help_topic_icon_change }).click();
    await expect(editor).toBeHidden();
    await page.getByRole("button", { name: "Router", exact: true }).click();
    // The form comes back with everything that was typed.
    await expect(editor.locator('[data-topic-icon="Router"]')).toBeVisible();
    await expect(editor.getByRole("textbox", { name: ru.admin_help_question })).toHaveValue(
      "Настройка роутера"
    );
    await expect(editor.locator(".ProseMirror")).toHaveText("Откройте настройки роутера.");
    await editor.getByRole("button", { name: "Сохранить" }).click();
    const topic = page.locator('[data-help-row="topic:routery"]');
    await expect(topic.locator("svg.lucide-router")).toBeVisible();
  });

  test("adds a topic, writes an article and shows it to customers", async ({ page }) => {
    await page.getByRole("button", { name: "Новая тема", exact: true }).click();
    const topicDialog = page.locator(".admin-help-topic-dialog");
    await topicDialog.getByRole("textbox").fill("Подключение");
    await topicDialog.getByRole("button", { name: "Сохранить" }).click();
    await expect(topicDialog.getByRole("alert")).toHaveText(ru.admin_help_topic_name_taken);
    await topicDialog.getByRole("textbox").fill("Роутеры");
    await topicDialog.getByRole("button", { name: ru.admin_help_topic_icon_change }).click();
    await page.getByRole("button", { name: "Router", exact: true }).click();
    await topicDialog.getByRole("button", { name: "Сохранить" }).click();
    await expect(page.locator('[data-help-row="topic:routery"]')).toContainText(
      ru.admin_help_topic_empty
    );

    await page.locator('[data-help-topic-add="routery"]').click();
    const editor = page.locator(".admin-document-editor");
    await expect(editor.getByRole("combobox", { name: "Тема", exact: true })).toHaveText("Роутеры");
    await editor.getByRole("textbox", { name: ru.admin_help_question }).fill("Настройка роутера");
    await editor.getByRole("combobox", { name: ru.admin_help_action, exact: true }).click();
    await page.getByRole("option", { name: ru.wa_payment_history_title }).click();
    // The button is shown as customers see it, and it is only a picture here.
    await expect(editor.locator("[data-help-button-preview] .btn")).toHaveText(
      ru.wa_payment_history_title
    );
    await expect(editor.getByText(ru.admin_help_action_hint_payments)).toBeVisible();

    // An article without a text would be invisible: it is not saved as shown.
    await editor.getByRole("button", { name: "Сохранить" }).click();
    await expect(editor.getByRole("alert")).toHaveText(ru.admin_help_text_required);
    await expect(editor.locator(".ProseMirror")).toBeFocused();
    await editor.locator(".ProseMirror").fill("Откройте настройки роутера");
    await expect(editor.getByRole("alert")).toHaveCount(0);
    await editor.getByRole("button", { name: ru.admin_documents_format_steps }).click();
    await expect(editor.locator(".ProseMirror ol > li")).toHaveCount(1);
    await editor.getByRole("button", { name: "Сохранить" }).click();
    await expect(page.getByText(ru.admin_help_article_saved)).toBeVisible();
    await expect(editor).toHaveCount(0);
    const row = page.locator('[data-help-row="article:nastroyka-routera"]');
    await expect(row).toContainText("Кнопка: История платежей");

    // The customer sees it at once, without a reload of the page.
    await page.getByText("Кабинет пользователя").click();
    await page.locator(".bottom-nav").getByRole("button", { name: "Поддержка" }).click();
    const topic = page.locator('.support-help-desk [data-help-topic="routery"]');
    await topic.click();
    await page.locator('.help-desk-pane [data-help-article="nastroyka-routera"]').click();
    await expect(page.locator('[data-help-action="payments"]')).toBeVisible();
    await page.getByRole("button", { name: ru.wa_help_write }).click();
    await page.locator(".help-desk-form .ProseMirror").fill("Не вышло");
    await page.locator(".ticket-composer-send").click();
    await expect(page).toHaveURL(/\/support\/\d+/);
    const id = page.url().match(/support\/(\d+)/)?.[1];

    // Support reads which article the customer comes from.
    await page.locator(".rail-admin-entry").click();
    await openAdminSection(page, "support");
    await page.locator(".support-inbox-row").filter({ hasText: "Настройка роутера" }).click();
    await expect(page).toHaveURL(new RegExp(`/admin/support/${id}`));
    const link = page.locator(".support-help-article");
    await expect(link).toHaveText(/Пришли из статьи:\s*Настройка роутера/);
    await expect(link).toHaveAttribute("href", "/demo/runtime/nastroyka-routera");
  });

  test("chooses what to create and keeps what was typed on the way back", async ({ page }) => {
    const choice = page.getByRole("dialog", { name: ru.admin_create_title });
    const editor = page.locator(".admin-document-editor");
    await page.locator('[data-admin-action="create-document"]').click();
    await expect(choice.locator('[data-create-kind="article"]')).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(choice).toHaveCount(0);

    await page.locator('[data-admin-action="create-document"]').click();
    await page.keyboard.press("ArrowRight");
    await expect(choice.locator('[data-create-kind="document"]')).toBeFocused();
    await page.keyboard.press("Enter");
    const name = editor.getByRole("textbox", { name: "Название", exact: true });
    await expect(name).toBeFocused();
    await name.fill("Правила магазина");
    await editor.locator(".ProseMirror").fill("Будьте вежливы");
    await expect(editor.getByRole("combobox", { name: "Тема", exact: true })).toHaveCount(0);
    await editor.getByRole("button", { name: "Назад" }).click();
    await page.locator('[data-create-kind="article"]').click();
    const question = editor.getByRole("textbox", { name: ru.admin_help_question });
    await expect(question).toHaveValue("Правила магазина");
    await expect(editor.locator(".ProseMirror")).toHaveText("Будьте вежливы");
    await expect(editor.getByRole("combobox", { name: ru.admin_documents_role })).toHaveCount(0);

    // A topic named in place, and an address that is already taken.
    await editor.getByRole("combobox", { name: "Тема", exact: true }).click();
    await page.getByRole("option", { name: ru.admin_help_topic_add_option }).click();
    await editor.getByRole("textbox", { name: ru.admin_help_topic_name }).fill("Правила");
    await editor.getByText(ru.admin_documents_more).click();
    const address = editor.getByRole("textbox", { name: ru.admin_documents_address });
    await expect(address).toHaveValue("pravila-magazina");
    await address.fill("how-to-connect");
    await editor.getByRole("button", { name: "Сохранить" }).click();
    await expect(editor.getByRole("alert")).toHaveText(ru.admin_documents_address_taken);
    await address.fill("rules");
    await editor.getByRole("button", { name: "Сохранить" }).click();
    await expect(editor).toHaveCount(0);
    expect((await rows(page)).slice(-2)).toEqual(["topic:pravila", "article:rules"]);

    // The article becomes a document and comes back.
    for (const [tab, note] of [
      ["Документы", ru.admin_help_move_to_documents_note],
      ["Справка", ru.admin_documents_move_to_help_note],
    ]) {
      await (
        tab === "Документы"
          ? page.locator('[data-help-row="article:rules"] button[title^="Редактировать"]')
          : page.locator(".document-card").getByRole("button", { name: "Изменить", exact: true })
      ).click();
      await editor.getByText(ru.admin_documents_more).click();
      await editor.locator("[data-document-move]").click();
      await expect(editor.getByText(note)).toBeVisible();
      await editor.getByRole("button", { name: "Сохранить" }).click();
      await expect(editor).toHaveCount(0);
      await expect(page.getByRole("tab", { name: new RegExp(`^${tab}`) })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    }
    await expect(page.locator('[data-help-row="article:rules"]')).toHaveCount(1);
  });

  test("a customer's answer raises the number in the list", async ({ page, context }) => {
    const row = page.locator('[data-help-row="article:what-counts-as-traffic"]');
    const counts = row.locator(".help-article-answers");
    await expect(counts).toHaveText("Помогло 41 · Написали 0");
    await expect(
      page.locator('[data-help-row="article:how-to-connect"] .help-article-answers')
    ).toHaveText(/^Помогло 1\s284 · Написали 37$/);
    // Nobody has answered yet: there is nothing to say.
    await expect(
      page.locator('[data-help-row="article:slow-connection"] .help-article-answers')
    ).toHaveCount(0);

    const customer = await context.newPage();
    for (let visit = 0; visit < 2; visit += 1) {
      await customer.goto("/demo/runtime/support/help/what-counts-as-traffic");
      await customer.getByRole("button", { name: ru.wa_help_helped }).click();
      await expect(customer.getByText(ru.wa_help_thanks)).toBeVisible();
    }
    await expect
      .poll(async () => {
        await page.reload();
        return counts.textContent();
      })
      .toBe("Помогло 42 · Написали 0");
  });

  test("two administrators do not undo each other's changes", async ({ page, context }) => {
    const other = await context.newPage();
    await other.setViewportSize({ width: 1280, height: 1000 });
    await other.goto("/demo/runtime/admin/documents");
    await expect(other.locator("[data-help-row]")).toHaveCount(12);
    const editor = page.locator(".admin-document-editor");
    const otherEditor = other.locator(".admin-document-editor");
    const save = (where: typeof editor) => where.getByRole("button", { name: "Сохранить" }).click();

    // One renames a topic, the other moves an article in the list loaded before.
    await page.getByRole("button", { name: "Изменить тему «Подключение»" }).click();
    const topicDialog = page.locator(".admin-help-topic-dialog");
    await topicDialog.getByRole("textbox").fill("Начало работы");
    await save(topicDialog);
    await expect(topicDialog).toHaveCount(0);
    await saved(page, (help) => JSON.stringify(help).includes("Начало работы"));
    const order = await rows(page);
    await other.getByRole("button", { name: "Переместить статью «Как продлить подписку»" }).focus();
    await other.keyboard.press("ArrowUp");
    await toast(other, ru.admin_help_layout_changed);
    await expect(other.locator('[data-help-row="topic:connect"]')).toContainText("Начало работы");
    expect(await rows(other)).toEqual(order);

    // A new topic whose article could not be saved is not left behind, and the article is
    // saved on the next attempt.
    for (const form of [editor, otherEditor]) {
      await form.page().locator('[data-help-topic-add="connect"]').click();
      await form.getByRole("textbox", { name: ru.admin_help_question }).fill("Router setup");
      await form.locator(".ProseMirror").fill("Откройте настройки роутера.");
    }
    await save(editor);
    await expect(editor).toHaveCount(0);
    await otherEditor.getByRole("combobox", { name: "Тема", exact: true }).click();
    await other.getByRole("option", { name: ru.admin_help_topic_add_option }).click();
    await otherEditor.getByRole("textbox", { name: ru.admin_help_topic_name }).fill("Роутеры");
    await save(otherEditor);
    await toast(other, ru.admin_documents_conflict);
    expect(await other.evaluate(() => localStorage.getItem("minishop-demo-help"))).not.toContain(
      "Роутеры"
    );
    await otherEditor.locator("summary").click();
    await otherEditor.locator('[data-field="slug"] input').fill("router-setup-office");
    await save(otherEditor);
    await expect(otherEditor).toHaveCount(0);
    await expect(other.locator('[data-help-row="topic:routery"]')).toBeVisible();
    await expect(other.locator('[data-help-row="article:router-setup-office"]')).toBeVisible();
  });

  test("an own link made in one tab works in the customer's tab", async ({ page, context }) => {
    await context.route("https://example.test/**", (route) =>
      route.fulfill({ contentType: "text/html", body: "<h1>Our news</h1>" })
    );
    const customer = await context.newPage();
    await customer.goto("/demo/runtime/support/topics/connect");
    await expect(customer.locator(".help-row")).toHaveCount(3);

    await page.locator('[data-help-topic-add="connect"]').click();
    const editor = page.locator(".admin-document-editor");
    await editor.getByRole("textbox", { name: ru.admin_help_question }).fill("Где новости?");
    await editor.locator(".ProseMirror").fill("На нашем сайте");
    await editor.getByRole("combobox", { name: ru.admin_help_action, exact: true }).click();
    await page.getByRole("option", { name: ru.admin_help_action_link }).click();
    await editor.getByRole("textbox", { name: ru.admin_help_link_label }).fill("Новости");
    const url = editor.getByRole("textbox", { name: ru.admin_help_link_url });
    await url.fill("javascript:alert(1)");
    await editor.getByRole("button", { name: "Сохранить" }).click();
    await expect(editor.getByRole("alert")).toHaveText(ru.admin_help_link_url_invalid);
    await url.fill("https://example.test/news");
    await editor.getByRole("button", { name: "Сохранить" }).click();
    await expect(editor).toHaveCount(0);

    // At once, and after a reload too.
    await expect(customer.locator(".help-row")).toHaveCount(4);
    await customer.reload();
    await customer.locator(".help-row").filter({ hasText: "Где новости?" }).click();
    await customer.getByRole("button", { name: "Новости", exact: true }).click();
    await expect(customer).toHaveURL("https://example.test/news");
  });

  test("the form fits a low window and a phone", async ({ page }) => {
    for (const viewport of [
      { width: 1280, height: 640 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await page.locator('[data-help-topic-add="traffic"]').click();
      const editor = page.locator(".admin-document-editor");
      const save = editor.getByRole("button", { name: "Сохранить" });
      await expect(save).toBeInViewport({ ratio: 1 });
      const select = editor.getByRole("combobox", { name: ru.admin_help_action, exact: true });
      await select.click();
      const menu = (await page.locator(".admin-select-content").boundingBox())!;
      expect(menu.y).toBeGreaterThanOrEqual(0);
      expect(menu.y + menu.height).toBeLessThanOrEqual(viewport.height);
      await page.getByRole("option", { name: ru.wa_add_traffic, exact: true }).click();
      await expect(save).toBeInViewport({ ratio: 1 });
      if (viewport.width < 720) {
        const box = (await editor.boundingBox())!;
        expect([box.x, box.y, box.width, box.height]).toEqual([0, 0, 390, 844]);
      }
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      ).toBeLessThanOrEqual(0);
      await editor.getByRole("button", { name: "Отмена" }).click();
      await expect(editor).toHaveCount(0);
    }
  });

  test("hides an article, removes everything and adds the ready ones", async ({ page }) => {
    const slow = page.getByRole("switch", { name: /Низкая скорость/ });
    await slow.click();
    await expect(slow).not.toBeChecked();
    await saved(page, ({ articles }) => articles.some((article) => !article.enabled));
    await page.reload();
    await expect(slow).not.toBeChecked();

    for (let left = 8; left > 0; left -= 1) {
      await expect(page.locator(".help-article-row")).toHaveCount(left);
      await page.locator(".help-article-row button[title^='Редактировать']").first().click();
      await page.locator(".document-editor-delete").click();
      await page.locator(".admin-document-delete-dialog .admin-btn-danger").click();
      await expect(page.locator(".admin-document-editor")).toHaveCount(0);
    }
    for (let left = 4; left > 0; left -= 1) {
      await expect(page.locator(".help-topic-row")).toHaveCount(left);
      await page.locator(".help-topic-row button[title^='Удалить тему']").first().click();
    }
    await expect(page.getByText(ru.admin_help_empty, { exact: true })).toBeVisible();

    await expect(page.getByRole("button", { name: ru.admin_create_article_button })).toBeVisible();
    await page.getByRole("button", { name: ru.admin_help_starters_add }).click();
    await toast(page, "Добавлено 8 статей. Проверьте тексты и включите нужные.");
    await expect(page.locator(".help-article-row.is-hidden")).toHaveCount(8);
    await page.getByRole("button", { name: ru.admin_help_starters_add }).click();
    await toast(page, ru.admin_help_starters_none);
  });
});
