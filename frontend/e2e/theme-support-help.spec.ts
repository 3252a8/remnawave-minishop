import { expect, test, type Locator, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

// The help as a block of «Support» a theme arranges (layout.support): a topic and an
// article take the whole screen where the block is narrow and stand beside the topics
// where it is wide; a theme that does not arrange the screen keeps the core's.

const ru = JSON.parse(readFileSync("../locales/ru.json", "utf8")) as Record<string, string>;
const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 900 };
const CONNECT = '[data-help-topic="connect"]';
const INSTALL = '[data-help-article="how-to-connect"]';
const INSTALL_TITLE = ru.admin_help_starter_install_title;

type Support = {
  order?: string[];
  hidden?: string[];
  width?: Record<string, number>;
  variant?: Record<string, string>;
};

/** «Support» of the demo in a theme with this arrangement; `null` — without one. */
async function support(
  page: Page,
  layout: Support | null,
  { size = PHONE, path = "support", empty = false } = {}
) {
  await page.setViewportSize(size);
  await page.addInitScript(
    ({ entry, noHelp }) => {
      localStorage.setItem(
        "rw_webapp_theme_preview_v1",
        JSON.stringify({
          preview_key: "help",
          expires_at: Date.now() + 3_600_000,
          catalog: { default_theme: "help", themes: [entry] },
        })
      );
      if (noHelp)
        localStorage.setItem("minishop-demo-help", JSON.stringify({ topics: [], articles: [] }));
    },
    {
      entry: {
        key: "help",
        names: { ru: "Help" },
        enabled: true,
        tokens: {},
        looks: {},
        ...(layout && { layout: { support: layout } }),
      },
      noHelp: empty,
    }
  );
  await page.goto(`/demo/runtime/${path}?theme_preview=help`);
  await expect(page.locator(".support-screen")).toBeVisible();
}

const cell = (page: Page, block: string) => page.locator(`.screen-cell[data-block="${block}"]`);
const helpCard = (page: Page) => page.locator(".support-help-card");
const desk = (page: Page) => page.locator(".support-help-desk");
const back = (page: Page) => page.getByRole("button", { name: ru.wa_back, exact: true });
const write = (page: Page) => page.getByRole("button", { name: ru.wa_help_write });
const newRequest = (page: Page) => page.locator(".support-new-ticket-button");
const subject = (page: Page) => page.getByRole("textbox", { name: "Тема", exact: true });
const articleTitle = (page: Page) => page.getByRole("heading", { name: INSTALL_TITLE });

/** Where an element is on the page once the screen has slid in. */
async function box(locator: Locator) {
  await expect(locator).toBeVisible();
  await locator.evaluate((node) =>
    Promise.allSettled(
      node.ownerDocument
        .getAnimations()
        .filter(
          (item) =>
            item.effect instanceof KeyframeEffect &&
            item.effect.target?.contains(node) &&
            Number.isFinite(Number(item.effect.getComputedTiming().endTime))
        )
        .map((item) => item.finished)
    )
  );
  return (await locator.boundingBox())!;
}

test.describe("a theme that does not arrange «Support»", () => {
  test("keeps the core's screen on a phone and on a computer", async ({ page }) => {
    await support(page, null);
    await expect(helpCard(page).locator(".help-topic")).toHaveCount(4);
    await expect(page.locator(".screen-cell")).toHaveCount(0);
    // The demo's customer has open requests: they stand over the help.
    const list = page.locator(".support-list-card");
    expect((await box(list)).y).toBeLessThan((await box(helpCard(page))).y);
    await page.setViewportSize(DESKTOP);
    await expect(desk(page)).toBeVisible();
    expect((await box(list)).y).toBeLessThan((await box(desk(page))).y);
    await desk(page).locator(CONNECT).click();
    await desk(page).locator(INSTALL).click();
    await expect(desk(page).locator(".information-markdown")).toBeVisible();
    await expect(newRequest(page)).toBeVisible();
  });

  test("a view or a spacing alone leaves the open requests over the help", async ({ page }) => {
    await support(page, { variant: { list: "statuses" } });
    await expect(page.locator(".support-column")).toHaveCount(3);
    expect((await box(cell(page, "list"))).y).toBeLessThan((await box(cell(page, "help"))).y);
  });
});

test.describe("the help of a theme on a phone", () => {
  test("stands where the theme says and opens on the whole screen", async ({ page }) => {
    await support(page, { order: ["help", "list", "start"] });
    const [help, list, start] = [
      await box(cell(page, "help")),
      await box(cell(page, "list")),
      await box(cell(page, "start")),
    ];
    expect(help.y).toBeLessThan(list.y);
    expect(list.y).toBeLessThan(start.y);

    await page.locator(CONNECT).click();
    await expect(page).toHaveURL(/\/support\/topics\/connect/);
    await expect(page.locator(".screen-cell")).toHaveCount(0);
    await page.locator(INSTALL).click();
    await expect(articleTitle(page)).toBeVisible();
    await expect(page.locator(".information-markdown li").first()).toBeVisible();
    await back(page).click();
    await expect(page.locator(INSTALL)).toBeVisible();
    await back(page).click();
    await expect(page.locator(CONNECT)).toBeInViewport();
    await expect(page).toHaveURL(/\/support\?/);
  });

  test("back returns to the place, «To the help» to the block", async ({ page }) => {
    await support(page, { order: ["start", "list", "help"] });
    const topic = page.locator('[data-help-topic="traffic"]');
    await box(topic);
    await topic.evaluate((node) => node.scrollIntoView({ block: "center" }));
    const before = await page.evaluate(() => window.scrollY);
    expect(before).toBeGreaterThan(100);
    await topic.click();
    await expect(page.locator('[data-help-article="slow-connection"]')).toBeInViewport();
    expect(await page.evaluate(() => window.scrollY)).toBe(0);
    await back(page).click();
    await expect(topic).toBeInViewport();
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(before);

    await topic.click();
    await page.locator('[data-help-article="slow-connection"]').click();
    await page.getByRole("button", { name: ru.wa_help_helped }).click();
    await page.getByRole("button", { name: ru.wa_help_back }).click();
    await expect(helpCard(page).getByRole("textbox")).toBeInViewport();
  });

  test("an article fills in a new request and is offered while one is written", async ({
    page,
  }) => {
    await support(page, { order: ["help", "start", "list"] }, { path: "support/new" });
    await subject(page).fill("не открываются сайты");
    await page.locator("[data-help-suggestions] .help-row").first().click();
    await expect(page).toHaveURL(/\/support\/help\/sites-do-not-open/);
    await page.goBack();
    await expect(subject(page)).toHaveValue("не открываются сайты");
    await subject(page).fill("");

    await page.goto("/demo/runtime/support/help/how-to-connect?theme_preview=help");
    await write(page).click();
    await expect(subject(page)).toHaveValue(INSTALL_TITLE);
    await expect(page.locator("[data-help-note]")).toBeVisible();
    await page.locator(".ProseMirror").fill("Не вышло");
    await page.locator(".ticket-composer-send").click();
    await expect(page.locator(".support-ticket-screen")).toContainText(INSTALL_TITLE);
  });
});

test.describe("the help of a theme on a computer", () => {
  test("a narrow block is a phone's: an article takes the whole screen", async ({ page }) => {
    const layout = { order: ["start", "list", "help"], width: { list: 4, help: 2 } };
    await support(page, layout, { size: DESKTOP });
    await expect(helpCard(page).locator(".help-topic")).toHaveCount(4);
    await expect(desk(page)).toHaveCount(0);
    const [list, help] = [await box(cell(page, "list")), await box(cell(page, "help"))];
    expect(Math.abs(list.y - help.y)).toBeLessThan(2);
    await page.locator(CONNECT).click();
    await page.locator(INSTALL).click();
    await expect(articleTitle(page)).toBeVisible();
    await expect(page.locator(".screen-cell")).toHaveCount(0);
    await write(page).click();
    await expect(page.locator(".support-screen--create")).toBeVisible();
    await expect(page.locator("[data-help-note]")).toBeVisible();

    // The same by a link: the block is measured though it is not what is shown.
    await page.goto("/demo/runtime/support/help/how-to-connect?theme_preview=help");
    await expect(articleTitle(page)).toBeVisible();
    await expect(page.locator(".screen-cell")).toHaveCount(0);
    await expect(articleTitle(page)).toBeFocused();
    await back(page).click();
    await back(page).click();
    await expect(helpCard(page)).toBeInViewport();
  });

  test("a wide block has the topics beside the article, in its own place", async ({ page }) => {
    await support(page, { order: ["start", "list", "help"] }, { size: DESKTOP });
    await expect(desk(page)).toBeVisible();
    await expect(helpCard(page)).toHaveCount(0);
    expect((await box(cell(page, "list"))).y).toBeLessThan((await box(cell(page, "help"))).y);
    const pane = desk(page).locator(".help-desk-pane");
    await desk(page).locator(CONNECT).click();
    await desk(page).locator(INSTALL).click();
    await expect(pane.locator(".information-markdown")).toBeVisible();
    await expect(cell(page, "list")).toBeAttached();
    await expect(desk(page).locator(".help-desk-topic")).toHaveCount(4);
    await expect(articleTitle(page)).toBeInViewport();
    await pane.getByRole("button", { name: "Подключение" }).click();
    await expect(pane.locator(INSTALL)).toBeVisible();

    // A new request opens in the desk too, and the desk comes into sight.
    await page.evaluate(() => window.scrollTo(0, 0));
    await newRequest(page).click();
    await expect(pane.locator(".support-create-panel")).toBeInViewport();
    await expect(subject(page)).toBeInViewport();

    // An article opened by its address is in sight, wherever the theme has put the block.
    await support(
      page,
      { order: ["start", "list", "chat", "help"] },
      { size: DESKTOP, path: "support/help/how-to-connect" }
    );
    await expect(pane.locator(".information-markdown")).toBeVisible();
    await expect(articleTitle(page)).toBeInViewport();
    expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(300);
  });

  test("the view follows the width the block has, also while an article is open", async ({
    page,
  }) => {
    const layout = { order: ["help", "list", "start"], width: { help: 4, list: 2 } };
    // Two thirds of a wide screen are enough for two columns, of a small one they are not.
    await support(page, layout, { size: { width: 1600, height: 900 } });
    await expect(desk(page)).toBeVisible();
    await page.setViewportSize({ width: 1100, height: 900 });
    await expect(desk(page)).toHaveCount(0);
    await page.locator(CONNECT).click();
    await page.locator(INSTALL).click();
    await expect(page.locator(".screen-cell")).toHaveCount(0);
    await page.setViewportSize({ width: 1600, height: 900 });
    await expect(desk(page).locator(".information-markdown")).toBeVisible();
    // The whole row is enough on the smallest computer.
    await support(page, { order: ["help", "list"] }, { size: { width: 1024, height: 768 } });
    await expect(desk(page)).toBeVisible();
  });

  test("beside a taller block the help ends level with it", async ({ page }) => {
    const layout = { order: ["help", "list", "start"], width: { help: 4, list: 2 } };
    await support(page, layout, { size: { width: 1600, height: 900 } });
    const bottom = async (locator: Locator) => {
      const { y, height } = await box(locator);
      return y + height;
    };
    const list = page.locator(".support-list-card");
    expect(Math.abs((await bottom(desk(page))) - (await bottom(list)))).toBeLessThan(2);
  });
});

for (const [device, size] of [
  ["a phone", PHONE],
  ["a computer", DESKTOP],
] as const) {
  test(`a hidden help leaves its articles to links and suggestions on ${device}`, async ({
    page,
  }) => {
    await support(page, { order: ["start", "list"], hidden: ["help"] }, { size });
    await expect(page.locator(".ticket-card").first()).toBeVisible();
    await expect(cell(page, "help")).toHaveCount(0);
    await expect(page.locator("[data-help-topic]")).toHaveCount(0);
    await newRequest(page).click();
    await subject(page).fill("не открываются сайты");
    await page.locator("[data-help-suggestions] .help-row").first().click();
    await expect(page.getByRole("button", { name: ru.wa_help_helped })).toBeVisible();
    await expect(page.locator(".screen-cell")).toHaveCount(0);
  });

  test(`a shop without articles has no place for the help on ${device}`, async ({ page }) => {
    const layout = { order: ["start", "help", "list"] };
    await support(page, layout, { size, empty: true });
    await expect(page.locator(".ticket-card").first()).toBeVisible();
    await expect(page.locator("[data-part='support.help']")).toHaveCount(0);
    const [start, list] = [await box(cell(page, "start")), await box(cell(page, "list"))];
    expect(Math.round(list.y - start.y - start.height)).toBe(12);
    // A neighbour in the row takes the whole of it.
    await support(
      page,
      { order: ["start", "help", "list"], width: { help: 3, list: 3 } },
      { size, empty: true }
    );
    await expect(page.locator(".ticket-card").first()).toBeVisible();
    const [wide, row] = [await box(cell(page, "list")), await box(cell(page, "start"))];
    expect(Math.abs(wide.width - row.width)).toBeLessThan(2);
  });

  test(`a request from an article opens in the block of the conversation on ${device}`, async ({
    page,
  }) => {
    const layout = {
      order: ["start", "help", "list", "chat"],
      variant: { list: "statuses" },
    };
    await support(page, layout, { size });
    const chat = page.locator(".support-chat");
    await expect(chat).toContainText("Профиль подключения");
    await page.locator(CONNECT).click();
    await page.locator(INSTALL).click();
    await write(page).click();
    await expect(page.locator("[data-help-note]")).toBeVisible();
    await page.locator(".support-create-panel .ProseMirror").fill("Не вышло");
    await page.locator(".support-create-panel .ticket-composer-send").click();
    await expect(chat.locator("h2")).toContainText(INSTALL_TITLE);
    await expect(chat).toBeInViewport();
    await expect(page.locator(".support-create-panel")).toHaveCount(0);
    // Every state is in the columns again, not the open requests alone.
    await expect(page.locator('.support-column[data-column="waiting"]')).toContainText(
      INSTALL_TITLE
    );
  });
}

test.describe("the help in the theme editor", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("is in the preview, and reading it leaves the editor where it was", async ({ page }) => {
    await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
    await page.getByRole("button", { name: /^Настроить «По умолчанию»/ }).click();
    const step = (name: string) => page.locator(`.cb-rail-item[data-step="${name}"]`);
    await step("support").click();
    const editor = page.locator(".cb-editor");
    await expect(editor).toContainText("«Документы»");
    const app = page.frameLocator(".theme-preview-frame");
    await expect(app.locator(".help-topic")).toHaveCount(4);

    await app.locator(CONNECT).click();
    await app.locator(INSTALL).click();
    await expect(app.locator(".information-markdown")).toBeVisible();
    await expect(editor).toHaveAttribute("data-step", "support");
    await expect(step("support").locator(".is-changed")).toHaveCount(0);

    // Hidden in the editor: the article stays open, the screen has no help.
    const row = page.locator('[data-section="screen-order"] .cb-blocks-row[data-block="help"]');
    await row.getByRole("button", { name: "Скрыть блок «Справка»" }).click();
    await expect(step("support").locator(".is-changed")).toHaveCount(1);
    await expect(app.locator(".information-markdown")).toBeVisible();
    // The section of the editor opens at its start again.
    await step("devices").click();
    await expect(app.locator("html")).toHaveAttribute("data-screen", "devices");
    await step("support").click();
    await expect(app.locator('.screen-cell[data-block="list"]')).toBeVisible();
    await expect(app.locator("[data-help-topic]")).toHaveCount(0);
    await row.getByRole("button", { name: "Показать блок «Справка»" }).click();
    await expect(app.locator(".help-topic")).toHaveCount(4);
  });
});
