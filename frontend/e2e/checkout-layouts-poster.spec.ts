import { expect, test, type Locator, type Page } from "@playwright/test";
import { chooseMedia, mediaWindow, openMedia, setStyle } from "./checkoutEditor";

// The poster template: a picture behind the window, posters of tariffs that turn
// with a finger, strips of choices and the split window of a computer. Its views
// and fields are there for any template, so some checks take them one by one.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 840 };
const THEMES = ["light", "dark", "ascii", "windows95"];

const patch = (layout: Record<string, unknown>) => encodeURIComponent(JSON.stringify(layout));

type Screen = { address: string; action: string; cases?: string };
const SCREENS: Record<string, Screen> = {
  purchase: { address: "home?mock=checkout-tariffs", action: "open-payment" },
  renewal: { address: "home?mock=checkout-tariffs-renewal", action: "open-payment" },
  change: { address: "home?mock=checkout-tariffs-renewal", action: "open-tariff-change" },
  addon: { address: "devices?mock=devices", action: "open-device-topup", cases: "three-devices" },
  topup: { address: "home?mock=user-balance", action: "open-balance-topup" },
  gift: { address: "invite?mock=checkout-tariffs-renewal", action: "" },
};

const errors: string[] = [];

test.use({ actionTimeout: 15_000 });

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

async function open(
  page: Page,
  name: string,
  { layout = "poster", query = "", cases = "" } = {}
): Promise<Locator> {
  const screen = SCREENS[name];
  const special = [screen.cases, cases].filter(Boolean).join(",");
  await page.goto(
    `/demo/runtime/${screen.address}&checkout_layout=${layout}${special ? `&checkout_case=${special}` : ""}${query}`
  );
  if (screen.action) {
    // On a low screen the button may lie under the bottom menu until the page is scrolled.
    const button = page.locator(`[data-webapp-action="${screen.action}"]:visible`).first();
    await button.waitFor();
    await button.evaluate((node: HTMLElement) => node.click());
  } else {
    await page.getByRole("button", { name: "Подарить" }).first().click();
  }
  const window = page.locator(".checkout");
  await expect(window.locator(".payment-submit-button")).toBeVisible();
  return window;
}

const pay = (window: Locator) => window.locator(".payment-submit-button");
/** Rolling digits live in a shadow tree: the sum is what a screen reader says. */
const expectPrice = (window: Locator, price: RegExp) =>
  expect
    .poll(() =>
      pay(window).evaluate((button) => {
        const sums = [...button.querySelectorAll("number-flow-svelte")];
        return (
          sums.pop()?.getAttribute("aria-label") ||
          button.querySelector(".co-pay-price")?.textContent ||
          button.textContent
        )?.trim();
      })
    )
    .toMatch(price);
const front = (window: Locator) =>
  window.locator(".co-lead-title.co-poster-page:not([aria-hidden])");
const names = (window: Locator) => window.locator(".co-names [role=radio]");
const picture = (window: Locator) =>
  window.evaluate((card) => {
    const pages = [...card.querySelectorAll<HTMLElement>(".co-scene-page")];
    const shown = pages.find((page) => Number(getComputedStyle(page).opacity) > 0.9);
    const file = shown?.querySelector<HTMLImageElement>(".co-art-file");
    return file ? file.getAttribute("src")!.split("?")[0].split("/").pop() : "";
  });

/** Nothing sticks out sideways and the pay button can be pressed. */
async function expectTidy(window: Locator): Promise<void> {
  const report = () =>
    window.evaluate((card) => {
      const frame = card.getBoundingClientRect();
      const viewport = card.querySelector(".scroll-area__viewport")!;
      const button = card.querySelector(".payment-submit-button")!;
      const box = button.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      const cut = [...card.querySelectorAll<HTMLElement>(".co-strip-cell, .co-lead-title > span")]
        .filter((node) => !node.closest(".co-poster-page[aria-hidden]"))
        .filter((node) => {
          const { left, right } = node.getBoundingClientRect();
          return left < frame.left - 0.5 || right > frame.right + 0.5;
        }).length;
      return {
        sideways: viewport.scrollWidth - viewport.clientWidth,
        cut,
        onScreen: box.top >= 0 && box.bottom <= innerHeight,
        reachable: Boolean(hit && button.contains(hit)),
      };
    });
  // A poster that is still turning sticks out for a moment.
  await expect.poll(report).toEqual({ sideways: 0, cut: 0, onScreen: true, reachable: true });
}

test("every screen has its picture, says what is bought and can be paid", async ({ page }) => {
  const expected: Record<string, [string, string, string]> = {
    purchase: ["wave-dark.webp", "Стандарт", "190 ₽"],
    renewal: ["blocks-dark.webp", "Стандарт", "190 ₽"],
    change: ["ribbon-dark.webp", "Премиум", "114 ₽"],
    addon: ["orbits-dark.webp", "3 → 4", "120 ₽"],
    topup: ["sun-dark.webp", "300", "300 ₽"],
    gift: ["wave-dark.webp", "Стандарт", "190 ₽"],
  };
  for (const [name, [file, title, price]] of Object.entries(expected)) {
    const window = await open(page, name, { query: "&theme_preview=dark" });
    await expect.poll(() => picture(window)).toBe(file);
    const lead = window.locator(".co-lead-title:not([aria-hidden])").first();
    // Rolling digits are drawn in a shadow tree: what is said is what is read aloud.
    const said = await lead.evaluate((node) =>
      [...node.childNodes]
        .map((child) =>
          child instanceof HTMLElement
            ? child.getAttribute("aria-label") ||
              (child.matches(".co-visually-hidden") ? "" : child.textContent)
            : child.textContent
        )
        .join(" ")
        .replace(/\s+/g, " ")
        .trim()
    );
    expect(said, name).toContain(title);
    await expectPrice(window, new RegExp(`^${price.replace(/\s.*/, "")}`));
    await expectTidy(window);
  }
});

test("a light theme takes the light file and a tiny copy stands in until it loads", async ({
  page,
}) => {
  await page.route("**/checkout-art/wave-light.webp*", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 900));
    await route.continue();
  });
  const requested: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/checkout-art/")) {
      requested.push(request.url().split("?")[0].split("/").pop()!);
    }
  });
  const window = await open(page, "purchase", { query: "&theme_preview=light" });
  const front = window.locator(".co-scene-page").filter({ has: page.locator('[src*="wave-"]') });
  const shown = (name: string) =>
    front.locator(name).evaluate((node) => Number(getComputedStyle(node).opacity));
  expect(await shown(".co-art-tiny")).toBe(1);
  await expect.poll(() => shown(".co-art-file")).toBe(1);
  await expect.poll(() => shown(".co-art-tiny")).toBe(0);
  // One tone of the theme, the tariffs of the store and the grain: nothing else is asked for.
  expect(requested.filter((name) => name.endsWith("-dark.webp"))).toEqual([]);
  expect(new Set(requested).size).toBeLessThanOrEqual(5);
});

test.describe("posters", () => {
  test("turn with a finger, a name and the arrow keys, and the price follows", async ({
    browser,
  }) => {
    const context = await browser.newContext({ viewport: PHONE, hasTouch: true, isMobile: true });
    const page = await context.newPage();
    const window = await open(page, "purchase");
    await expect(front(window)).toHaveText("Стандарт");
    const touch = await context.newCDPSession(page);
    const swipe = async (from: number, to: number, steps = 8) => {
      const point = (x: number, y: number) => ({ touchPoints: [{ x, y }] });
      await touch.send("Input.dispatchTouchEvent", { type: "touchStart", ...point(from, 260) });
      for (let step = 1; step <= steps; step += 1) {
        const x = from + ((to - from) * step) / steps;
        await touch.send("Input.dispatchTouchEvent", { type: "touchMove", ...point(x, 260) });
      }
      await touch.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    };
    await swipe(320, 120);
    await expect(front(window)).toHaveText("Премиум");
    await expectPrice(window, /^380/);
    await expect.poll(() => picture(window)).toMatch(/^ribbon-/);
    // There is nothing after the last one, and a short move changes nothing.
    await swipe(320, 120);
    await expect(front(window)).toHaveText("Премиум");
    await swipe(120, 140);
    await expect(front(window)).toHaveText("Премиум");
    // A quick flick is enough, however short.
    await swipe(120, 165, 2);
    await expect(front(window)).toHaveText("Стандарт");

    await names(window).nth(1).click();
    await expect(front(window)).toHaveText("Базовый");
    await names(window).nth(1).press("ArrowRight");
    await expect(front(window)).toHaveText("Стандарт");
    await expect(names(window).nth(2)).toBeFocused();
    await context.close();
  });

  test("keep the window's height whichever is in front, and names are easy to press", async ({
    page,
  }) => {
    const window = await open(page, "purchase");
    const top = () =>
      window
        .locator('.checkout-block[data-block="periods"]')
        .evaluate((node) => Math.round(node.getBoundingClientRect().top));
    const before = await top();
    for (let index = 0; index < 4; index += 1) {
      await names(window).nth(index).click();
      // The trial has one period, which is named instead of a strip.
      if (index) expect(await top()).toBe(before);
      const box = (await names(window).nth(index).boundingBox())!;
      expect(box.height).toBeGreaterThanOrEqual(44);
      expect(box.width).toBeGreaterThanOrEqual(44);
    }
  });

  test("are chosen by name, and a longer row says that there is more", async ({ page }) => {
    const window = await open(page, "purchase", { cases: "nine-tariffs" });
    const row = window.locator(".co-names");
    await expect(names(window)).toHaveCount(9);
    await expect(names(window).nth(2)).toBeInViewport({ ratio: 1 });
    await expect(row).toHaveAttribute("data-after", "");
    await expect(window.locator(".co-header .co-subtitle")).toHaveText("03 из 09");
    await names(window).nth(2).focus();
    for (let index = 0; index < 6; index += 1) await page.keyboard.press("ArrowRight");
    await expect(front(window)).toHaveText("Семья");
    await expect(names(window).nth(8)).toBeFocused();
    await expect(names(window).nth(8)).toBeInViewport({ ratio: 1 });
    await expect(row).toHaveAttribute("data-before", "");
    await expect(row).not.toHaveAttribute("data-after", "");
    await expectTidy(window);
  });

  test("with reduced motion only fade", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const window = await open(page, "purchase");
    await names(window).nth(3).click();
    const moved = await window
      .locator(".co-poster-page")
      .evaluateAll((nodes) =>
        nodes.filter((node) => new DOMMatrix(getComputedStyle(node).transform).e !== 0)
      );
    expect(moved).toEqual([]);
  });
});

/** Whether a customer sees a block: its first row is neither cut, covered nor faded out. */
const seen = (window: Locator, selector: string) =>
  window
    .locator(selector)
    .first()
    .evaluate((node) => {
      const box = node.getBoundingClientRect();
      const y = box.top + Math.min(20, box.height / 2);
      const hit = document.elementFromPoint(box.left + box.width / 2, y);
      return Boolean(hit && node.contains(hit));
    });

test.describe("the picture yields", () => {
  for (const [width, height] of [
    [900, 600],
    [844, 390],
    [667, 375],
    [320, 640],
    [390, 600],
  ]) {
    test(`to the tariff, the period and the method at ${width}×${height}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      const window = await open(page, "purchase");
      for (const part of [
        ".co-poster",
        '[data-block="periods"] .co-strip',
        '[data-block="methods"]',
      ]) {
        await expect.poll(() => seen(window, part), { message: part }).toBe(true);
      }
      await expectTidy(window);
    });
  }

  test("and an automatic renewal never opens out of sight", async ({ page }) => {
    for (const viewport of [PHONE, { width: 844, height: 390 }, { width: 1280, height: 600 }]) {
      await page.setViewportSize(viewport);
      const window = await open(page, "purchase");
      await window.locator(".balance-discount-switch").click();
      const row = window.locator(".balance-recurring-row");
      await expect(row.locator("[role=switch]")).toBeChecked();
      await expect.poll(() => seen(window, ".balance-recurring-row [role=switch]")).toBe(true);
    }
  });

  test("and what is below the edge is announced by a fade", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    const window = await open(page, "purchase");
    const more = () =>
      window.evaluate((card) => Number(card.parentElement!.style.getPropertyValue("--co-below")));
    const arrow = () =>
      window
        .locator(".dialog-body-scroll")
        .evaluate((node) => Number(getComputedStyle(node, "::after").opacity));
    await expect.poll(more).toBe(1);
    await expect.poll(arrow).toBeCloseTo(0.8);
    const fade = await window
      .locator(".scroll-area__viewport")
      .evaluate((node) => getComputedStyle(node).maskImage);
    expect(fade).toContain("gradient");
    await window
      .locator(".scroll-area__viewport")
      .evaluate((node) => node.scrollTo(0, node.scrollHeight));
    await expect.poll(more).toBe(0);
    await expect.poll(arrow).toBe(0);
  });

  test("to large print of the phone", async ({ browser }) => {
    const context = await browser.newContext({ viewport: PHONE, hasTouch: true, isMobile: true });
    const page = await context.newPage();
    await page.addInitScript(() => {
      addEventListener("DOMContentLoaded", () => {
        const style = document.createElement("style");
        // What the Android WebView does with the system's setting.
        style.textContent =
          "*{-webkit-text-size-adjust:200%!important;text-size-adjust:200%!important}";
        document.head.append(style);
      });
    });
    const window = await open(page, "renewal");
    await expect(window.locator("xpath=..")).toHaveAttribute("data-large-text", "huge");
    const name = window.locator(".co-lead-title > span").first();
    expect(await name.evaluate((node) => node.getClientRects().length)).toBe(1);
    await expectTidy(window);
    await context.close();
  });
});

test("a picture goes out into the colour of its tariff, with no dark shape round the words", async ({
  page,
}) => {
  const glow = (window: Locator) =>
    window
      .locator(".co-scene-glow")
      .evaluate((node) => getComputedStyle(node).getPropertyValue("--co-scene-glow"));
  let window = await open(page, "purchase", { query: "&theme_preview=dark" });
  const ground = await front(window)
    .locator("> span")
    .first()
    .evaluate((node) => getComputedStyle(node, "::before").backgroundColor);
  expect(ground).toBe("rgba(0, 0, 0, 0)");
  const first = await glow(window);
  expect(first).toMatch(/0\.18\)$/);
  await names(window).last().click();
  // The next colour comes by degrees and stays as faint as the one before.
  await expect.poll(() => glow(window)).not.toBe(first);
  await expect.poll(() => glow(window)).toMatch(/^color\(srgb .*0\.18\)$/);

  // Paper stays clean.
  window = await open(page, "purchase", { query: "&theme_preview=light" });
  await expect(window.locator(".co-scene-art")).toHaveCount(1);
  await expect(window.locator(".co-scene-glow")).toHaveCount(0);
});

test("landscape posters without a tariff switcher fade across the whole picture", async ({
  page,
}) => {
  await page.setViewportSize({ width: 844, height: 390 });
  for (const screen of ["renewal", "addon", "topup"]) {
    const window = await open(page, screen, { query: "&theme_preview=dark" });
    await expect(window.locator(".co-names")).toHaveCount(0);
    await expect(window.locator(".co-scene-art")).not.toHaveCSS("mask-image", "none");
    const backgrounds = await window
      .locator(".co-lead-title, .co-lead-title > span, .co-lead-text > span, .co-lead-tag")
      .evaluateAll((words) =>
        words.map((word) => getComputedStyle(word, "::before").backgroundColor)
      );
    expect(new Set(backgrounds), screen).toEqual(new Set(["rgba(0, 0, 0, 0)"]));
  }
});

test("an unfinished payment is read on the ground, and the choice stays in sight", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const clone = globalThis.structuredClone;
    globalThis.structuredClone = ((value: unknown, options?: StructuredSerializeOptions) => {
      const copy = clone(value, options) as Record<string, unknown> | null;
      if (copy?.plans && copy.subscription) {
        copy.pending_payment = {
          payment_id: 77,
          amount: 550,
          currency: "RUB",
          provider: "yookassa",
          payment_url: "https://example.com/p",
          months: 3,
          tariff_key: "standard",
          sale_mode: "subscription",
          created_at: "2026-12-12T10:00:00Z",
          status: "pending",
        };
      }
      return copy;
    }) as typeof globalThis.structuredClone;
  });
  const window = await open(page, "purchase");
  const card = window.locator(".pending-payment-card");
  await expect(card).toBeVisible();
  const alpha = await card.evaluate((node) => {
    const context = document.createElement("canvas").getContext("2d")!;
    context.fillStyle = getComputedStyle(node).backgroundColor;
    context.fillRect(0, 0, 1, 1);
    return context.getImageData(0, 0, 1, 1).data[3];
  });
  expect(alpha).toBe(255);
  expect(await seen(window, '[data-block="periods"] .co-strip')).toBe(true);
});

test("a subscription without an end is promised no date in any template", async ({ page }) => {
  for (const layout of ["steps", "compact", "showcase", "poster"]) {
    for (const viewport of [PHONE, DESKTOP]) {
      await page.setViewportSize(viewport);
      const window = await open(page, "renewal", { layout, cases: "endless" });
      await expect(window).toContainText("Навсегда");
      await expect(window).not.toContainText(/20(99|100)|21\d\d/);
    }
  }
});

test("a tariff change shows no picture until its tariff is known", async ({ page }) => {
  await page.goto(`/demo/runtime/${SCREENS.change.address}&checkout_layout=poster`);
  const button = page.locator('[data-webapp-action="open-tariff-change"]:visible').first();
  await button.waitFor();
  await page.evaluate(() => {
    const later = globalThis.setTimeout;
    globalThis.setTimeout = ((run: TimerHandler, delay?: number, ...rest: unknown[]) =>
      later(run, delay === 120 ? 900 : delay, ...rest)) as typeof globalThis.setTimeout;
  });
  await button.click();
  const window_ = page.locator(".checkout");
  await expect(window_.locator(".co-picture-room")).toBeAttached();
  await expect(window_.locator(".co-scene-page")).toHaveCount(0);
  await expect(front(window_)).toHaveText("Премиум");
  await expect.poll(() => picture(window_)).toMatch(/^ribbon-/);
});

test("the font and the size of titles act on every screen of any template", async ({ page }) => {
  test.setTimeout(120_000);
  const title = (window: Locator) =>
    window.locator(".co-lead-title, .co-header .co-title").evaluateAll((nodes) =>
      nodes.map((node) => {
        const { fontFamily, fontSize } = getComputedStyle(node);
        return `${fontFamily.split(",")[0]} ${fontSize}`;
      })
    );
  for (const name of Object.keys(SCREENS)) {
    const looks = [];
    for (const typography of [{ title_font: "theme" }, { title_font: "serif" }]) {
      const layout = patch({ based_on: "compact", typography });
      looks.push(await title(await open(page, name, { layout })));
    }
    expect(looks[1].join(), name).not.toBe(looks[0].join());
    expect(looks[1][0], name).toContain("Checkout Serif");
  }
  for (const viewport of [PHONE, DESKTOP]) {
    await page.setViewportSize(viewport);
    const sizes = [];
    for (const size of ["s", "m", "l", "xl"]) {
      const layout = patch({
        based_on: "poster",
        typography: { title: size, title_font: "serif" },
      });
      const window = await open(page, "change", { layout });
      sizes.push(
        await front(window).evaluate((node) => parseFloat(getComputedStyle(node).fontSize))
      );
    }
    expect(new Set(sizes).size).toBe(4);
    expect([...sizes].sort((a, b) => a - b)).toEqual(sizes);
  }
});

test("the owner's words stand over a strip of ways to change a tariff", async ({ page }) => {
  const blocks = [
    { type: "tariffs", view: "poster" },
    { type: "strategy", view: "strip", label: { ru: "Выберите, как перейти" } },
    { type: "methods", view: "strip" },
    { type: "summary", view: "sticky" },
  ];
  const layout = patch({ based_on: "poster", scenarios: { tariff_change: { blocks } } });
  const window = await open(page, "change", { layout });
  const block = window.locator('[data-block="strategy"]');
  await expect(block.locator(".checkout-block-caption")).toHaveText("Выберите, как перейти");
  await expect(block.getByRole("radiogroup")).toHaveAccessibleName("Выберите, как перейти");
  // Without them the cells say everything.
  const plain = await open(page, "change");
  await expect(plain.locator('[data-block="strategy"] .checkout-block-caption')).toHaveCount(0);
});

test("the ground under the words lies under all of them", async ({ page }) => {
  // The ground is drawn at the bottom of the nearest layer. A layer between the
  // poster and its words would lift one line's ground over the letters of another.
  for (const name of ["purchase", "change", "topup"]) {
    const window = await open(page, name);
    const layers = () =>
      window.evaluate((node) => {
        const found: string[] = [];
        const words = ".co-lead-title > span, .co-lead-text > span, .co-figure";
        for (const word of node.querySelectorAll<HTMLElement>(words)) {
          if (word.closest("[aria-hidden=true], .co-lead-title:has(number-flow-svelte)")) continue;
          let part: HTMLElement | null = word;
          for (; part && !part.matches(".co-poster, .co-lead-piece"); part = part.parentElement) {
            const style = getComputedStyle(part);
            const flat =
              style.zIndex === "auto" &&
              style.transform === "none" &&
              style.opacity === "1" &&
              style.filter === "none" &&
              style.willChange === "auto";
            if (!flat) found.push(part.className);
          }
          if (!part || getComputedStyle(part).zIndex !== "0") found.push("no common layer");
        }
        return found;
      });
    await expect(window.locator(".co-lead-text:visible").first()).toBeVisible();
    await expect.poll(layers, { message: name }).toEqual([]);
  }
});

test("the question before a tariff change is a small window, not an empty screen", async ({
  page,
}) => {
  const window = await open(page, "change");
  await pay(window).click();
  const question = page.locator(".webapp-tariff-change-confirm-dialog");
  await expect(question).toBeVisible();
  await expect(question).toHaveAttribute("data-window", "center");
  await expect
    .poll(() => question.evaluate((card) => card.getBoundingClientRect().height))
    .toBeLessThan(PHONE.height * 0.6);
});

test("a bar at the bottom has one gap under it", async ({ page }) => {
  for (const layout of [
    "showcase",
    patch({
      based_on: "poster",
      blocks: [
        { type: "header", view: "caption" },
        { type: "tariffs", view: "poster" },
        { type: "periods", view: "strip" },
        { type: "methods", view: "strip" },
        { type: "summary", view: "bar" },
      ],
    }),
  ]) {
    const window = await open(page, "purchase", { layout });
    const under = await window.evaluate(
      (card) =>
        card.getBoundingClientRect().bottom -
        card.querySelector(".payment-submit-button")!.getBoundingClientRect().bottom
    );
    expect(under).toBeLessThanOrEqual(26);
    expect(under).toBeGreaterThanOrEqual(18);
  }
});

/** The blocks of a template with one of them changed, moved to a place, or both. */
const BLOCKS = {
  poster: ["caption", "poster", "strip"],
  prism: ["caption", "poster", "strip"],
} as const;
type Block = { type: string; view: string } & Record<string, unknown>;
function blocksOf(key: keyof typeof BLOCKS, screen: string, tariffs: Partial<Block> = {}): Block[] {
  const [header, poster, strip] = BLOCKS[key];
  const own =
    screen === "change"
      ? [
          { type: "compare", view: "changes" },
          { type: "strategy", view: strip },
        ]
      : [{ type: "periods", view: strip, badge: "none" }];
  return [
    { type: "header", view: header },
    { type: "tariffs", view: poster, show: ["image", "description", "traffic"], ...tariffs },
    ...own,
    { type: "methods", view: strip },
    { type: "summary", view: "sticky" },
  ];
}
const withBlocks = (key: string, screen: string, blocks: Block[], more = {}) =>
  patch({
    based_on: key,
    ...(screen === "change" ? { scenarios: { tariff_change: { blocks } } } : { blocks }),
    ...more,
  });

test.describe("any order of blocks", () => {
  for (const key of ["poster", "prism"] as const) {
    test(`keeps the picture of ${key} over the rows and nothing on anything`, async ({ page }) => {
      for (const screen of ["purchase", "change"]) {
        for (const place of [2, 3]) {
          const blocks = blocksOf(key, screen, { figures: true });
          const [tariffs] = blocks.splice(1, 1);
          blocks.splice(place, 0, tariffs);
          const window = await open(page, screen, { layout: withBlocks(key, screen, blocks) });
          await expect(window.locator(".co-picture-room.is-apart")).toBeAttached();
          const report = () =>
            window.evaluate((card) => {
              const step = card.querySelector(".co-step")!;
              const rows = [...step.children].map((row) => row.getBoundingClientRect());
              const choice = card.querySelector(".co-names, .co-beside")!.getBoundingClientRect();
              const lead = card.querySelector(".co-poster")!.getBoundingClientRect();
              const first = card.querySelector(".co-step > :nth-child(2)")!.getBoundingClientRect();
              const end = parseFloat(
                card.parentElement!.style.getPropertyValue("--co-picture-end")
              );
              return {
                laid: rows.every((row, index) => !index || row.top >= rows[index - 1].bottom - 0.5),
                inside: choice.top >= lead.top - 0.5 && choice.bottom <= lead.bottom + 0.5,
                seen: end > 100,
                before: end <= first.top - card.getBoundingClientRect().top + 1,
              };
            });
          await expect.poll(report, { message: `${key} ${screen} ${place}` }).toEqual({
            laid: true,
            inside: true,
            seen: true,
            before: true,
          });
          await expectTidy(window);
        }
      }
    });
  }

  test("a header in large print stands over the picture, not on it", async ({ page }) => {
    for (const key of ["poster", "prism"] as const) {
      for (const view of ["hero", "center", "bar"]) {
        const blocks = blocksOf(key, "purchase");
        blocks[0].view = view;
        const window = await open(page, "purchase", {
          layout: withBlocks(key, "purchase", blocks),
        });
        await expect(window).toHaveAttribute("data-scene", "below");
        const gap = () =>
          window.evaluate((card) => {
            const art = card.querySelector(".co-scene:not(.co-stage), .is-front .co-glass")!;
            const title = card.querySelector(".co-title")!;
            return art.getBoundingClientRect().top - title.getBoundingClientRect().bottom;
          });
        await expect.poll(gap, { message: `${key} ${view}` }).toBeGreaterThanOrEqual(0);
      }
    }
  });
});

test.describe("a tariff's own look", () => {
  const LABEL = { ru: "Выбор друзей" };
  const own = { standard: { label: LABEL, corner: "★" } };

  test("its caption and sign are seen on a poster whatever the cards show", async ({ page }) => {
    for (const key of ["poster", "prism"] as const) {
      for (const screen of ["purchase", "renewal", "gift"]) {
        const layout = patch({ based_on: key, tariffs: own });
        const window = await open(page, screen, { layout });
        const lead = window.locator(".co-poster-page:not([aria-hidden]), .co-lead-piece");
        await expect(
          lead.filter({ hasText: "Выбор друзей" }).first(),
          `${key} ${screen}`
        ).toBeVisible();
        await expect(lead.filter({ hasText: "★" }).first()).toBeVisible();
      }
    }
  });

  test("and in the other views by the template's choice", async ({ page }) => {
    for (const view of ["list", "grid", "carousel", "tabs"]) {
      const blocks = blocksOf("poster", "purchase", { view, show: ["image", "label", "corner"] });
      const layout = withBlocks("poster", "purchase", blocks, { tariffs: own });
      const window = await open(page, "purchase", { layout });
      const block = window.locator('[data-block="tariffs"]');
      await expect(block.getByText("Выбор друзей").first(), view).toBeVisible();
      await expect(block.getByText("★").first(), view).toBeVisible();
    }
  });

  test("a caption changes no picture", async ({ page }) => {
    const plain = await open(page, "purchase");
    const before = await picture(plain);
    const window = await open(page, "purchase", {
      layout: patch({ based_on: "poster", tariffs: own }),
    });
    expect(await picture(window)).toBe(before);
  });

  test("its picture is one and the same on posters, cards and rows", async ({ page }) => {
    const behind = await open(page, "change", {
      // A shop that set no pictures at all.
      layout: patch({ based_on: "poster", tariffs: {} }),
    });
    const file = (await picture(behind))!.replace(/-(light|dark)\.webp$/, "");
    expect(file).not.toBe("");
    for (const view of ["grid", "list", "pair"]) {
      const blocks = blocksOf("poster", "change", { view });
      const layout = withBlocks("poster", "change", blocks, { tariffs: {} });
      const window = await open(page, "change", { layout });
      const block = window.locator('[data-block="tariffs"]');
      await expect(block.locator(".co-emblem"), view).toHaveCount(0);
      await expect(block.locator(`.co-art-file[src*="/${file}-"]`).first(), view).toBeAttached();
    }
    // A template without pictures keeps the letters.
    const letters = await open(page, "purchase", {
      layout: patch({ based_on: "showcase", tariffs: {} }),
    });
    await expect(letters.locator(".co-emblem").first()).toBeVisible();
  });
});

test("small things of the poster are whole", async ({ page }) => {
  const window = await open(page, "purchase", { query: "&theme_preview=dark" });
  // One count of tariffs, not two.
  await expect(window.locator(".co-header .co-subtitle")).toHaveText("03 из 04");
  await expect(window.locator(".co-header-number")).toHaveCount(0);
  // A strip has both its ends, and the last cell chosen has a line on the right too.
  const strip = window.locator('[data-block="periods"] .co-strip');
  await expect(strip).toHaveCSS("border-right-width", "1px");
  await expect(strip.locator(".co-strip-cell").first()).not.toHaveCSS(
    "border-left-color",
    "rgba(0, 0, 0, 0)"
  );
  await strip.locator(".co-strip-cell").last().click();
  const reach = await strip.locator(".co-strip-cell.is-active").evaluate((cell) => {
    const glow = /0px 0px (\d+)px/.exec(getComputedStyle(cell).boxShadow);
    const room = cell.closest(".dialog-card")!.getBoundingClientRect().right;
    return room - cell.getBoundingClientRect().right - Number(glow?.[1]);
  });
  expect(reach).toBeGreaterThan(0);
  // Prices to choose from do not roll; the sum to pay does.
  await expect(strip.locator("number-flow-svelte")).toHaveCount(0);
  await expect(pay(window).locator("number-flow-svelte")).not.toHaveCount(0);
});

test("a switch and tabs that do not fit scroll to what is chosen", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  const window = await open(page, "purchase", { layout: "compact", cases: "seven-periods" });
  const periods = window.locator('[data-block="periods"] .co-segmented');
  await expect(periods).toHaveAttribute("data-after", "");
  await periods.locator("button").last().click();
  await expect(periods).not.toHaveAttribute("data-after", "");
  await expect(periods.locator("button").last()).toBeInViewport({ ratio: 1 });
  await page.setViewportSize({ width: 320, height: 640 });
  const narrow = await open(page, "purchase", { layout: "compact" });
  const cut = await narrow
    .locator(".co-tariff-tabs button")
    .evaluateAll((nodes) => nodes.filter((node) => node.scrollWidth > node.clientWidth + 1).length);
  expect(cut).toBe(0);
  await expectTidy(narrow);
});

test("the chosen price is read on white glass over paper", async ({ page }) => {
  const layout = patch({
    based_on: "prism",
    surface: { corners: "theme", edges: "lines", palette: "paper", lead: "plate", tiles: "glass" },
  });
  const window = await open(page, "purchase", { layout, query: "&theme_preview=light" });
  const value = window.locator(".co-strip-cell.is-active .co-strip-value").first();
  const red = await value.evaluate((node) => Number(/\d+/.exec(getComputedStyle(node).color)?.[0]));
  expect(red).toBeLessThan(60);
});

test("special customers get a tidy window on small and large phones", async ({ page }) => {
  test.setTimeout(150_000);
  const cases: [string, string][] = [
    ["purchase", "long-names"],
    ["purchase", "seven-periods"],
    ["purchase", "no-description"],
    ["purchase", "stars-only"],
    ["purchase", "suggested-promo"],
    ["purchase", "free-promo"],
    ["purchase", "no-tariffs"],
    ["purchase", "paid-limit"],
    ["renewal", "retired-tariff"],
    ["renewal", "endless"],
    ["renewal", "hwid-renewal"],
    ["change", "change-kinds"],
    ["addon", "unknown-devices"],
  ];
  for (const size of [PHONE, { width: 320, height: 640 }]) {
    await page.setViewportSize(size);
    for (const [name, special] of cases) {
      const window = await open(page, name, { cases: special });
      await expectTidy(window);
    }
  }
});

test("one tariff is still named over its picture", async ({ page }) => {
  await page.goto("/demo/runtime/home?mock=checkout-tariffs-one&checkout_layout=poster");
  await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
  const window = page.locator(".checkout");
  await expect(window.locator(".co-lead-title").first()).toHaveText("Базовый");
  await expect(names(window)).toHaveCount(0);
});

test("a tariff's own picture wins, an unknown name becomes an automatic one", async ({ page }) => {
  const own = `data:image/svg+xml;base64,${Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>').toString("base64")}`;
  const layout = patch({
    based_on: "poster",
    tariffs: { standard: { image: own }, premium: { image: "builtin:from-the-future" } },
  });
  const window = await open(page, "purchase", { layout });
  const src = () =>
    window
      .locator(".co-scene-page")
      .evaluateAll((pages) =>
        pages
          .filter((node) => Number(getComputedStyle(node).opacity) > 0.9)
          .map((node) => node.querySelector(".co-art-file")?.getAttribute("src") || "")
      );
  await expect.poll(src).toEqual([own]);
  await names(window).nth(3).click();
  await expect.poll(async () => (await src())[0]).toContain("/checkout-art/ribbon-");
});

test("any sum of a top-up is typed in its own row", async ({ page }) => {
  const window = await open(page, "topup");
  await window.getByRole("button", { name: /Другая сумма/ }).click();
  const field = window.getByLabel("Другая сумма");
  await expect(field).toBeFocused();
  await field.fill("777");
  await expect(pay(window).locator("[aria-label], strong").first()).toBeVisible();
  await expect(window.locator(".co-lead-text")).toContainText("станет");
  await field.fill("1");
  await expect(pay(window)).toBeDisabled();
  await expect(window.locator(".co-lead-text")).not.toContainText("станет");
  await window.getByRole("radio", { name: "500" }).click();
  await expect(field).toHaveCount(0);
  await expect(pay(window)).toBeEnabled();
});

test("by steps the poster opens the first one and the others keep a smaller picture", async ({
  page,
}) => {
  const layout = patch({ based_on: "poster", flow: "steps" });
  const window = await open(page, "purchase", { layout });
  const room = () =>
    window
      .locator(".co-picture-room")
      .evaluate((node) => Math.round(node.getBoundingClientRect().height));
  const first = await room();
  await expect(window.locator(".co-poster")).toBeVisible();
  await pay(window).click();
  await expect(window.locator('.checkout-block[data-block="periods"]')).toBeVisible();
  await expect(window.locator(".co-poster")).toHaveCount(0);
  await expect.poll(room).toBeLessThan(first / 2);
  await pay(window).click();
  await expect(pay(window)).toContainText("Оплатить");
});

test.describe("on a computer", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize(DESKTOP);
  });

  test("the window has the picture on the left and the order on the right", async ({ page }) => {
    for (const name of Object.keys(SCREENS)) {
      const window = await open(page, name);
      await expect(window).toHaveAttribute("data-window", "split");
      const box = async (selector: string) =>
        (await window.locator(selector).first().boundingBox())!;
      const [scene, order, card] = [
        await box(".co-scene"),
        await box(".co-order"),
        (await window.boundingBox())!,
      ];
      expect(scene.x + scene.width).toBeLessThanOrEqual(order.x + 1.5);
      expect(Math.abs(scene.height - card.height)).toBeLessThanOrEqual(3);
      await expect(window.locator(".co-order .co-total")).toBeVisible();
      await expectTidy(window);
      await window.locator(".co-order .co-close").click();
      await expect(window).toHaveCount(0);
    }
  });

  test("a longer order says that there is more", async ({ page }) => {
    const blocks = blocksOf("poster", "purchase");
    blocks[2] = { type: "periods", view: "list" };
    blocks.splice(4, 0, { type: "promo", view: "row" }, { type: "balance", view: "switch" });
    await page.setViewportSize({ width: 1280, height: 640 });
    const window = await open(page, "purchase", {
      layout: withBlocks("poster", "purchase", blocks),
    });
    const order = window.locator(".co-order");
    await expect(order).toHaveAttribute("data-more", "");
    await order.evaluate((node) => node.scrollTo(0, node.scrollHeight));
    await expect(order).not.toHaveAttribute("data-more", "");
  });

  test("so have two columns and a full screen over a picture", async ({ page }) => {
    for (const kind of ["wide", "page"]) {
      const layout = patch({ based_on: "poster", window: { phone: "page", desktop: kind } });
      const window = await open(page, "purchase", { layout });
      await expect(window).toHaveAttribute("data-window", "split");
      await expect(window.locator(".co-order .co-total")).toBeVisible();
      await expectTidy(window);
      const width = await window.evaluate((card) => card.getBoundingClientRect().width);
      if (kind === "page") expect(width).toBe(DESKTOP.width);
      else expect(width).toBeLessThan(DESKTOP.width);
    }
    // Without a picture both are what they were.
    const layout = patch({ based_on: "showcase", window: { phone: "page", desktop: "page" } });
    await expect(await open(page, "purchase", { layout })).toHaveAttribute("data-window", "page");
  });

  test("the keyboard starts at the chosen tariff", async ({ page }) => {
    await page.goto(`/demo/runtime/${SCREENS.purchase.address}&checkout_layout=poster`);
    const button = page.locator('[data-webapp-action="open-payment"]:visible').first();
    await button.focus();
    await page.keyboard.press("Enter");
    const window = page.locator(".checkout");
    await expect(names(window).nth(2)).toBeFocused();
    await expect(names(window).nth(2)).toHaveAttribute("aria-checked", "true");
    await page.keyboard.press("ArrowRight");
    await expect(front(window)).toHaveText("Премиум");
  });

  test("long names of methods are never broken", async ({ page }) => {
    await page.setViewportSize({ width: 1024, height: 768 });
    const window = await open(page, "topup");
    const broken = await window
      .locator('[data-block="methods"] .co-strip-value')
      .evaluateAll((nodes) =>
        nodes
          .filter((node) => !node.textContent!.trim().includes(" "))
          .filter((node) => node.getBoundingClientRect().height > 30)
          .map((node) => node.textContent)
      );
    expect(broken).toEqual([]);
  });

  test("a narrower window is one column in the middle", async ({ page }) => {
    const window = await open(page, "purchase");
    await page.setViewportSize({ width: 900, height: 840 });
    await expect(window).toHaveAttribute("data-window", "center");
    await expect(window.locator(".co-order")).toHaveCount(0);
    await expectTidy(window);
  });
});

test("themes of one's own keep the rows flat and the window tidy", async ({ page }) => {
  for (const theme of THEMES) {
    const window = await open(page, "purchase", { query: `&theme_preview=${theme}` });
    await expectTidy(window);
    const row = await window
      .locator(".co-disclosure")
      .first()
      .evaluate((node) => {
        const style = getComputedStyle(node);
        return [style.borderTopWidth, style.borderBottomWidth, style.boxShadow];
      });
    expect(row, theme).toEqual(["0px", "1px", "none"]);
  }
});

test("the new pieces serve a template that is not a poster", async ({ page }) => {
  const layout = patch({
    based_on: "compact",
    surface: { edges: "lines" },
    typography: { title_font: "serif" },
    tariffs: { standard: { image: "builtin:wave" } },
    blocks: [
      { type: "header", view: "bar" },
      { type: "tariffs", view: "carousel", show: ["image", "traffic"] },
      { type: "periods", view: "strip", badge: "auto", per_month: true },
      { type: "methods", view: "strip" },
      { type: "summary", view: "bar" },
    ],
  });
  const window = await open(page, "purchase", { layout });
  await expect(window.locator(".co-scene")).toHaveCount(0);
  await expect(window.locator(".co-picture.is-of-set")).toHaveCount(1);
  await expect(window.locator(".co-strip-mark")).toHaveText("−23%");
  await window.getByRole("radio", { name: /1 год/ }).click();
  await expectPrice(window, /790/);
  await expectTidy(window);
});

test("other built-in templates have none of it", async ({ page }) => {
  for (const layout of ["steps", "compact", "showcase"]) {
    const window = await open(page, "purchase", { layout });
    await expect(window.locator(".co-scene, .co-strip, .co-poster")).toHaveCount(0);
    for (const [name, value] of [
      ["data-corners", "theme"],
      ["data-edges", "cards"],
      ["data-palette", "theme"],
      ["data-title-font", "theme"],
    ]) {
      await expect(window).toHaveAttribute(name, value);
    }
  }
});

test.describe("in the template editor", () => {
  const STORAGE_KEY = "minishop-demo-checkout-layouts-v1";
  type Stored = {
    key: string;
    layout: {
      picture?: string;
      backdrop?: string;
      surface?: Record<string, string>;
      tariffs: Record<string, { image?: string }>;
      scenarios: Record<string, { picture?: string } | undefined>;
    };
  };

  async function openCopy(page: Page, key: string): Promise<Locator> {
    await page.setViewportSize({ width: 1440, height: 960 });
    await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
    const card = page.locator(`[data-layout-key="${key}"]`);
    await card.getByRole("button", { name: /^Ещё действия/ }).click();
    await page.getByRole("button", { name: /^Сделать копию «/ }).click();
    const editor = page.locator(".cb-editor-dialog");
    await expect(editor.locator(".cb-editor")).toBeVisible();
    return editor;
  }
  const step = (editor: Locator, name: string) =>
    editor.locator(`.cb-rail-item[data-step="${name}"]`).click();
  const tab = (editor: Locator, name: string) =>
    editor
      .getByRole("tab")
      .filter({ hasText: new RegExp(`^${name}`) })
      .click();
  const placeOf = (scope: Locator) => scope.locator("[data-media-place]").first();
  const staging = (editor: Locator) => editor.locator('[data-section="staging"]');
  const segment = (editor: Locator, group: string, name: string) =>
    editor
      .getByRole("group", { name: group, exact: true })
      .getByRole("button", { name, exact: true });
  const shown = (editor: Locator) => picture(editor.locator(".checkout"));

  async function save(page: Page, editor: Locator): Promise<Stored["layout"]> {
    await editor.getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(editor.locator(".cb-editor-state")).toHaveText("Сохранено");
    const state = (await page.evaluate(
      (key) => JSON.parse(localStorage.getItem(key) || "{}"),
      STORAGE_KEY
    )) as { items: Stored[] };
    return state.items.find((item) => item.key !== "my-showcase")!.layout;
  }

  test("a tariff and a screen take pictures from the set", async ({ page }) => {
    const editor = await openCopy(page, "poster");
    const look = editor.locator(".cb-look").first();
    const key = (await look.getAttribute("data-tariff"))!;
    const window = await openMedia(look, "pictures");
    // The twelve pictures and the glass figures, by tabs; «Automatic» stands in the foot.
    await expect(window.locator(".cb-picture-choice")).toHaveCount(12);
    await window.locator('[data-media-tab="figures"]').click();
    await expect(window.locator(".cb-picture-choice")).toHaveCount(48);
    await expect(window.locator('.media-foot [data-picture=""]')).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    await chooseMedia(page, "builtin:eclipse", "pictures");
    await expect(placeOf(look)).toHaveAttribute("data-value", "builtin:eclipse");
    await expect.poll(() => shown(editor)).toMatch(/^eclipse-/);

    await step(editor, "balance_topup");
    await tab(editor, "Фон и постановка");
    await expect(placeOf(staging(editor))).toHaveAttribute("data-value", "builtin:sun");
    // Without a tariff there is no "as the tariff's" to choose.
    await openMedia(staging(editor));
    await expect(mediaWindow(page).locator('.media-foot [data-picture="tariff"]')).toHaveCount(0);
    await chooseMedia(page, "builtin:fold", "pictures");
    await expect.poll(() => shown(editor)).toMatch(/^fold-/);

    const saved = await save(page, editor);
    expect(saved.tariffs[key]?.image).toBe("builtin:eclipse");
    expect(saved.scenarios.balance_topup?.picture).toBe("builtin:fold");
    expect(saved.scenarios.addon?.picture).toBe("builtin:orbits");
  });

  test("any template can be given a picture, lines and posters", async ({ page }) => {
    const editor = await openCopy(page, "compact");
    const window = editor.locator(".checkout");
    await step(editor, "first_purchase");
    await expect(window.locator(".co-scene")).toHaveCount(0);
    await tab(editor, "Фон и постановка");
    await segment(editor, "Фон окна", "Рисунок").click();
    await openMedia(staging(editor), "pictures");
    await chooseMedia(page, "builtin:smoke");
    await expect.poll(() => shown(editor)).toMatch(/^smoke-/);
    await tab(editor, "Окно");
    await editor.locator('[data-section="desktop"] .cb-option[data-value="split"]').click();
    await expect(window).toHaveAttribute("data-window", "split");

    // Lines and paper are the window's special style now.
    await setStyle(editor, "surface", "Линии");
    await setStyle(editor, "palette", "Бумага");
    await expect(window).toHaveAttribute("data-edges", "lines");
    await expect(window).toHaveAttribute("data-palette", "paper");
    await step(editor, "first_purchase");
    await tab(editor, "Фон и постановка");
    const tariffs = editor.locator('.cb-part[data-block="tariffs"]');
    await tariffs.locator(".cb-part-head").click();
    await tariffs.locator('.cb-option[data-value="poster"]').click();
    await expect(window.locator(".co-poster")).toBeVisible();
    // A poster has no picture of its own: only its words can be chosen.
    await expect(tariffs.locator("[data-fact]")).toHaveCount(4);

    const saved = await save(page, editor);
    expect([saved.backdrop, saved.picture]).toEqual(["picture", "builtin:smoke"]);
    expect(saved.surface).toEqual({
      corners: "theme",
      edges: "lines",
      palette: "paper",
      lead: "print",
      tiles: "plain",
      object_motion: "still",
    });
  });

  test("the set fits a phone", async ({ page }) => {
    const editor = await openCopy(page, "poster");
    await page.setViewportSize(PHONE);
    await openMedia(editor.locator(".cb-look").first(), "pictures");
    const choices = mediaWindow(page).locator(".cb-picture-choice");
    await expect(choices.first()).toBeVisible();
    // The editor takes its place on a screen that has just become a phone.
    const cut = () =>
      choices.evaluateAll(
        (nodes) =>
          nodes.filter((node) => {
            const { left, right } = node.getBoundingClientRect();
            return left < 0 || right > innerWidth;
          }).length
      );
    await expect.poll(cut).toBe(0);
  });
});

for (const [name, size] of Object.entries({ phone: PHONE, computer: DESKTOP })) {
  test(`Windows 95: the title bar spans the poster window on a ${name}`, async ({ page }) => {
    await page.setViewportSize(size);
    const window = await open(page, "purchase", { query: "&theme_preview=windows95" });
    await expect(window.locator(".co-scene")).toBeAttached();
    const bar = () =>
      window.evaluate((card: HTMLElement) => {
        const style = getComputedStyle(card, "::before");
        const scene = card.querySelector(".co-scene")!.getBoundingClientRect();
        const top = card.getBoundingClientRect().top + card.clientTop;
        return {
          gap: Math.abs(card.clientWidth - parseFloat(style.width)),
          height: parseFloat(style.height) + parseFloat(style.borderBottomWidth),
          up: parseFloat(style.marginTop) + parseFloat(getComputedStyle(card).paddingTop),
          picture: Math.round(scene.top - top),
        };
      });
    await expect.poll(bar).toEqual({ gap: 0, height: 22, up: 0, picture: 22 });
  });
}
