import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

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
    await route.fulfill({ json });
  });
  return { requests, created, errors };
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
    await page.getByRole("button", { name: ru.wa_help_ticket_note_remove }).click();
    await expect(subject).toHaveValue("Не могу продлить подписку");
    await page.locator(".ticket-composer-send").click();
    await expect(page).toHaveURL(/\/support\/7/);
    expect(created[0].help_article).toBeNull();
  });

  test("opens a shared article, thanks and returns to the help", async ({ page }) => {
    await openShop(page);
    await page.goto("/demo/runtime/support/help/guides/install");
    await expect(page.getByRole("heading", { name: "Как подключиться" })).toBeVisible();
    await expect(page.locator('[data-help-action="install"]')).toHaveText(
      ru.wa_install_and_configure
    );
    // There is nothing behind a shared link, so back leads to the topic.
    await page.getByRole("button", { name: ru.wa_back, exact: true }).click();
    await expect(page).toHaveURL(/\/support\/topics\/connect/);
    await page.locator('[data-help-article="guides/install"]').click();
    await page.getByRole("button", { name: ru.wa_help_helped }).click();
    await expect(page.getByText(ru.wa_help_thanks)).toBeVisible();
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
        const help = await page.evaluate(() => sessionStorage.getItem("minishop-demo-help"));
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

    await page.locator('[data-admin-action="create-document"]').click();
    const editor = page.locator(".admin-document-editor");
    await editor.getByRole("textbox", { name: "Название" }).fill("Настройка роутера");
    await expect(editor.getByRole("textbox", { name: "Часть URL" })).toHaveValue(
      "nastroyka-routera"
    );
    const inHelp = editor.getByRole("checkbox", { name: ru.admin_help_show });
    await expect(inHelp).toBeChecked();
    await expect(editor.getByRole("spinbutton")).toHaveCount(0);
    await inHelp.click();
    await expect(editor.getByRole("spinbutton")).toHaveCount(1);
    await inHelp.click();
    await editor.getByRole("combobox", { name: ru.admin_help_topic }).click();
    await page.getByRole("option", { name: "Роутеры" }).click();
    await editor.getByRole("combobox", { name: ru.admin_help_action, exact: true }).click();
    await page.getByRole("option", { name: ru.admin_help_action_payments }).click();
    await editor.locator(".ProseMirror").fill("Откройте настройки роутера");
    await editor.getByRole("button", { name: ru.admin_documents_format_steps }).click();
    await expect(editor.locator(".ProseMirror ol > li")).toHaveCount(1);
    await editor.getByRole("button", { name: "Сохранить" }).click();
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
    await page.getByRole("button", { name: "Поддержка", exact: true }).first().click();
    await page.locator(".support-inbox-row").filter({ hasText: "Настройка роутера" }).click();
    await expect(page).toHaveURL(new RegExp(`/admin/support/${id}`));
    const link = page.locator(".support-help-article");
    await expect(link).toHaveText(/Пришли из статьи:\s*Настройка роутера/);
    await expect(link).toHaveAttribute("href", "/demo/runtime/nastroyka-routera");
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

    await page.getByRole("button", { name: ru.admin_help_starters_add }).click();
    await toast(page, "Добавлено 8 статей. Проверьте тексты и включите нужные.");
    await expect(page.locator(".help-article-row.is-hidden")).toHaveCount(8);
    await page.getByRole("button", { name: ru.admin_help_starters_add }).click();
    await toast(page, ru.admin_help_starters_none);
  });
});
