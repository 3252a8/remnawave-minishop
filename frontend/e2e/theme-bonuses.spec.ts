import { expect, test, type FrameLocator, type Page } from "@playwright/test";
import { emptyFloor } from "./empty-floor";
import { drawDraft, openPreview, still, type Draft } from "./theme-cabinet-preview";

// The views of «Bonuses» a theme chooses (webapp/bonuses, webapp/gifts): a card speaks in
// groups, and what is of different kinds stands clear of each other — in every width of the
// block, in every state of the customer and with long words.

const SMALL = { width: 320, height: 900 };
const PHONE = { width: 390, height: 900 };
const COMPUTER = { width: 1280, height: 900 };

type Block = { type: string; [setting: string]: unknown };
const bonuses = (blocks: Block[], extra: object = {}): Draft => ({
  screens: { cabinet: { bonuses: { blocks, ...extra } } },
});
const REFERRALS = ["offer", "road", "invite"];
/** Every view once, in blocks of `width` of a computer's row. */
const sets = (width: number): Block[][] => [
  [
    { type: "referrals", variant: "offer", width },
    { type: "gifts", variant: "box", width },
    { type: "codes", variant: "ticket", width },
  ],
  [
    { type: "referrals", variant: "road", width },
    { type: "gifts", variant: "line", width },
    { type: "codes", variant: "line", width },
  ],
  [{ type: "gifts" }, { type: "codes" }, { type: "referrals", variant: "invite", width }],
];
/** In the year of the sample gifts: from the next one on their dates are written with the year. */
const SAMPLE_DAY = new Date("2026-12-30T12:00:00Z");
const open = async (page: Page, size: typeof PHONE, address = "") => {
  await page.clock.setFixedTime(SAMPLE_DAY);
  await openPreview(page, size, `app/?${address && `${address}&`}`);
};
const cabinet = (page: Page, draft: Draft, options: object = {}) =>
  drawDraft(page, draft, { screen: "invite", ...options });

/** What is wrong with the views on the screen: groups too close, lines over lines, cut words. */
function crowded(root: HTMLElement | SVGElement): string[] {
  const found = new Set<string>();
  const name = (node: Element) =>
    `${node.closest("[data-view]")?.getAttribute("data-view") ?? ""} ${node.getAttribute("data-group") ?? node.className}`;
  const shown = (node: Element) =>
    node.checkVisibility() && node.getBoundingClientRect().height > 1;
  for (const sheet of root.querySelectorAll(".bonus-sheet")) {
    const groups = [...sheet.querySelectorAll("[data-group]")].filter(shown);
    for (const [index, group] of groups.entries()) {
      const next = groups[index + 1];
      if (!next || next.contains(group) || group.contains(next)) continue;
      const [one, two] = [group.getBoundingClientRect(), next.getBoundingClientRect()];
      // Side by side on a computer.
      if (two.top < one.bottom - 1 && (two.left >= one.right || two.right <= one.left)) continue;
      const style = getComputedStyle(next);
      const ruled = parseFloat(style.borderTopWidth) > 0;
      const clear = two.top - one.bottom;
      const least = 14;
      if (clear < least) found.add(`${name(group)} | ${name(next)}: ${clear.toFixed(1)} px`);
      if (ruled && !next.matches("ul") && parseFloat(style.paddingTop) < 8)
        found.add(`${name(next)}: the line lies on the words`);
    }
  }
  // Every line of words on the screen, by the element that says it.
  type Line = { text: string; box: DOMRect; node: Element };
  const lines: Line[] = [];
  const views = "[data-view], .referral-letter, .code-ticket, .code-torn";
  for (const view of root.querySelectorAll(views)) {
    const card = (view.closest(".card") ?? view).getBoundingClientRect();
    const texts = document.createTreeWalker(view, NodeFilter.SHOW_TEXT);
    for (let text = texts.nextNode(); text; text = texts.nextNode()) {
      const parent = text.parentElement!;
      if (!text.textContent!.trim() || !shown(parent) || parent.closest(".sr-only, svg")) continue;
      const range = document.createRange();
      range.selectNodeContents(text);
      const letters = parseFloat(getComputedStyle(parent).fontSize) * 0.95;
      for (const rect of range.getClientRects()) {
        if (rect.width < 1) continue;
        // The letters of the line: the box of a large font is a third taller than they are.
        const middle = (rect.top + rect.bottom) / 2;
        const box = new DOMRect(rect.left, middle - letters / 2, rect.width, letters);
        lines.push({ text: text.textContent!.trim().slice(0, 28), box, node: parent });
        if (box.left < card.left + 3 || box.right > card.right - 3)
          found.add(`past the card: ${text.textContent!.trim()}`);
      }
      for (const word of text.textContent!.matchAll(/[^\s\-–—/.@:]+/g)) {
        if (/[@.]/.test(text.textContent!) && parent.closest(".gift-box-mail")) continue;
        range.setStart(text, word.index);
        range.setEnd(text, word.index + word[0].length);
        const rows = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
        if (new Set(rows.map((rect) => Math.round(rect.top / 4))).size > 1)
          found.add(`broken: ${word[0]}`);
      }
    }
  }
  for (const [index, one] of lines.entries())
    for (const two of lines.slice(index + 1)) {
      const across = Math.min(one.box.right, two.box.right) - Math.max(one.box.left, two.box.left);
      const down = Math.min(one.box.bottom, two.box.bottom) - Math.max(one.box.top, two.box.top);
      if (across > 1 && down > 1 && one.node !== two.node)
        found.add(`over each other: ${one.text} / ${two.text}`);
    }
  // A figure stands beside the words, not over them; its picture has clear corners.
  for (const figure of root.querySelectorAll(".bonus-sheet > .glass-figure")) {
    const box = figure.getBoundingClientRect();
    const [x, y] = [box.width * 0.12, box.height * 0.1];
    for (const { text, box: line, node } of lines)
      if (
        figure.parentElement!.contains(node) &&
        Math.min(line.right, box.right - x) - Math.max(line.left, box.left + x) > 1 &&
        Math.min(line.bottom, box.bottom - y) - Math.max(line.top, box.top + y) > 1
      )
        found.add(`under the figure: ${text}`);
    for (const button of figure.parentElement!.querySelectorAll(".btn, .bonus-link")) {
      const place = button.getBoundingClientRect();
      if (
        shown(button) &&
        Math.min(place.right, box.right - x) - Math.max(place.left, box.left + x) > 1 &&
        Math.min(place.bottom, box.bottom - y) - Math.max(place.top, box.top + y) > 1
      )
        found.add(`under the figure: the button ${button.textContent!.trim()}`);
    }
  }
  return [...found];
}

async function settled(app: FrameLocator): Promise<void> {
  await expect(app.locator(".screen-grid")).toBeVisible();
  await app.locator(".app-shell").evaluate(still);
}

const STATES = [
  ["", ""],
  ["referral_demo=none&gift_demo=empty", ""],
  ["referral_demo=waiting&gift_demo=several", ""],
  ["referral_demo=money&gift_demo=several", ""],
  ["referral_demo=money&lang=en", "gift_opened"],
  ["referral_demo=friend&gift_demo=error", ""],
  ["referral_demo=empty&gift_demo=disabled", ""],
] as const;

for (const [address, customer] of STATES)
  test(`groups stand clear and words whole: ${address || "the demo"} ${customer}`, async ({
    page,
  }) => {
    test.setTimeout(120_000);
    await open(page, PHONE, address);
    for (const size of [SMALL, PHONE, { width: 768, height: 1024 }, COMPUTER])
      for (const width of size === COMPUTER ? [6, 3, 2] : [6]) {
        await page.setViewportSize(size);
        for (const blocks of sets(width)) {
          const app = await cabinet(page, bonuses(blocks), { customer });
          await settled(app);
          await expect
            .poll(() => app.locator(".screen-grid").evaluate(crowded), {
              message: `${size.width}, ${width} of 6: ${blocks.map(({ variant }) => variant)}`,
            })
            .toEqual([]);
        }
      }
  });

/**
 * The highest empty floor: on a whole row of a computer a row of a button's height with the
 * gaps around it, as on the cards of the subscription; on a card of a middle width there is
 * room between a name and the figure beside it, and beside the short stops of the road.
 */
const FLOOR = 72;
const FLOOR_BETWEEN = 104;
const WHOLE_ROW = 860;
const PARTS = {
  things: ".btn, .bonus-link, svg, .glass-figure, .referral-road-node, .referral-invite-qr",
  figure: ".gift-box-figure",
  words: ".gift-box-words",
};
/** The widths of a card between a phone's and a computer's whole row, px. */
const BETWEEN = [470, 530, 600, 700, 730, 800, 870, 884];

for (const [address, customer] of STATES.slice(0, 5))
  test(`no empty floor on a wide card: ${address || "the demo"} ${customer}`, async ({ page }) => {
    test.setTimeout(180_000);
    await open(page, COMPUTER, address);
    const views = [
      ["gifts", "box", ".gift-box"],
      ...REFERRALS.map((view) => ["referrals", view, "#invite-referrals"]),
    ];
    for (const [type, variant, selector] of views) {
      const app = await cabinet(page, bonuses([{ type, variant }]), { customer });
      const card = app.locator(selector);
      await expect(card).toBeVisible();
      for (const width of BETWEEN) {
        await app
          .locator(`.screen-cell[data-block="${type}"]`)
          .evaluate((cell, value) => (cell.style.maxWidth = `${value + 30}px`), width);
        await settled(app);
        const { floor } = await card.evaluate(emptyFloor, PARTS);
        expect
          .soft(floor, `${variant}, ${width} px`)
          .toBeLessThanOrEqual(width < WHOLE_ROW ? FLOOR_BETWEEN : FLOOR);
        expect.soft(await app.locator(".screen-grid").evaluate(crowded), `${width}`).toEqual([]);
      }
    }
  });

test("on a computer the other gifts stand beside the one to send, one gift is a low card", async ({
  page,
}) => {
  await open(page, COMPUTER, "gift_demo=three");
  let app = await cabinet(page, bonuses([{ type: "gifts", variant: "box" }]));
  const top = async (part: string) => (await app.locator(part).boundingBox())!;
  // The two are measured one after the other, and the card may still be growing between them.
  await expect(async () => {
    const [words, others] = [await top(".gift-box-words"), await top(".gift-box-others")];
    expect(others.x).toBeGreaterThan(words.x + words.width);
    expect(Math.abs(others.y - words.y)).toBeLessThan(30);
  }).toPass({ timeout: 10_000 });
  await open(page, COMPUTER, "gift_demo=one");
  app = await cabinet(page, bonuses([{ type: "gifts", variant: "box" }]));
  const [said, action] = [await top(".gift-box-words"), await top(".gift-box .link-actions")];
  expect(action.x).toBeGreaterThan(said.x + said.width);
  expect((await top(".gift-box")).height).toBeLessThan(210);
});

test("the benefit is told over every tariff, its dash clear of the digits", async ({ page }) => {
  await open(page, PHONE, "lang=ru");
  const app = await cabinet(page, bonuses([{ type: "referrals", variant: "offer" }]));
  const figure = app.locator(".referral-offer-figures b");
  // The first tariff alone gives 14 to 21 days.
  await expect(figure).toHaveText(/^14\s–\s62$/);
  const clear = await figure.evaluate((node) => {
    const text = node.firstChild!;
    const at = (index: number) => {
      const range = document.createRange();
      range.setStart(text, index);
      range.setEnd(text, index + 1);
      return range.getBoundingClientRect();
    };
    const dash = text.textContent!.indexOf("–");
    return [at(dash).left - at(dash - 2).right, at(dash + 2).left - at(dash).right];
  });
  for (const gap of clear) expect(gap).toBeGreaterThan(5);
  const unit = await app.locator(".referral-offer-unit").boundingBox();
  const number = (await figure.boundingBox())!;
  expect(unit!.x - (number.x + number.width)).toBeGreaterThanOrEqual(10);
});

test("money is promised to one who chose the balance", async ({ page }) => {
  await open(page, PHONE, "referral_demo=money&lang=ru");
  for (const variant of REFERRALS) {
    const app = await cabinet(page, bonuses([{ type: "referrals", variant }]));
    const card = app.locator("#invite-referrals");
    await expect(card).toContainText(/75\s–\s12.?500/);
    await expect(card).not.toContainText(/14\s–\s62/);
  }
});

test("«Share» copies the link where the system has no window, and says so", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "share", { value: undefined, configurable: true });
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (text: string) =>
          void ((window as unknown as { copied: string }).copied = text),
      },
      configurable: true,
    });
  });
  await open(page, PHONE, "lang=ru");
  const app = await cabinet(page, bonuses([{ type: "referrals", variant: "invite" }]));
  const code = app.locator(".referral-invite-qr img");
  await expect(code).toBeVisible();
  const first = await code.getAttribute("src");
  await app.locator('[data-webapp-action="share-referral-link"]').click();
  await expect(app.getByText("Ссылка скопирована")).toBeVisible();
  const copied = () =>
    page.frames()[1].evaluate(() => (window as unknown as { copied: string }).copied);
  expect(await copied()).toContain("/ref/");
  // The other link is chosen in the window of the code: the letter shows its code too.
  await app.locator('[data-webapp-action="show-referral-code"]').click();
  await app.getByRole("button", { name: "Telegram", exact: true }).click();
  await expect(app.locator(".link-qr-value")).toContainText("t.me/");
  await page.keyboard.press("Escape");
  await expect.poll(() => code.getAttribute("src")).not.toBe(first);
  await app.locator('[data-webapp-action="copy-referral-link"]').click();
  await expect.poll(copied).toContain("t.me/");
});

test("the road is filled as far as the friends have gone", async ({ page }) => {
  for (const [state, done, next] of [
    ["none", 0, 0],
    ["waiting", 2, 2],
    ["few", 3, -1],
  ] as const) {
    await open(page, PHONE, `referral_demo=${state}`);
    const app = await cabinet(page, bonuses([{ type: "referrals", variant: "road" }]));
    const stops = app.locator(".referral-road-stop");
    await expect(stops).toHaveCount(3);
    await expect(app.locator(".referral-road-stop.is-done")).toHaveCount(done);
    await expect(app.locator(".referral-road-stop.is-next")).toHaveCount(next < 0 ? 0 : 1);
    if (next >= 0) await expect(stops.nth(next)).toHaveClass(/is-next/);
  }
});

test("the terms fold and list as the theme says, the reward is chosen in the card", async ({
  page,
}) => {
  await open(page, PHONE);
  for (const variant of REFERRALS) {
    const blocks = [{ type: "referrals", variant }];
    let app = await cabinet(page, bonuses(blocks));
    const terms = app.locator(".referral-terms");
    await expect(terms.locator(".referral-tariff-dropdown")).toHaveCount(0);
    await terms.locator(".referral-terms-open").click();
    await expect(terms.locator("details.referral-tariff-dropdown").first()).toBeVisible();
    app = await cabinet(page, bonuses(blocks, { folded: false, bonus_list: "list" }));
    await expect(terms.locator(".referral-terms-open")).toHaveCount(0);
    await expect(terms.locator('[data-bonus-list="list"]').first()).toBeVisible();
    await terms.locator(".referral-terms-choice").click();
    await expect(app.locator(".referral-reward-dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(app.locator(".referral-reward-dialog")).toHaveCount(0);
  }
});

test("the box: loading, an error with a way out, nothing to sell, opened", async ({ page }) => {
  const box = [{ type: "gifts", variant: "box" }];
  await open(page, PHONE, "gift_demo=loading");
  let app = await cabinet(page, bonuses(box));
  await expect(app.locator(".gift-box .ui-skeleton").first()).toBeVisible();
  await expect(app.locator('[data-webapp-action="buy-gift"]')).toHaveCount(0);

  await open(page, PHONE, "gift_demo=error&lang=ru");
  app = await cabinet(page, bonuses(box));
  await expect(app.locator(".gift-box [role=alert]")).toBeVisible();
  await expect(app.getByRole("button", { name: "Повторить" })).toBeVisible();

  // Gifts are sold no more and there are none: the block takes no place.
  await open(page, PHONE, "gift_demo=disabled-empty");
  app = await cabinet(page, bonuses([...box, { type: "codes" }]));
  await expect(app.locator("#invite-codes")).toBeVisible();
  await expect(app.locator(".gift-box")).toHaveCount(0);

  // Those bought before stay, with nothing to buy.
  await open(page, PHONE, "gift_demo=disabled");
  app = await cabinet(page, bonuses(box));
  await expect(app.locator('[data-webapp-action="share-gift-link"]')).toBeVisible();
  await expect(app.locator('[data-webapp-action="buy-gift"]')).toHaveCount(0);

  await open(page, PHONE);
  app = await cabinet(page, bonuses(box), { customer: "gift_opened" });
  await expect(app.locator(".gift-box .gift-object").first()).toHaveClass(/is-open/);
  await expect(app.locator(".gift-object-lid").first()).toBeVisible();
  await expect(app.locator('[data-webapp-action="share-gift-link"]')).toHaveCount(0);
});

test("a figure keeps to its own card, and inside it where the blocks touch", async ({ page }) => {
  await open(page, PHONE);
  for (const [type, variant, figure] of [
    ["referrals", "offer", ".referral-offer-figure"],
    ["gifts", "box", ".gift-box .bonus-sheet > .gift-object"],
  ]) {
    const blocks = [{ type: "codes" }, { type, variant }];
    let app = await cabinet(page, bonuses(blocks));
    await expect(app.locator(`${figure} img`).first()).toBeVisible();
    const top = async () => (await app.locator(figure).first().boundingBox())!.y;
    const above = async () => {
      const box = (await app.locator("#invite-codes").boundingBox())!;
      return box.y + box.height;
    };
    expect(await top()).toBeGreaterThanOrEqual((await above()) - 1);
    app = await cabinet(page, bonuses(blocks, { spacing: { gap: 0 } }));
    await expect.poll(async () => (await top()) - (await above())).toBeGreaterThanOrEqual(-1);
  }
});

/** The cabinet itself in a theme kept as a stored draft: an answer to a code reloads its data. */
async function themed(page: Page, screen: string, layout: object): Promise<void> {
  await page.setViewportSize(PHONE);
  await page.addInitScript((own) => {
    const theme = {
      key: "own",
      names: { ru: "Own" },
      enabled: true,
      tokens: {},
      looks: {},
      layout: own,
    };
    localStorage.setItem(
      "rw_webapp_theme_preview_v1",
      JSON.stringify({
        preview_key: "own",
        expires_at: Date.now() + 3_600_000,
        catalog: { default_theme: "own", themes: [theme] },
      })
    );
  }, layout);
  // The codes come to «Settings» where the shop has no referral programme.
  const mock = screen === "settings" ? "&mock=partner-referral-disabled" : "";
  await page.goto(`/demo/runtime/${screen}?theme_preview=own&lang=ru${mock}`);
  await expect(page.locator(".app-shell")).toBeVisible();
}

for (const screen of ["invite", "settings"] as const)
  for (const variant of ["ticket", "line"])
    test(`the promo code of «${screen}»: the answer in the ${variant}`, async ({ page }) => {
      const own = { order: ["codes"], hidden: [], variant: { codes: variant } };
      await themed(page, screen, { bonuses: own, settings: own });
      const cell = page.locator('.screen-cell[data-block="codes"]');
      const field = cell.locator("input.code-field");
      const apply = cell.getByRole("button", { name: "Активировать" });
      const refusal = cell.locator('[role="alert"]');
      await apply.click();
      await expect(refusal).toHaveText("Введите промокод");
      await expect(field).toHaveAttribute("aria-invalid", "true");
      await field.fill("BALANCE150");
      await expect(refusal).toHaveCount(0);
      await field.press("Enter");
      await expect(cell.locator('[role="status"]')).toContainText("150,50");
      await expect(field).toHaveCount(0);
      if (variant === "ticket") await expect(cell.locator(".code-torn-stub")).toBeVisible();
      await cell.getByRole("button", { name: /код/ }).click();
      // The same code once more is refused in words under the field, over nothing.
      await field.fill("BALANCE150");
      await apply.click();
      await expect(refusal).toBeVisible();
      const [under, input] = [(await refusal.boundingBox())!, (await field.boundingBox())!];
      expect(under.y).toBeGreaterThanOrEqual(input.y + input.height);
      expect(await cell.evaluate(crowded)).toEqual([]);
    });

test("the shadow of the ticket lies under it when a block above has grown", async ({ page }) => {
  await open(page, PHONE);
  const app = await cabinet(
    page,
    bonuses([
      { type: "gifts", variant: "box" },
      { type: "codes", variant: "ticket" },
    ])
  );
  await settled(app);
  await app.locator(".gift-box").evaluate((card) => (card.style.paddingBottom = "90px"));
  await expect
    .poll(async () => {
      const [shade, card] = [".home-ticket-shade", ".code-ticket"].map((part) => app.locator(part));
      return Math.round((await shade.boundingBox())!.y - (await card.boundingBox())!.y);
    })
    .toBe(0);
});

test("a view this version does not know is the core's own", async ({ page }) => {
  await themed(page, "invite", {
    bonuses: { order: ["gifts"], variant: { gifts: "postcards", codes: "stamp", referrals: "x" } },
  });
  await expect(page.locator("#invite-gifts.gift-entry")).toBeVisible();
  await expect(page.locator("#invite-codes .promo-apply-row")).toBeVisible();
  await expect(page.locator("#invite-referrals .referral-stats")).toBeVisible();
});
