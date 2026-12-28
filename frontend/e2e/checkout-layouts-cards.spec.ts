import { expect, test, type Locator, type Page } from "@playwright/test";
import builtins from "../src/lib/checkout/builtinLayouts.generated.json" with { type: "json" };

// Tariffs as cards in a window of any size, the one colour of a window, and what the
// owner's "Density" does to it.

const PHONE = { width: 390, height: 844 };
const LAPTOP = { width: 1366, height: 768 };
const WIDE = { width: 1920, height: 1080 };

type Block = Record<string, unknown> & { type: string };
type Screen = Record<string, unknown> & { blocks?: Block[] };
type Layout = Screen & { scenarios: Record<string, Screen> };
const LAYOUTS = builtins as unknown as Record<string, Layout>;
const TEMPLATES = ["steps", "compact", "showcase", "poster", "prism"];

const ADDRESSES = {
  purchase: ["home?mock=checkout-tariffs", "open-payment"],
  renewal: ["home?mock=checkout-tariffs-renewal", "open-payment"],
  change: ["home?mock=checkout-tariffs-renewal", "open-tariff-change"],
  addon: ["devices?mock=devices", "open-device-topup"],
  topup: ["home?mock=user-balance", "open-balance-topup"],
  gift: ["invite?mock=checkout-tariffs-renewal", ""],
} as const;

async function open(
  page: Page,
  name: keyof typeof ADDRESSES,
  layout: unknown,
  query = ""
): Promise<Locator> {
  const [address, action] = ADDRESSES[name];
  const key = typeof layout === "string" ? layout : encodeURIComponent(JSON.stringify(layout));
  await page.goto(`/demo/runtime/${address}&checkout_layout=${key}${query}`);
  const button = action
    ? page.locator(`[data-webapp-action="${action}"]:visible`).first()
    : page.getByRole("button", { name: /Подарить/ }).first();
  await button.click();
  const window = page.locator(".checkout");
  await expect(window.locator(".payment-submit-button")).toBeVisible();
  // The window has come, and its cards know their width.
  await page.waitForTimeout(700);
  return window;
}

/** A copy of the prism whose gift is chosen from cards, step by step, in the tariff's light. */
function cards(change: Record<string, unknown> = {}, block: Record<string, unknown> = {}): Layout {
  const { scenarios } = LAYOUTS.prism;
  const blocks = scenarios.gift.blocks!.map((item) => {
    if (item.type === "header") return { type: "header", view: "bar" };
    if (item.type !== "tariffs") return item;
    const show = ["image", "description", "traffic", "devices", "from_price"];
    return { type: "tariffs", view: "carousel", show, figures: true, ...block };
  });
  const gift = {
    ...scenarios.gift,
    blocks,
    backdrop: "tariff",
    picture: "tariff",
    flow: "steps",
    window: { phone: "page", desktop: "page" },
    ...change,
  };
  return { based_on: "prism", scenarios: { ...scenarios, gift } } as unknown as Layout;
}

/** The air over and under the cards, between the header and the button. */
const air = (window: Locator) =>
  window.evaluate((card) => {
    const box = (query: string) => card.querySelector(query)!.getBoundingClientRect();
    const choice = box(".co-step > .checkout-block[data-block='tariffs']");
    return {
      over: choice.top - box(".dialog-head .co-header").bottom,
      under: box(".dialog-footer").top - choice.bottom,
    };
  });

for (const [name, size] of Object.entries({ phone: PHONE, laptop: LAPTOP, wide: WIDE })) {
  test(`${name}: a step of cards alone stands in the middle, whole`, async ({ page }) => {
    await page.setViewportSize(size);
    for (const view of ["carousel", "grid"]) {
      const window = await open(page, "gift", cards({}, { view }));
      const { over, under } = await air(window);
      expect(over, view).toBeGreaterThan(8);
      expect(Math.abs(over - under), view).toBeLessThan(24);
    }
    // The other steps begin under the header.
    const window = await open(page, "gift", cards());
    for (let step = 0; step < 2; step += 1) {
      await window.locator(".payment-submit-button").click();
      await page.waitForTimeout(500);
      const gap = await window.evaluate(
        (card) =>
          card.querySelector(".co-step > *")!.getBoundingClientRect().top -
          card.querySelector(".dialog-head .co-header")!.getBoundingClientRect().bottom
      );
      expect(gap).toBeLessThan(40);
    }
  });
}

test("with a lot under them the cards stand at the top", async ({ page }) => {
  await page.setViewportSize(PHONE);
  const window = await open(page, "purchase", "showcase");
  const top = await window.evaluate(
    (card) =>
      card.querySelector(".co-carousel")!.getBoundingClientRect().top -
      card.querySelector(".dialog-head .co-header")!.getBoundingClientRect().bottom
  );
  expect(top).toBeLessThan(40);
  const scrolls = await window
    .locator(".scroll-area__viewport")
    .evaluate((node) => node.scrollHeight - node.clientHeight);
  expect(scrolls).toBeGreaterThan(100);
});

test("a computer shows every card whole: the row is as wide as the screen", async ({ page }) => {
  for (const size of [LAPTOP, WIDE]) {
    await page.setViewportSize(size);
    const window = await open(page, "gift", cards());
    const row = (await window.locator(".co-carousel").boundingBox())!;
    expect(row.width).toBeGreaterThan(size.width - 24);
    const boxes = await window.locator(".co-tariff-card").evaluateAll((nodes) =>
      nodes.map((node) => {
        const { left, right } = node.getBoundingClientRect();
        return { left, right };
      })
    );
    expect(boxes).toHaveLength(4);
    for (const { left, right } of boxes) {
      expect(left).toBeGreaterThan(0);
      expect(right).toBeLessThan(size.width);
    }
    // What is read and pressed keeps to its column.
    await window.locator(".payment-submit-button").click();
    const strip = (await window.locator(".co-strip").first().boundingBox())!;
    expect(strip.width).toBeLessThanOrEqual(560.5);
    const sideways = await window
      .locator(".scroll-area__viewport")
      .evaluate((node) => node.scrollWidth - node.clientWidth);
    expect(sideways).toBe(0);
  }
});

test("in a column the neighbours go out towards its edges", async ({ page }) => {
  // Too narrow for four cards side by side: one stands in front, two look out.
  await page.setViewportSize({ width: 1030, height: 800 });
  const window = await open(page, "purchase", "showcase");
  const carousel = window.locator(".co-choices .co-carousel");
  await expect(carousel).not.toHaveClass(/is-flat/);
  await expect(carousel).toHaveCSS("mask-image", /linear-gradient/);
  await window.locator(".co-carousel-card.is-active").click();
});

test("a card, its light, the tiles and the button are of one colour", async ({ page }) => {
  await page.setViewportSize(PHONE);
  const read = (window: Locator) =>
    window.evaluate((card) => {
      const of = (node: Element, property: string) =>
        getComputedStyle(node).getPropertyValue(property).trim().toLowerCase();
      const active = card.querySelector(".co-tariff-card.is-active")!;
      return {
        window: (card as HTMLElement).style.getPropertyValue("--co-accent").trim().toLowerCase(),
        light: of(card.querySelector(".co-backdrop")!, "--co-glow"),
        card: of(active, "--tariff-accent"),
        border: getComputedStyle(active).borderTopColor,
      };
    });
  const cases = {
    // A colour of its own.
    "#ff8800": { layout: { ...cards(), tariffs: { standard: { accent: "#ff8800" } } } },
    // The figure it is seen with.
    figure: { layout: cards() },
    // Cards without pictures: the colour the print of the window is made for.
    "#8d7bff": { layout: cards({}, { show: ["description", "traffic"] }) },
  };
  /** The green of the demo's theme, which used to lead the cards alone. */
  const theme = "rgb(25, 230, 140)";
  for (const [expected, { layout }] of Object.entries(cases)) {
    const window = await open(page, "gift", layout);
    const seen = await read(window);
    expect(seen.window, expected).toMatch(/^#[0-9a-f]{6}$/);
    expect([seen.light, seen.card], expected).toEqual([seen.window, seen.window]);
    expect(seen.border, expected).not.toBe(theme);
    if (expected.startsWith("#")) expect(seen.window).toBe(expected);
    // The chosen tile of the next step takes it from the window.
    await window.locator(".payment-submit-button").click();
    const tile = window.locator(".co-strip-cell.is-active");
    await expect(tile).toBeVisible();
    expect(
      await tile.evaluate((node) => getComputedStyle(node).getPropertyValue("--co-accent"))
    ).toContain(seen.window);
  }
});

test.describe("density", () => {
  const LEVELS = ["compact", "regular", "relaxed"] as const;

  function withDensity(name: string, density: string): Layout {
    const { scenarios } = LAYOUTS[name];
    return {
      based_on: name,
      density,
      scenarios: Object.fromEntries(
        Object.entries(scenarios).map(([key, screen]) => [key, { ...screen, density }])
      ),
    } as unknown as Layout;
  }

  /** Heights of everything that is pressed or read as one piece, and what is too low to press. */
  const measure = (window: Locator) =>
    window.evaluate((card) => {
      const pieces = [
        ".co-tariff-card.is-active",
        ".co-option",
        ".co-tile",
        ".co-strip-cell",
        ".co-segmented button",
        ".co-sum-presets button",
        ".co-row-button",
        ".co-change",
        ".co-plate",
        ".co-lead-piece",
        ".co-names button",
        ".co-pair-card",
        ".co-current",
      ];
      const heights: Record<string, number> = {};
      for (const query of pieces) {
        const node = [...card.querySelectorAll<HTMLElement>(query)].find((one) => one.offsetHeight);
        if (node) heights[query] = node.offsetHeight;
      }
      const low = [
        ...card.querySelectorAll<HTMLElement>(
          "button:not(.co-carousel-dot, .co-stepper-button, .co-turner-parts), [role=radio]"
        ),
      ]
        .filter((node) => node.offsetWidth > 4 && node.offsetHeight > 4)
        .filter(
          (node) => node.offsetHeight < 43.5 && !node.matches("[role=switch], [role=checkbox]")
        )
        .map((node) => `${node.className} ${node.offsetHeight}`);
      return { heights, low };
    });

  for (const template of TEMPLATES) {
    test(`${template}: three positions are three sizes on every screen`, async ({ page }) => {
      await page.setViewportSize(PHONE);
      for (const screen of Object.keys(ADDRESSES) as (keyof typeof ADDRESSES)[]) {
        const seen = [];
        for (const level of LEVELS) {
          seen.push(await measure(await open(page, screen, withDensity(template, level))));
        }
        const [compact, regular, relaxed] = seen;
        const name = `${template} ${screen}`;
        expect(Object.keys(regular.heights).length, name).toBeGreaterThan(0);
        const steps = Object.keys(regular.heights).map((query) => ({
          query,
          less: regular.heights[query] - compact.heights[query],
          more: relaxed.heights[query] - regular.heights[query],
        }));
        // Nothing grows where it should give way, and the most of it is seen at a glance.
        expect(
          steps.filter(({ less, more }) => less < 0 || more < 0),
          name
        ).toEqual([]);
        expect(Math.max(...steps.map(({ less }) => less)), name).toBeGreaterThanOrEqual(6);
        expect(Math.max(...steps.map(({ more }) => more)), name).toBeGreaterThanOrEqual(10);
        for (const { low } of seen) expect(low, name).toEqual([]);
      }
    });
  }

  test("cards of tariffs get wider with the air around them", async ({ page }) => {
    for (const size of [PHONE, WIDE]) {
      await page.setViewportSize(size);
      const widths = [];
      for (const density of LEVELS) {
        const window = await open(page, "gift", cards({ density }));
        const box = (await window.locator(".co-tariff-card.is-active").boundingBox())!;
        widths.push(box.width);
      }
      expect(widths[1] - widths[0]).toBeGreaterThan(20);
      expect(widths[2] - widths[1]).toBeGreaterThan(20);
    }
  });
});
