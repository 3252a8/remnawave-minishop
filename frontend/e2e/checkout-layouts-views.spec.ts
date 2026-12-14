import { test, expect, type Locator, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

/**
 * Views of one template on the surface of another: the air between boxes in a window of
 * lines, the one colour of everything chosen, the light behind the window and the place of
 * a picture. Everything is measured; a case that fails is named in the report.
 */
type Block = { type: string; view?: string } & Record<string, unknown>;
type Scenarios = Record<string, { blocks?: Block[] } | undefined>;
type Layout = { blocks: Block[]; surface: Record<string, string>; scenarios: Scenarios };
const BUILTINS = JSON.parse(
  readFileSync("src/lib/checkout/builtinLayouts.generated.json", "utf8")
) as Record<string, Layout>;
const SCREENS: Record<string, { address: string; action: string; cases?: string }> = {
  first_purchase: { address: "home?mock=checkout-tariffs", action: "open-payment" },
  renewal: { address: "home?mock=checkout-tariffs-renewal", action: "open-payment" },
  tariff_change: { address: "home?mock=checkout-tariffs-renewal", action: "open-tariff-change" },
  addon: { address: "devices?mock=devices", action: "open-device-topup", cases: "three-devices" },
  balance_topup: { address: "home?mock=user-balance", action: "open-balance-topup" },
  gift: { address: "invite?mock=checkout-tariffs-renewal", action: "" },
};
const PHONE = { width: 390, height: 844 };
const LINES = { edges: "lines" };
const LABEL = { ru: "Подпись", en: "Caption" };

type Options = {
  screen?: string;
  theme?: string;
  cases?: string;
  /** Fields of blocks by their type; a string is a view. */
  set?: Record<string, string | Record<string, unknown>>;
  change?: (blocks: Block[]) => Block[];
  surface?: Record<string, string>;
  [field: string]: unknown;
};
type Case = [template: string, options: Options];

const errors: string[] = [];

test.use({ actionTimeout: 15_000, contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    const ours = !/favicon|telegram\.org/i.test(message.text());
    if (message.type() === "error" && ours) errors.push(message.text());
  });
  await page.setViewportSize(PHONE);
});

test.afterEach(() => {
  expect(errors).toEqual([]);
});

/** Opens a window of a copy of a template with some of its settings changed. */
async function open(page: Page, template: string, options: Options = {}): Promise<Locator> {
  const { screen = "first_purchase", theme = "dark", cases = "", ...fields } = options;
  const { set = {}, change = (blocks) => blocks, surface = {}, ...rest } = fields;
  const base = BUILTINS[template];
  const own = base.scenarios[screen]?.blocks;
  const blocks = change(
    structuredClone(own || base.blocks).map((block) => {
      const own = set[block.type];
      return { ...block, ...(typeof own === "string" ? { view: own } : own) };
    })
  );
  const layout = {
    based_on: template,
    // The demo dresses its tariffs; a store that has set nothing is what is checked here.
    tariffs: {},
    ...rest,
    surface: { ...base.surface, ...surface },
    ...(own
      ? { scenarios: { ...base.scenarios, [screen]: { ...base.scenarios[screen], blocks } } }
      : { blocks }),
  };
  const { address, action, cases: usual = "" } = SCREENS[screen];
  const query = `theme_preview=${theme}&checkout_case=${cases || usual}`;
  const look = encodeURIComponent(JSON.stringify(layout));
  await page.goto(`/demo/runtime/${address}&${query}&checkout_layout=${look}`);
  const button = action
    ? page.locator(`[data-webapp-action="${action}"]:visible`).first()
    : page.getByRole("button", { name: "Подарить" }).first();
  await button.waitFor();
  await button.evaluate((node: HTMLElement) => node.click());
  const window = page.locator(".checkout");
  await expect(window.locator(".payment-submit-button")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(400);
  return window;
}

/** From the bottom of one thing to the top of another. */
const gap = async (above: Locator, under: Locator) => {
  const [one, two] = [(await above.boundingBox())!, (await under.boundingBox())!];
  return Math.round(two.y - one.y - one.height);
};

/** Colours as "r,g,b": of variables of the window, or of a property of an element in it. */
type Part = [selector: string, property: string];
const colours = (window: Locator, wanted: (string | Part)[]) =>
  window.evaluate(async (card, asked) => {
    // A colour on its way to the next one is neither of them.
    const turns = card.getAnimations({ subtree: true }).filter((a) => a instanceof CSSTransition);
    await Promise.allSettled(turns.map((turn) => turn.finished));
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d", { willReadFrequently: true })!;
    const probe = card.appendChild(document.createElement("i"));
    const found = asked.map((item) => {
      const [selector, property] = typeof item === "string" ? ["", "color"] : item;
      if (!selector) probe.style.color = `var(${item})`;
      const [path, pseudo] = selector.split("::");
      const node = selector ? card.querySelector(path) : probe;
      if (!node) return `no ${selector}`;
      const css = getComputedStyle(node, pseudo && `::${pseudo}`).getPropertyValue(property);
      context.clearRect(0, 0, 1, 1);
      // The colour itself, as if it were solid; a shadow begins with its colour.
      context.fillStyle = (css.match(/^[a-z]+\([^)]*\)/)?.[0] || css).replace(/\s*\/[^)]*/, "");
      context.fillRect(0, 0, 1, 1);
      return [...context.getImageData(0, 0, 1, 1).data].slice(0, 3).join();
    });
    probe.remove();
    return found;
  }, wanted);

test("boxes in a window of lines keep off their neighbours", async ({ page }) => {
  const words = (view: string) => (blocks: Block[]) => {
    const text = { type: "text", view, text: LABEL };
    return blocks.flatMap((block) => (block.type === "periods" ? [text, block] : [block]));
  };
  const cards = { limits: "inline", periods: "cards", methods: "grid", description: "card" };
  const cases: Case[] = [
    ["classic", { surface: LINES }],
    ["classic", { surface: LINES, set: cards }],
    ["steps", { surface: LINES, flow: "single", set: { periods: "tiles" } }],
    ["showcase", { surface: LINES, set: { limits: "list", periods: "list" } }],
    ["compact", { surface: LINES }],
    ["classic", { surface: LINES, cases: "premium-addon" }],
    ["showcase", { surface: LINES, screen: "addon" }],
    ["classic", { surface: LINES, screen: "addon" }],
    ["classic", { surface: LINES, screen: "tariff_change" }],
    ["showcase", { surface: LINES, screen: "tariff_change", set: { compare: "inline" } }],
    ["classic", { surface: LINES, screen: "gift" }],
    ["poster", { change: words("card") }],
    ["poster", { change: words("plain") }],
  ];
  for (const item of cases) {
    const window = await open(page, ...item);
    const { close, boxes } = await window.evaluate((card) => {
      // Everything with edges of its own; rows between two lines may touch.
      const box = `.co-option-list, .co-tiles, .co-segmented, .co-period-switch, .co-period-cards,
        .period-grid, .method-grid, .payment-method-picker, .checkout-promo-row,
        .co-compare-table, .co-compare-inline, .co-limits-list, .co-limits-inline`;
      const has = (block: Element, selector: string) =>
        [...block.children].some((child) => child.matches(selector));
      const all = card.querySelectorAll(".co-body :is(.checkout-block, .co-result)");
      const blocks = [...all].filter((block) => block.getBoundingClientRect().height > 2);
      const close: string[] = [];
      blocks.slice(1).forEach((block, index) => {
        const above = blocks[index];
        const strip = has(block, ".co-strip") && !above.matches('[data-block="tariffs"]');
        if (!strip && !has(above, box) && !has(block, box)) return;
        const air = block.getBoundingClientRect().top - above.getBoundingClientRect().bottom;
        const names = [above, block].map((node) => node.getAttribute("data-block") || "result");
        if (air < 7.5) close.push(`${names.join(" - ")}: ${Math.round(air)}px`);
      });
      return { close, boxes: blocks.filter((block) => has(block, `${box}, .co-strip`)).length };
    });
    expect(boxes, JSON.stringify(item)).toBeGreaterThan(0);
    expect.soft(close, JSON.stringify(item)).toEqual([]);
  }
});

test("words, the balance and the delivery are rows of a window of lines", async ({ page }) => {
  const row = (window: Locator, selector: string) =>
    window.locator(`${selector} >> nth=0`).evaluate((node) => {
      const { backgroundColor, borderWidth, paddingLeft } = getComputedStyle(node);
      return `${backgroundColor}, ${borderWidth}, ${paddingLeft}`;
    });
  const [boxed, under] = ["1px 0px", "0px 0px 1px"].map((l) => `rgba(0, 0, 0, 0), ${l}, 0px`);
  let window = await open(page, "classic", { surface: LINES, set: { description: "card" } });
  expect.soft(await row(window, ".co-text.is-card")).toBe(boxed);
  expect.soft(await row(window, ".balance-discount")).toBe(under);
  window = await open(page, "classic", { surface: LINES, screen: "gift" });
  expect.soft(await row(window, ".co-gift-note")).toBe(under);
});

const [EDGE, FILL] = ["border-top-color", "background-color"];
const CHOSEN: [Options["set"], ...string[]][] = [
  [{ periods: "strip", methods: "list" }, ".co-strip-cell.is-active", ".co-option.is-active"],
  [{ periods: "switch", methods: "tiles" }, ".co-segmented .is-active", ".co-tile.is-active"],
  [{ periods: "cards", methods: "grid" }, ".co-period-card.is-active", ".method-card.active"],
  // The screen of a top-up: it has no periods.
  [undefined, ".co-sum-presets button.is-active"],
];

for (const palette of ["theme", "paper", "studio"]) {
  test(`everything chosen has one colour in the ${palette} palette`, async ({ page }) => {
    for (const theme of ["dark", "light"]) {
      // Ink on paper, and in the dark the colour of the tariff or of the picture.
      const own = palette === "theme" ? "--accent" : theme === "dark" ? "--co-hue" : "--text";
      for (const [set, ...selectors] of CHOSEN) {
        const screen = set ? "first_purchase" : "balance_topup";
        const window = await open(page, "classic", { screen, set, theme, surface: { palette } });
        const wanted = selectors.map((name): Part => [name, /segm/.test(name) ? FILL : EDGE]);
        const [expected, ...found] = await colours(window, [own, "--co-selected", ...wanted]);
        expect.soft(found, `${theme}: ${selectors}`).toEqual(found.map(() => expected));
        if (set?.periods !== "strip") continue;
        const [chosen, fill, ground] = (
          await colours(window, [own, [".co-strip-cell.is-active", FILL], "--co-ground"])
        ).map((colour) => colour.split(",").map(Number));
        const far = (one: number[]) => Math.hypot(...one.map((value, at) => value - ground[at]));
        const share = far(fill) / far(chosen);
        // Only a cell on light paper is filled; any other is tinted.
        const [least, most] = palette === "paper" && theme === "light" ? [0.9, 1.1] : [0.05, 0.4];
        expect.soft(share, `${theme}: the fill of a strip`).toBeGreaterThan(least);
        expect.soft(share, `${theme}: the fill of a strip`).toBeLessThan(most);
      }
    }
  });
}

test("steps, the arrow of a pair and a new device are lit as what is chosen", async ({ page }) => {
  const cases: [string, Options, string][] = [
    ["steps", {}, ".co-progress span.is-done::after"],
    ["showcase", { screen: "tariff_change" }, ".co-pair-arrow"],
    ["showcase", { screen: "addon" }, ".co-place.is-added"],
  ];
  for (const palette of ["paper", "studio"]) {
    for (const [template, options, selector] of cases) {
      const window = await open(page, template, { ...options, surface: { palette } });
      const wanted = ["--co-hue", "--co-selected", [selector, FILL] as Part];
      const [hue, ...found] = await colours(window, wanted);
      expect.soft(found, `${palette}: ${selector}`).toEqual([hue, hue]);
    }
  }
});

test("the light of a tariff without a colour of its own is not grey", async ({ page }) => {
  for (const palette of ["paper", "studio"]) {
    for (const theme of ["dark", "light"]) {
      const window = await open(page, "classic", {
        backdrop: "tariff",
        theme,
        surface: { palette },
      });
      const shown: Part = [".co-backdrop", "--co-backdrop-light"];
      const [hue, found] = await colours(window, ["--co-hue", shown]);
      expect.soft(found, `${palette}, ${theme}`).toBe(hue);
    }
  }
});

test("pictures on the cards leave their light behind the window", async ({ page }) => {
  const window = await open(page, "showcase", { backdrop: "picture" });
  await expect(window.locator(".co-carousel img").first()).toBeVisible();
  await expect(window.locator(".co-backdrop")).toHaveCount(1);
  const box = (await window.locator(".co-backdrop").boundingBox())!;
  expect(box.width).toBe(PHONE.width);
  expect(box.height).toBeGreaterThan(300);
});

test("a picture over an add-on is seen where the choices do not fit", async ({ page }) => {
  for (const edges of ["cards", "lines"]) {
    const look = { backdrop: "picture", surface: { edges } };
    const window = await open(page, "showcase", { screen: "addon", ...look });
    const room = window.locator(".co-picture-room");
    expect.soft((await room.boundingBox())!.height, edges).toBeGreaterThanOrEqual(100);
    const strength = await room.evaluate((node) =>
      getComputedStyle(node).getPropertyValue("--co-picture-strength")
    );
    expect.soft(Number(strength), edges).toBeGreaterThan(0);
  }
});

test("the caption of one's own tariff is as wide as its words", async ({ page }) => {
  for (const show of [["label"], ["image", "label"]]) {
    const look = { backdrop: "picture", tariffs: { standard: { label: LABEL } } };
    const set = { tariffs: { show, current: "row" } };
    const window = await open(page, "steps", { screen: "renewal", set, ...look });
    const pill = window.locator(".co-current-tariff > .co-pill");
    const spare = await pill.evaluate((node) => {
      const words = document.createRange();
      words.selectNodeContents(node);
      const pads = 2 * parseFloat(getComputedStyle(node).paddingLeft);
      return node.getBoundingClientRect().width - words.getBoundingClientRect().width - pads;
    });
    expect.soft(spare, show.join()).toBeLessThan(3);
  }
});

test("a discount mark goes under the value and breaks no word", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  const window = await open(page, "poster", { set: { periods: { view: "strip", badge: 3 } } });
  const cell = window.locator(".co-strip-cell", { has: page.locator(".co-strip-mark") });
  await expect(cell.locator(".co-strip-label")).toHaveText("3 месяца");
  await expect.soft(window.locator(".co-strip.has-mark-under")).toHaveCount(1);
  const under = await gap(cell.locator(".co-strip-value"), cell.locator(".co-strip-mark"));
  expect.soft(under).toBeGreaterThanOrEqual(0);
  const label = (await cell.locator(".co-strip-label").boundingBox())!;
  expect.soft(label.height, "one line").toBeLessThan(24);
});

test("another amount keeps off the ready ones", async ({ page }) => {
  for (const look of ["poster lines 8", "poster cards 12", "prism cards 12"]) {
    const [template, edges, least] = look.split(" ");
    const window = await open(page, template, { screen: "balance_topup", surface: { edges } });
    const strip = window.locator('[data-block="amount"] > .co-strip');
    const air = await gap(strip, window.locator(".co-strip + .co-disclosure"));
    expect.soft(air, look).toBeGreaterThanOrEqual(Number(least));
  }
});

test("captions stand closer to their box than to the one above", async ({ page }) => {
  const caption = { label: LABEL };
  const cases: [Case, string][] = [
    ...["tiles", "list", "cards", "switch"].map((view): [Case, string] => [
      ["classic", { surface: LINES, set: { periods: { view, ...caption } } }],
      "periods",
    ]),
    [["classic", { surface: LINES, set: { methods: "grid" } }], "methods"],
    [["classic", { surface: LINES, set: { methods: "select", promo: caption } }], "promo"],
    [["poster", { cases: "premium-addon", set: { addons: caption } }], "addons"],
  ];
  for (const [item, type] of cases) {
    const window = await open(page, ...item);
    const air = await window.locator(`[data-block="${type}"]`).evaluate((block) => {
      const words = block.querySelector(":scope > .checkout-block-caption")!;
      let above = block.previousElementSibling!;
      // A block with nothing to sell, or what is only read aloud, takes no place.
      while (above.getBoundingClientRect().height < 2) above = above.previousElementSibling!;
      let box = words.nextElementSibling!;
      while (box.getBoundingClientRect().height < 2) box = box.nextElementSibling!;
      const own = words.getBoundingClientRect();
      return {
        over: Math.round(own.top - above.getBoundingClientRect().bottom),
        under: Math.round(box.getBoundingClientRect().top - own.bottom),
      };
    });
    expect.soft(air.over, `${JSON.stringify(item)}: over ${type}`).toBeGreaterThanOrEqual(16);
    // The rows of add-ons have their own air between the lines.
    if (type !== "addons")
      expect.soft(air.under, `${JSON.stringify(item)}: ${type}`).toBeGreaterThanOrEqual(8);
  }
});

test("the name in front is marked by the colour of what is chosen", async ({ page }) => {
  const name = ".co-names button.is-active";
  const vars = ["--co-selected", "--co-hue", "--text"];
  for (const look of ["theme dark", "paper dark", "studio dark", "paper light"]) {
    const [palette, theme] = look.split(" ");
    const set = { tariffs: { switcher: "names" } };
    const window = await open(page, "poster", { set, theme, surface: { palette } });
    const [selected, hue, text] = await colours(window, vars);
    const [line, fill] = await colours(window, [
      [name, "box-shadow"],
      [name, FILL],
    ]);
    // On paper the name is in ink, and only the line over it is coloured.
    if (theme === "light") {
      expect.soft(fill, theme).toBe(text);
      expect.soft(line, theme).not.toBe(text);
    } else {
      expect.soft(line, `${palette}: the line`).toBe(palette === "theme" ? selected : hue);
      expect.soft(fill, `${palette}: the fill`).not.toBe(text);
    }
  }
});

test("a split window without a picture has no empty half", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  const split = { phone: "page", desktop: "split" };
  let window = await open(page, "poster", { backdrop: "none" });
  const card = (await window.boundingBox())!;
  const lead = (await window.locator('.co-choices > [data-block="tariffs"]').boundingBox())!;
  const middle = (lead.y + lead.height / 2 - card.y) / card.height;
  expect.soft(middle, "the tariff").toBeGreaterThan(0.38);
  expect.soft(middle, "the tariff").toBeLessThan(0.65);
  window = await open(page, "compact", { screen: "balance_topup", window: split });
  const box = (await window.locator('.co-choices > [data-block="amount"]').boundingBox())!;
  expect.soft(box.x + box.width, "the amount").toBeLessThan(card.x + card.width * 0.55);
});

test("the largest title of a wide window is larger than a large one", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  const sizes: number[] = [];
  for (const title of ["l", "xl"]) {
    const options = { screen: "tariff_change", typography: { title } };
    const window = await open(page, "showcase", options);
    await expect(window).toHaveAttribute("data-window", "wide");
    const size = (node: Element) => parseFloat(getComputedStyle(node).fontSize);
    sizes.push(await window.locator(".co-title").first().evaluate(size));
  }
  expect(sizes[1]).toBeGreaterThan(sizes[0]);
});

test("own words of the shop keep off what stands over them", async ({ page }) => {
  for (const [type, view] of [
    ["periods", "strip"],
    ["methods", "row"],
    ["balance", "switch"],
  ]) {
    const window = await open(page, "compact", {
      surface: LINES,
      set: { [type]: view },
      change: (blocks) =>
        blocks.flatMap((block) =>
          block.type === type
            ? [block, { id: "words", type: "text", view: "plain", text: LABEL }]
            : [block]
        ),
    });
    const words = window.locator('[data-block="text"]');
    const air = await gap(window.locator(`[data-block="${type}"]`), words);
    expect.soft(air, `under ${type}`).toBeGreaterThanOrEqual(12);
  }
});

test("a picture under the header is as bright as it is", async ({ page }) => {
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>';
  const image = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
  const window = await open(page, "compact", {
    backdrop: "picture",
    tariffs: { standard: { image } },
  });
  await expect(window).toHaveAttribute("data-scene", "below");
  const shade = await window
    .locator(".co-scene .co-art.is-own")
    .first()
    .evaluate((art) => getComputedStyle(art, "::after").content);
  expect(shade).toBe("none");
});

test("the tariff that is left does not stain a picture of the whole screen", async ({ page }) => {
  const before = ".co-scene-before";
  let window = await open(page, "poster", { screen: "tariff_change" });
  await expect(window.locator(before)).toHaveCount(1);
  window = await open(page, "poster", { screen: "tariff_change", picture: "builtin:coin" });
  await expect(window.locator(".co-scene")).toHaveCount(1);
  await expect(window.locator(before)).toHaveCount(0);
});

test("the button follows the last row of a screen with nothing behind it", async ({ page }) => {
  const button = ".payment-submit-button";
  const place = async (options: Options) => {
    const window = await open(page, "prism", { backdrop: "none", ...options });
    const box = (await window.locator(button).boundingBox())!;
    const last = window.locator(".co-step > *").last();
    return { air: await gap(last, window.locator(button)), end: box.y + box.height };
  };
  const short = await place({ screen: "balance_topup" });
  expect.soft(short.air, "under the last row").toBeLessThanOrEqual(40);
  expect.soft(short.end, "a short screen").toBeLessThan(PHONE.height * 0.75);
  // The same place on every step, and the edge of the screen under a picture.
  expect.soft((await place({ flow: "steps" })).end, "steps").toBeGreaterThan(PHONE.height - 40);
  const pictured = await place({ screen: "balance_topup", backdrop: "object" });
  expect.soft(pictured.end, "a picture").toBeGreaterThan(PHONE.height - 60);
  // With more rows than fit it stays in sight at the edge.
  await page.setViewportSize({ width: 390, height: 500 });
  const long = await place({});
  expect.soft(long.end, "a low screen").toBeLessThanOrEqual(500);
  expect.soft(long.end, "a low screen").toBeGreaterThan(460);
});

test("a chosen tab is in ink on light paper, its caption and dots are coloured", async ({
  page,
}) => {
  const tariffs = { standard: { accent: "#e0559b", label: LABEL } };
  for (const palette of ["paper", "studio"]) {
    for (const theme of ["light", "dark"]) {
      const look = { theme, surface: { palette }, tariffs };
      const name = `${palette} ${theme}`;
      let window = await open(page, "compact", { ...look, backdrop: "object" });
      const [selected, tab, pill, accent] = await colours(window, [
        "--co-selected",
        [".co-tariff-tabs .is-active", FILL],
        [".co-tariff-tab-description .co-pill", FILL],
        "--co-accent",
      ]);
      expect.soft(tab, `${name}: the tab`).toBe(selected);
      expect.soft(pill, `${name}: the caption`).toBe(accent);
      window = await open(page, "showcase", look);
      const [dot, lead] = await colours(window, [
        [".co-carousel-dot.is-active", FILL],
        "--co-accent",
      ]);
      expect.soft(dot, `${name}: the dot`).toBe(lead);
    }
  }
});

test("a list of methods opened over a window is in its colours", async ({ page }) => {
  for (const look of ["theme dark", "paper dark", "studio dark", "paper light", "studio light"]) {
    const [palette, theme] = look.split(" ");
    const window = await open(page, "compact", {
      theme,
      set: { methods: "select" },
      surface: { palette, corners: "square" },
    });
    const [panel, ink, selected] = await colours(window, ["--panel", "--text", "--co-selected"]);
    await window.locator(".payment-method-select-trigger").click();
    const list = page.locator(".payment-method-select-content");
    await expect(list).toHaveAttribute("data-checkout-look", "");
    await list.evaluate((node) =>
      Promise.allSettled(node.getAnimations({ subtree: true }).map((turn) => turn.finished))
    );
    // The list itself is asked as a window is: it has the same variables.
    const [own, words, chosen, tick] = await colours(list, [
      "--panel",
      "--text",
      "--co-selected",
      [".payment-method-select-item[data-selected] .payment-method-select-check", "color"],
    ]);
    expect.soft([own, words, chosen], look).toEqual([panel, ink, selected]);
    expect.soft(tick, `${look}: the tick`).toBe(selected);
    const drawn = await list.evaluate((node) => {
      const name = node.querySelector(".payment-method-select-item > span")!;
      const icon = node.querySelector(".payment-method-select-item > :first-child")!;
      const style = getComputedStyle(node);
      const left = name.getBoundingClientRect().left - icon.getBoundingClientRect().right;
      return { radius: style.borderRadius, left };
    });
    expect.soft(drawn.radius, look).toBe("0px");
    expect.soft(drawn.left, `${look}: the name is beside its icon`).toBeLessThan(16);
    await page.keyboard.press("Escape");
  }
});

test("a row that opens has an arrow, and its list is not left under the button", async ({
  page,
}) => {
  for (const [template, edges] of [
    ["prism", "lines"],
    ["poster", "lines"],
    ["compact", "cards"],
  ]) {
    const set = { methods: "row" };
    const window = await open(page, template, { set, surface: { edges } });
    const block = window.locator('[data-block="methods"]');
    const arrow = block.locator(".co-row-value > svg").last();
    await expect(arrow, template).toBeVisible();
    await block.locator(".co-row-button").click();
    const list = block.locator(".co-disclosure-body");
    const button = window.locator(".payment-submit-button");
    const hidden = async () => -(await gap(list, button));
    await expect.poll(hidden, { message: template }).toBeLessThanOrEqual(0);
  }
});
