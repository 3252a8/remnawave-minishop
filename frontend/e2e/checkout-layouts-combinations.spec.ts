import { test, expect, type Locator, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

/**
 * Settings of checkout templates that are dangerous together: an unusual order, a view of
 * one template on the ground of another, colours that meet, catalogs of unusual size. A
 * combination that fails is named in the report; the others of its test still run.
 */
type Block = { type: string; view?: string } & Record<string, unknown>;
type Layout = {
  blocks: Block[];
  surface: Record<string, string>;
  scenarios: Record<string, { blocks?: Block[] } | undefined>;
};
const BUILTINS = JSON.parse(
  readFileSync("src/lib/checkout/builtinLayouts.generated.json", "utf8")
) as Record<string, Layout>;
const TEMPLATES = Object.keys(BUILTINS);
const SCREENS: Record<string, { address: string; action: string; cases?: string }> = {
  first_purchase: { address: "home?mock=checkout-tariffs", action: "open-payment" },
  tariff_change: {
    address: "home?mock=checkout-tariffs-renewal",
    action: "open-tariff-change",
  },
  addon: {
    address: "devices?mock=devices",
    action: "open-device-topup",
    cases: "three-devices",
  },
};
const PHONE = { width: 360, height: 740 };

type Options = {
  screen?: string;
  theme?: string;
  cases?: string;
  change?: (blocks: Block[]) => Block[];
  surface?: Record<string, string>;
  [field: string]: unknown;
};

const errors: string[] = [];

test.use({ actionTimeout: 15_000, contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !/favicon|telegram\.org/i.test(message.text())) {
      errors.push(message.text());
    }
  });
  await page.setViewportSize(PHONE);
});

test.afterEach(() => {
  expect(errors).toEqual([]);
});

/** Opens a window of a copy of a template with some of its settings changed. */
async function open(page: Page, template: string, options: Options = {}): Promise<Locator> {
  const {
    screen = "first_purchase",
    theme = "dark",
    cases = "",
    change,
    surface,
    ...rest
  } = options;
  const base = BUILTINS[template];
  const own = base.scenarios[screen]?.blocks;
  const blocks = change?.(structuredClone(own || base.blocks));
  const layout = {
    based_on: template,
    // The demo dresses its tariffs; a store that has set nothing is what is checked here.
    tariffs: {},
    ...rest,
    ...(surface ? { surface: { ...base.surface, ...surface } } : {}),
    ...(blocks && !own ? { blocks } : {}),
    ...(blocks && own
      ? { scenarios: { ...base.scenarios, [screen]: { ...base.scenarios[screen], blocks } } }
      : {}),
  };
  const { address, action, cases: usual } = SCREENS[screen];
  const special = [usual, cases].filter(Boolean).join(",");
  await page.goto(
    `/demo/runtime/${address}&theme_preview=${theme}${special ? `&checkout_case=${special}` : ""}` +
      `&checkout_layout=${encodeURIComponent(JSON.stringify(layout))}`
  );
  const button = page.locator(`[data-webapp-action="${action}"]:visible`).first();
  await button.waitFor();
  await button.evaluate((node: HTMLElement) => node.click());
  const window = page.locator(".checkout");
  await expect(window.locator(".payment-submit-button")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(250);
  return window;
}

const view =
  (type: string, name: string, more: Record<string, unknown> = {}) =>
  (blocks: Block[]) =>
    blocks.map((block) => (block.type === type ? { ...block, ...more, view: name } : block));

const first = (type: string) => (blocks: Block[]) => {
  const moved = blocks.filter((block) => block.type === type);
  const rest = blocks.filter((block) => block.type !== type);
  return [rest[0], ...moved, ...rest.slice(1)];
};

/** What is wrong with the layout of an open window, in words; nothing when all is well. */
const flaws = (window: Locator) =>
  window.evaluate((card) => {
    const out = new Set<string>();
    const frame = card.getBoundingClientRect();
    const scroller = card.querySelector<HTMLElement>(".scroll-area__viewport");
    const seen = (node: Element) => {
      for (let at: Element | null = node; at && at !== card; at = at.parentElement) {
        const style = getComputedStyle(at);
        const hidden = style.position === "absolute" && style.clipPath !== "none";
        if (style.visibility === "hidden" || Number(style.opacity) < 0.1 || hidden) return false;
        if (at.matches('.co-poster-page[aria-hidden="true"]')) return false;
      }
      return true;
    };
    const skip = ".co-scene, .co-backdrop, .co-carousel-card, .co-visually-hidden, .sr-only, style";
    const pinned = (node: Element) =>
      !scroller?.contains(node) || Boolean(node.closest(".co-header, [data-block='summary']"));

    // A long row of names or tabs scrolls by itself: what is behind its edge can be
    // reached, as long as the row says so and keeps the chosen one in sight.
    const rowOf = (node: Element) => {
      const row = node.closest(".co-names, .co-segmented");
      return row && /auto|scroll/.test(getComputedStyle(row).overflowX) ? row : null;
    };
    const within = (box: DOMRect, place: DOMRect) =>
      box.left >= place.left - 1 && box.right <= place.right + 1;
    for (const row of card.querySelectorAll(".co-names, .co-segmented")) {
      if (rowOf(row) !== row || !seen(row) || row.scrollWidth <= row.clientWidth + 1) continue;
      const name = row.getAttribute("aria-label") || row.className;
      const place = row.getBoundingClientRect();
      if (!within(place, frame)) out.add(`a row goes over the edge: ${name}`);
      if (!row.matches("[data-before], [data-after]")) out.add(`no sign of more in: ${name}`);
      const chosen = row.querySelector('[aria-checked="true"], [aria-selected="true"]');
      if (chosen && !within(chosen.getBoundingClientRect(), place))
        out.add(`the chosen one is out of sight in: ${name}`);
      const before = row.scrollLeft;
      row.scrollTo({ left: row.scrollWidth, behavior: "instant" });
      const last = [...row.querySelectorAll("button")].pop();
      if (last && !within(last.getBoundingClientRect(), place))
        out.add(`the last one cannot be reached in: ${name}`);
      row.scrollTo({ left: before, behavior: "instant" });
    }

    type Word = { node: Element; text: string; boxes: DOMRect[] };
    const words: Word[] = [];
    const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const text = walker.currentNode as Text;
      const node = text.parentElement!;
      if (!text.data.trim() || node.closest(skip) || !seen(node)) continue;
      const range = document.createRange();
      range.selectNodeContents(text);
      const boxes = [...range.getClientRects()].filter((box) => box.width > 1);
      words.push({ node, text: text.data.trim().slice(0, 24), boxes });
      for (const word of text.data.matchAll(/[\p{L}\p{N}.]{3,}/gu)) {
        range.setStart(text, word.index);
        range.setEnd(text, word.index + word[0].length);
        const lines = new Set([...range.getClientRects()].map((box) => Math.round(box.top / 3)));
        if (lines.size > 1) out.add(`a word is broken: ${word[0]}`);
      }
      if (!rowOf(node) && boxes.some((box) => !within(box, frame)))
        out.add(`words go over the edge: ${text.data.trim().slice(0, 24)}`);
    }

    const controls = [...card.querySelectorAll("button, [role=radio], [role=switch]")].filter(
      (node) => !node.closest(skip) && seen(node) && node.getBoundingClientRect().width > 4
    );
    for (const control of controls) {
      const box = control.getBoundingClientRect();
      const name = control.getAttribute("aria-label") || control.textContent?.trim().slice(0, 20);
      const row = rowOf(control);
      if (row && !within(box, row.getBoundingClientRect())) continue;
      if (!within(box, frame)) out.add(`a button goes over the edge: ${name}`);
      // The words of the same row may be a wide target of their own.
      for (const { node, text, boxes } of words) {
        if (control.contains(node) || pinned(control) !== pinned(node)) continue;
        if (control.closest("[data-block]") === node.closest("[data-block]")) continue;
        // The box of a line is higher than its letters.
        const over = boxes.some((word) => {
          const air = word.height * 0.2;
          return (
            Math.min(word.right, box.right) - Math.max(word.left, box.left) > 3 &&
            Math.min(word.bottom - air, box.bottom) - Math.max(word.top + air, box.top) > 3
          );
        });
        if (over) out.add(`"${name}" lies on "${text}"`);
      }
    }
    if (scroller && scroller.scrollWidth > scroller.clientWidth + 1) out.add("scrolls sideways");
    const pay = card.querySelector(".payment-submit-button")!.getBoundingClientRect();
    const there = document.elementFromPoint(pay.x + pay.width / 2, pay.y + pay.height / 2);
    if (pay.bottom <= innerHeight && !there?.closest(".payment-submit-button"))
      out.add("the pay button is covered");
    return [...out];
  });

/** The contrast of words with what is drawn behind them, for nine tenths of the place. */
async function contrast(page: Page, words: Locator): Promise<number> {
  await words.scrollIntoViewIfNeeded();
  const color = await words.evaluate((node) => {
    const context = document.createElement("canvas").getContext("2d")!;
    context.fillStyle = getComputedStyle(node).color;
    context.fillRect(0, 0, 1, 1);
    return [...context.getImageData(0, 0, 1, 1).data];
  });
  const style = await page.addStyleTag({
    content: `.checkout * { transition: none !important; color: transparent !important; text-shadow: none !important; }
      .checkout number-flow-svelte { opacity: 0 !important; }`,
  });
  const shot = (await words.screenshot()).toString("base64");
  await style.evaluate((node) => (node as Element).remove());
  return page.evaluate(
    async ([picture, ink]) => {
      const blob = await (await fetch(`data:image/png;base64,${picture}`)).blob();
      const bitmap = await createImageBitmap(blob);
      const context = new OffscreenCanvas(bitmap.width, bitmap.height).getContext("2d")!;
      context.drawImage(bitmap, 0, 0);
      const { data } = context.getImageData(0, 0, bitmap.width, bitmap.height);
      const light = (channels: number[]) => {
        const [r, g, b] = channels.map((value) => {
          const share = value / 255;
          return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const ratios: number[] = [];
      for (let at = 0; at < data.length; at += 12) {
        const ground = [data[at], data[at + 1], data[at + 2]];
        const alpha = ink[3] / 255;
        const front = light(ground.map((value, i) => ink[i] * alpha + value * (1 - alpha)));
        const back = light(ground);
        ratios.push((Math.max(front, back) + 0.05) / (Math.min(front, back) + 0.05));
      }
      ratios.sort((one, two) => one - two);
      return ratios[Math.floor(ratios.length / 10)];
    },
    [shot, color] as const
  );
}

test("any block may stand above the choice of a tariff", async ({ page }) => {
  for (const template of ["poster", "prism"]) {
    for (const block of ["methods", "periods", "promo", "balance", "description"]) {
      const window = await open(page, template, { change: first(block) });
      expect.soft(await flaws(window), `${template}: ${block} first`).toEqual([]);
    }
  }
});

test("a classic copy with posters keeps its description readable", async ({ page }) => {
  for (const desktop of [false, true]) {
    await page.setViewportSize(desktop ? { width: 1280, height: 840 } : PHONE);
    const window = await open(page, "classic", { change: view("tariffs", "poster") });
    expect.soft(await flaws(window), desktop ? "computer" : "phone").toEqual([]);
  }
});

for (const name of ["carousel", "grid", "list", "tabs", "poster"]) {
  test(`every template can show its tariffs as ${name}`, async ({ page }) => {
    for (const template of TEMPLATES) {
      const window = await open(page, template, { change: view("tariffs", name) });
      expect.soft(await flaws(window), template).toEqual([]);
    }
  });
}

test("small windows keep whole words", async ({ page }) => {
  for (const template of ["poster", "prism", "showcase"]) {
    for (const screen of Object.keys(SCREENS)) {
      const window = await open(page, template, {
        screen,
        window: { phone: "center", desktop: "center" },
      });
      expect.soft(await flaws(window), `${template}, ${screen}`).toEqual([]);
    }
  }
});

test("a tariff without a picture of its own has the same one everywhere", async ({ page }) => {
  const shown = (scope: Locator) =>
    scope.evaluate((node) => {
      const file = [...node.querySelectorAll("img")].map((image) => image.src).pop() || "";
      return file.replace(/^.*\//, "").replace(/[-.].*$/, "");
    });
  for (const template of ["poster", "prism"]) {
    const usual = await open(page, template);
    // On a stage the neighbours stand beside the one in front and are seen too.
    const front = () =>
      page
        .locator(
          '.co-stage .is-front, .co-scene:not(.co-stage) .co-scene-page:not([style*="hidden"])'
        )
        .first();
    await expect(usual).toBeVisible();
    const picture = await shown(front());
    expect(picture).not.toBe("");
    await open(page, template, { tariffs: { standard: { label: { ru: "Хит", en: "Hit" } } } });
    expect.soft(await shown(front()), `${template}: a caption changes no picture`).toBe(picture);
    for (const name of ["carousel", "grid", "list"]) {
      const window = await open(page, template, {
        change: view("tariffs", name, { show: ["image", "traffic", "devices"] }),
      });
      const chosen = window.locator('[data-block="tariffs"] [aria-checked="true"]').first();
      expect.soft(await shown(chosen), `${template}: ${name}`).toBe(picture);
    }
  }
});

test("a tariff's caption and corner are seen in every view and do not meet", async ({ page }) => {
  const tariffs = { standard: { label: { ru: "Популярный", en: "Popular" }, corner: "A" } };
  const show = ["image", "traffic", "devices", "label", "corner"];
  for (const [template, name] of [
    ["showcase", "carousel"],
    ["showcase", "grid"],
    ["steps", "list"],
    ["poster", "poster"],
    ["prism", "poster"],
  ]) {
    const window = await open(page, template, { tariffs, change: view("tariffs", name, { show }) });
    const label = window.getByText("Популярный").filter({ visible: true }).first();
    await expect.soft(label, `${template}: ${name}`).toBeVisible({ timeout: 2000 });
    const corner = window.locator(".co-tariff-corner:visible").first();
    if (!(await label.count()) || !(await corner.count())) continue;
    const [one, two] = [(await label.boundingBox())!, (await corner.boundingBox())!];
    const apart =
      one.x >= two.x + two.width ||
      two.x >= one.x + one.width ||
      one.y >= two.y + two.height ||
      two.y >= one.y + one.height;
    expect.soft(apart, `${template}: ${name}, the corner and the caption`).toBe(true);
  }
});

test("colours and grounds of different templates can be read together", async ({ page }) => {
  const flat = { standard: { image: "builtin:wave" } };
  const bright = { standard: { accent: "#19e68c" } };
  const paper = { surface: { palette: "paper" }, theme: "light" };
  const chosen = "[aria-checked=true]";
  const bare = { backdrop: "object", surface: { palette: "theme" } };
  const cases: [string, string, Options, number][] = [
    ["prism", `${chosen} .co-strip-value`, paper, 4.5],
    ["prism", ".co-title", { change: view("header", "hero") }, 3],
    ["poster", ".co-title", { change: view("header", "center") }, 3],
    ["poster", ".co-title-line", { ...bare, tariffs: flat }, 4.5],
    ["poster", ".co-title-line", { ...bare, tariffs: flat, theme: "ascii" }, 4.5],
    ["steps", chosen, { ...paper, change: view("tariffs", "tabs"), tariffs: bright }, 4.5],
    ["prism", ".payment-submit-button", {}, 4.5],
    ["poster", ".payment-submit-button", { theme: "light" }, 4.5],
  ];
  for (const [template, words, options, least] of cases) {
    const window = await open(page, template, options);
    const ratio = await contrast(page, window.locator(words).first());
    expect.soft(ratio, `${template}: ${words}`).toBeGreaterThanOrEqual(least);
  }
});

test("four usual names fit the tabs of the smallest phone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  for (const template of ["steps", "showcase", "prism"]) {
    const window = await open(page, template, { change: view("tariffs", "tabs") });
    expect.soft(await flaws(window), template).toEqual([]);
  }
});

test("catalogs of unusual size stay inside the window", async ({ page }) => {
  for (const [template, cases, change] of [
    ["compact", "nine-tariffs", view("tariffs", "tabs")],
    ["compact", "seven-periods", view("periods", "switch")],
    ["steps", "long-names", view("tariffs", "tabs")],
    ["poster", "nine-tariffs", undefined],
    ["prism", "nine-tariffs", undefined],
    ["prism", "long-names", undefined],
    ["showcase", "no-tariffs", undefined],
  ] as const) {
    const window = await open(page, template, { cases, change });
    expect.soft(await flaws(window), `${template}: ${cases}`).toEqual([]);
  }
});
