import { expect, test, type FrameLocator, type Page } from "@playwright/test";
import { SCREEN_PRESETS } from "../src/lib/admin/themeScreenPresets";
import { brokenWords, drawDraft, openPreview, still, type Draft } from "./theme-cabinet-preview";

// The views of «Settings» a theme chooses (webapp/settings): every width and state of a
// customer keeps the words whole and apart; the switches save, go back when the server
// refuses, and work from the keyboard; what is said is true of the customer.

const SMALL = { width: 320, height: 900 };
const PHONE = { width: 390, height: 900 };
const TABLET = { width: 768, height: 1000 };
const COMPUTER = { width: 1280, height: 900 };

type Block = { type: string; [setting: string]: unknown };
const draft = (
  blocks: readonly Block[],
  desktop?: readonly Block[],
  extra: object = {}
): Draft => ({
  screens: {
    cabinet: { settings: { blocks, ...(desktop ? { desktop: { blocks: desktop } } : {}) } },
  },
  ...extra,
});
const preset = (id: string, extra: object = {}): Draft => {
  const { blocks, desktop } = SCREEN_PRESETS.settings.find((item) => item.id === id)!;
  return draft(blocks as Block[], desktop as Block[] | undefined, extra);
};
const VIEWS = ["panel", "pass", "channels"] as const;
const open = (page: Page, size: typeof PHONE, address: string) =>
  openPreview(page, size, `app/?mock=theme-home&${address}&`);

async function cabinet(page: Page, own: Draft, options: object = {}): Promise<FrameLocator> {
  const app = await drawDraft(page, own, { screen: "settings", ...options });
  await expect(app.locator(".screen-grid")).toBeVisible();
  await app.locator(".app-shell").evaluate(still);
  return app;
}

/** What is wrong on the screen: words over each other, past their card, under a mark or a button. */
function flaws(root: HTMLElement | SVGElement): string[] {
  const found = new Set<string>();
  type Line = { text: string; node: Element; box: DOMRect };
  const lines: Line[] = [];
  const shown = (node: Element) => node.checkVisibility() && !node.closest(".sr-only");
  const cut = (node: Element) => {
    const style = getComputedStyle(node);
    return style.textOverflow === "ellipsis" && style.overflowX === "hidden";
  };
  const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const node = text.parentElement!;
    const words = text.textContent!.trim();
    if (!words || !shown(node)) continue;
    const card = (node.closest(".card, .btn, .settings-row-admin") ?? root).getBoundingClientRect();
    const range = document.createRange();
    range.selectNodeContents(text);
    const letters = parseFloat(getComputedStyle(node).fontSize) * 0.8;
    // A name too long for its place ends with an ellipsis: its place is its box.
    const own = cut(node) ? node.getBoundingClientRect() : null;
    for (const rect of range.getClientRects()) {
      if (rect.width < 1) continue;
      const [left, right] = own
        ? [Math.max(rect.left, own.left), Math.min(rect.right, own.right)]
        : [rect.left, rect.right];
      const middle = (rect.top + rect.bottom) / 2;
      const box = new DOMRect(left, middle - letters / 2, right - left, letters);
      lines.push({ text: words.slice(0, 30), node, box });
      if (box.left < card.left + 3 || box.right > card.right - 3 || box.bottom > card.bottom - 2)
        found.add(`past the card: ${words.slice(0, 30)}`);
    }
  }
  const over = (a: DOMRect, b: DOMRect, by = 1) =>
    Math.min(a.right, b.right) - Math.max(a.left, b.left) > by &&
    Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > by;
  for (const [index, one] of lines.entries())
    for (const two of lines.slice(index + 1))
      if (one.node !== two.node && over(one.box, two.box))
        found.add(`over each other: ${one.text} / ${two.text}`);
  const marks = [
    ...root.querySelectorAll(
      ".settings-way, .settings-mark, .settings-balance, .settings-segments > button, " +
        "[role=switch], .settings-values svg, .settings-fact > svg, .attention-dot-inline"
    ),
  ].filter(shown);
  for (const [index, mark] of marks.entries()) {
    const box = mark.getBoundingClientRect();
    for (const line of lines)
      if (!mark.contains(line.node) && over(line.box, box)) found.add(`under a mark: ${line.text}`);
    for (const other of marks.slice(index + 1))
      if (
        !mark.contains(other) &&
        !other.contains(mark) &&
        over(box, other.getBoundingClientRect())
      )
        found.add(`marks over each other: ${mark.className} / ${other.className}`);
  }
  if (document.documentElement.scrollWidth > innerWidth) found.add("wider than the screen");
  return [...found];
}

const clean = async (app: FrameLocator, what: string) => {
  const grid = app.locator(".screen-grid");
  await expect.poll(() => grid.evaluate(flaws), { message: what }).toEqual([]);
  // An address and a name of one long word have no place to break at.
  const long = /konstantin/i;
  expect(
    (await grid.evaluate(brokenWords)).filter((word) => !long.test(word)),
    what
  ).toEqual([]);
};

const STATES = ["ways", "bare", "email", "telegram", "long"];
for (const state of STATES)
  for (const language of ["ru", "en"])
    test(`words whole and apart in every width: ${state}, ${language}`, async ({ page }) => {
      test.setTimeout(150_000);
      await open(page, PHONE, `settings_demo=${state}&lang=${language}`);
      for (const size of [SMALL, PHONE, TABLET, COMPUTER]) {
        await page.setViewportSize(size);
        for (const id of VIEWS) await clean(await cabinet(page, preset(id)), `${id} ${size.width}`);
      }
      // Half a row and a third of a computer's, beside another block.
      const beside = (type: string) => ({ type: type === "profile" ? "general" : "profile" });
      for (const [width, other] of [
        [3, 3],
        [2, 4],
      ])
        for (const [type, variant] of [
          ["profile", "line"],
          ["profile", "pass"],
          ["account", "panel"],
          ["account", "values"],
          ["account", "channels"],
          ["look", "scenes"],
          ["look", "switches"],
          ["menu", "showcase"],
          ["general", "foot"],
        ]) {
          const own = draft([
            { type, variant, width },
            { ...beside(type), width: other },
          ]);
          const app = await cabinet(page, own);
          const cell = app.locator(`.screen-cell[data-block="${type}"]`);
          if (!(await cell.isVisible())) continue;
          const row = (await app.locator(".screen-grid").boundingBox())!.width;
          expect((await cell.boundingBox())!.width / row).toBeLessThan(0.51);
          await expect
            .poll(() => cell.evaluate(flaws), { message: `${type}.${variant} ${width}` })
            .toEqual([]);
        }
      // Half a phone: the profile alone may be so narrow.
      await page.setViewportSize(PHONE);
      for (const variant of ["line", "pass"]) {
        const own = draft([{ type: "profile", variant, phone_width: 3 }, { type: "general" }]);
        await clean(await cabinet(page, own), `half a phone: ${variant}`);
      }
    });

test("the looks of Windows 95 and ASCII, glass in both schemes", async ({ page }) => {
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  const glass = { style: { material: { kind: "crystal" }, background: { kind: "shapes" } } };
  for (const extra of [{ based_on: "windows95" }, { based_on: "ascii" }, glass])
    for (const variant of ["dark", "light"])
      for (const id of VIEWS)
        await clean(
          await cabinet(page, preset(id, extra), { variant }),
          `${id} ${JSON.stringify(extra)} ${variant}`
        );
});

// The same on every computer: a letter of a monospaced face is as wide everywhere.
test("a wide font of the theme keeps the words whole", async ({ page }) => {
  test.setTimeout(120_000);
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  const style = { type: { ui: "mono", display: "mono" } };
  for (const size of [SMALL, PHONE, TABLET, COMPUTER]) {
    await page.setViewportSize(size);
    for (const based_on of ["dark", "windows95"])
      for (const id of VIEWS)
        await clean(
          await cabinet(page, preset(id, { based_on, style })),
          `${id} ${based_on} ${size.width}`
        );
  }
});

test("a mark on the accent reads in every look", async ({ page }) => {
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  for (const based_on of ["dark", "windows95", "ascii"])
    for (const variant of ["dark", "light"]) {
      const app = await cabinet(page, preset("panel", { based_on }), { variant });
      for (const mark of [
        ".settings-mark[data-on]",
        ".settings-way > i",
        ".settings-scene-frame > b",
      ]) {
        const [ground, ink] = await app
          .locator(mark)
          .first()
          .evaluate((node) => [
            getComputedStyle(node).backgroundColor,
            getComputedStyle(node.querySelector("svg")!).color,
          ]);
        expect(ink, `${based_on} ${variant} ${mark}`).not.toBe(ground);
      }
      // The pictures of the modes are in the colours of their own scheme, whichever is on.
      const [dark, light] = await app
        .locator(".settings-scene-frame:not([data-mode=auto]) > .settings-scene")
        .evaluateAll((scenes) =>
          scenes.map((scene) => {
            const parts = getComputedStyle(scene).backgroundColor.match(/[\d.]+/g)!;
            return parts.slice(0, 3).reduce((sum, part) => sum + Number(part), 0);
          })
        );
      expect(dark, `${based_on} ${variant}`).toBeLessThan(light - 100);
    }
});

test("without a view of the theme the screen is the core's own", async ({ page }) => {
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  // The blocks in the core's order, and the same said in a list: one card with the language.
  for (const own of [{}, draft([{ type: "profile" }]), preset("list")]) {
    const app = await cabinet(page, own).catch(async () => {
      const bare = page.frameLocator("iframe");
      await expect(bare.locator(".settings-row-language").first()).toBeVisible();
      return bare;
    });
    const group = app.locator('[data-part="settings.group"]', {
      has: app.locator(".settings-row-logout"),
    });
    await expect(group.locator(".settings-row-language")).toHaveCount(2);
    await expect(app.locator(".settings-tile, .settings-value-row, .settings-foot")).toHaveCount(0);
  }
  // Moved apart, the language and the mode are a card of their own.
  const apart = draft([{ type: "look" }, { type: "general" }]);
  const app = await cabinet(page, apart);
  await expect(app.locator('[data-block="look"] .settings-row-language')).toHaveCount(2);
  await expect(app.locator('[data-block="general"] .settings-row-language')).toHaveCount(0);
});

const advice = (app: FrameLocator) => app.locator(".settings-tile--ways .settings-fact");

test("the email is advised only by a shop that signs in by email", async ({ page }) => {
  await open(page, PHONE, "settings_demo=bare&lang=ru");
  let app = await cabinet(page, preset("panel"));
  await expect(advice(app)).toHaveText("Привяжите почту: Telegram бывает недоступен");
  app = await cabinet(page, preset("pass"));
  await expect(app.locator('.screen-grid [data-webapp-action="open-security"]')).toContainText(
    "Привяжите почту"
  );
  await expect(app.locator(".settings-pass-strip")).toHaveText("Подписки нет");
  await open(page, PHONE, "settings_demo=telegram&lang=ru");
  app = await cabinet(page, preset("panel"));
  await expect(app.locator(".settings-tile--ways")).toContainText("1 способ входа");
  await expect(advice(app)).toHaveCount(0);
  // No choice of the notifications: nothing says where they go, the plan takes the row.
  await expect(app.locator(".settings-tile--notify")).toHaveCount(0);
  app = await cabinet(page, preset("channels"));
  await expect(app.locator(".settings-channel")).toHaveCount(1);
  await expect(app.getByRole("switch")).toHaveCount(0);
  await expect(app.locator(".screen-grid")).not.toContainText("почт", { ignoreCase: true });
});

test("the plan and the payments are named by both, the end only once with a pass", async ({
  page,
}) => {
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  let app = await cabinet(page, preset("panel"));
  const tile = app.locator(".settings-tile--plan");
  await expect(tile.getByRole("button")).toHaveText("Подписка и платежи");
  await expect(tile).toContainText(/Подписка до\s*15\sмая 2037/);
  app = await cabinet(page, preset("pass"));
  await expect(app.locator(".settings-pass-strip")).toContainText(/до 15\sмая\s2037/);
  const row = app.locator('.screen-grid [data-webapp-action="open-payment-history"]');
  await expect(row).toContainText("Подписка и платежи");
  await expect(row).not.toContainText("2037");
  await row.click();
  await expect(app.locator(".payment-history-screen")).toBeVisible();
});

test("on a small phone the balance goes under the name, the address is whole", async ({ page }) => {
  await open(page, SMALL, "settings_demo=email&lang=ru");
  const app = await cabinet(page, preset("panel"));
  const name = app.locator(".settings-line-who > strong");
  await expect(name).toHaveText("3252a8@proton.me");
  expect(await name.evaluate((node) => node.scrollWidth - node.clientWidth)).toBeLessThan(1);
  const [who, money] = [
    (await app.locator(".settings-line-who").boundingBox())!,
    (await app.locator(".settings-balance").boundingBox())!,
  ];
  expect(money.y).toBeGreaterThan(who.y + who.height);
});

test("a switch saves; refused, it goes back and says so", async ({ page }) => {
  for (const refused of [false, true]) {
    await open(page, PHONE, `settings_demo=ways&lang=ru${refused ? "&settings_save=failed" : ""}`);
    const app = await cabinet(page, preset("channels"));
    const news = app.getByRole("switch", { name: "Почта: Новости" });
    const before = await news.getAttribute("aria-checked");
    const after = before === "true" ? "false" : "true";
    // From the keyboard, and the switch keeps the focus.
    await news.focus();
    await page.keyboard.press("Space");
    const error = app.getByRole("alert").filter({ hasText: "Не удалось сохранить" });
    await expect(error).toHaveCount(refused ? 1 : 0);
    await expect(news).toHaveAttribute("aria-checked", refused ? before! : after);
    await expect(news).toBeFocused();
    if (refused) continue;
    // The panel of the same customer says what was saved.
    const panel = await cabinet(page, preset("panel"));
    await expect(panel.locator(".settings-tile--notify")).toContainText(
      after === "true" ? "Почта: включены" : "Почта: выключены"
    );
  }
});

test("a press while a change is being saved changes nothing", async ({ page }) => {
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  const app = await cabinet(page, preset("channels"));
  const frame = page.frames()[1];
  const [mail, bot] = [
    app.getByRole("switch", { name: "Почта: Новости" }),
    app.getByRole("switch", { name: "Telegram: Новости" }),
  ];
  const before = [
    await mail.getAttribute("aria-checked"),
    await bot.getAttribute("aria-checked"),
  ] as string[];
  // Three presses in one task: the first is being saved during the other two.
  await frame.evaluate(() => {
    const find = (name: string) =>
      document.querySelector<HTMLElement>(`[role="switch"][aria-label="${name}"]`)!;
    find("Почта: Новости").click();
    find("Почта: Новости").click();
    find("Telegram: Новости").click();
  });
  await expect(mail).not.toHaveAttribute("aria-busy", "true");
  await expect(mail).toHaveAttribute("aria-checked", before[0] === "true" ? "false" : "true");
  await expect(bot).toHaveAttribute("aria-checked", before[1]);
});

// Windows 95 opens in the light scheme, ASCII in the dark one; the device says the opposite.
for (const [theme, opens, other, shown, next] of [
  ["windows95", "light", "dark", "Светлый", "Тёмный"],
  ["ascii", "dark", "light", "Тёмный", "Светлый"],
] as const) {
  test(`without a choice the cabinet opens as the theme does: ${theme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: other });
    const address = `/demo/runtime/settings?mock=${theme}&lang=ru`;
    const mode = page.locator(".theme-select-trigger");
    await page.goto(address);
    await expect(page.locator(`.app-shell.theme-variant-${opens}`)).toBeVisible();
    await expect(mode).toContainText(shown);
    await mode.click();
    await page.getByRole("option", { name: next }).click();
    await expect(page.locator(`.app-shell.theme-variant-${other}`)).toBeVisible();
    await expect(mode).toContainText(next);
    // The choice is the customer's: it is there the next time.
    await page.goto(address);
    await expect(page.locator(`.app-shell.theme-variant-${other}`)).toBeVisible();
  });
}

test("the mode and the language are radio groups with names and arrows", async ({ page }) => {
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  for (const id of ["panel", "pass"]) {
    const app = await cabinet(page, preset(id));
    const mode = app.getByRole("radiogroup", { name: "Режим темы" });
    await expect(mode.getByRole("radio")).toHaveCount(3);
    await expect(mode.getByRole("radio", { name: "Тёмный" })).toHaveAttribute(
      "aria-checked",
      "true"
    );
    await mode.getByRole("radio", { name: "Тёмный" }).focus();
    await page.keyboard.press("ArrowRight");
    await expect(mode.getByRole("radio", { name: "Светлый" })).toHaveAttribute(
      "aria-checked",
      "true"
    );
    await expect(mode.getByRole("radio", { name: "Светлый" })).toBeFocused();
    await page.keyboard.press("ArrowLeft");
    const language = app.getByRole("radiogroup", { name: "Выбор языка" });
    await expect(language.getByRole("radio", { name: "Русский" })).toHaveAttribute(
      "aria-checked",
      "true"
    );
  }
  const app = page.frameLocator("iframe");
  await app.getByRole("radio", { name: "English" }).click();
  await expect(app.getByRole("radiogroup", { name: "Language" })).toBeVisible();
});

test("one that is not linked offers to link it, the shop's buttons and the foot open", async ({
  page,
}) => {
  await open(page, PHONE, "settings_demo=bare&lang=ru");
  let app = await cabinet(page, preset("channels"));
  await expect(app.locator('.settings-channel[data-channel="email"]')).toContainText(
    "Войдёте, даже если Telegram не откроется"
  );
  // No buttons of the shop: they take no row.
  await expect(app.locator('.screen-cell[data-block="menu"]')).toBeHidden();
  await app.locator('[data-webapp-action="link-email"]').click();
  await expect(app.getByRole("dialog")).toBeVisible();
  await open(page, PHONE, "settings_demo=ways&lang=ru");
  app = await cabinet(page, preset("panel"));
  await expect(app.locator(".settings-shop")).toHaveCount(3);
  await expect(app.locator(".settings-foot-links button")).toHaveCount(3);
  await app.locator('[data-webapp-action="open-partner-program"]').click();
  await expect(app.locator(".settings-foot")).toHaveCount(0);
  // A customer outside the partner programme has two of them.
  await open(page, PHONE, "settings_demo=ways&lang=ru&settings_partner=off");
  app = await cabinet(page, preset("panel"));
  await expect(app.locator(".settings-foot-links button")).toHaveCount(2);
});

test("the pass is as high as the rows beside it on a computer", async ({ page }) => {
  await open(page, COMPUTER, "settings_demo=ways&lang=ru");
  const app = await cabinet(page, preset("pass"));
  const [pass, rows] = [
    (await app.locator(".settings-pass").boundingBox())!,
    (await app.locator(".settings-values").first().boundingBox())!,
  ];
  expect(Math.abs(pass.y - rows.y)).toBeLessThan(1);
  expect(Math.abs(pass.height - rows.height)).toBeLessThan(2);
  expect(rows.x).toBeGreaterThan(pass.x + pass.width);
});
