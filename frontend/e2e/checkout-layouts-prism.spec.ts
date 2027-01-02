import { expect, test, type Locator, type Page } from "@playwright/test";
import builtins from "../src/lib/checkout/builtinLayouts.generated.json" with { type: "json" };
import { chooseMedia, openMedia } from "./checkoutEditor";

// The prism template: a glass object on a lit stage, a plate with the name and the
// numbers, its neighbours at the edges and glass tiles. Objects move by a decoded
// clip where the browser can; a still picture is always there.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1280, height: 840 };
const THEMES = ["light", "dark", "ascii", "windows95"];

const patch = (layout: Record<string, unknown>) => encodeURIComponent(JSON.stringify(layout));

type Screen = { address: string; action: string; cases?: string; object: RegExp };
const SCREENS: Record<string, Screen> = {
  purchase: {
    address: "home?mock=checkout-tariffs",
    action: "open-payment",
    object: /\/crystal-(light|dark)\.webp/,
  },
  renewal: {
    address: "home?mock=checkout-tariffs-renewal",
    action: "open-payment",
    object: /\/ring-(light|dark)/,
  },
  change: {
    address: "home?mock=checkout-tariffs-renewal",
    action: "open-tariff-change",
    object: /\/cube-(light|dark)\.webp/,
  },
  addon: {
    address: "devices?mock=devices",
    action: "open-device-topup",
    cases: "three-devices",
    object: /\/phones-ru-(light|dark)/,
  },
  topup: {
    address: "home?mock=user-balance",
    action: "open-balance-topup",
    object: /\/coin-rub-(light|dark)\.webp/,
  },
  gift: {
    address: "invite?mock=checkout-tariffs-renewal",
    action: "",
    object: /\/gift-(light|dark)\.webp/,
  },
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
  { layout = "prism", query = "", cases = "" } = {}
): Promise<Locator> {
  const screen = SCREENS[name];
  const special = [screen.cases, cases].filter(Boolean).join(",");
  await page.goto(
    `/demo/runtime/${screen.address}&checkout_layout=${layout}${special ? `&checkout_case=${special}` : ""}${query}`
  );
  const button = screen.action
    ? page.locator(`[data-webapp-action="${screen.action}"]:visible`).first()
    : page.getByRole("button", { name: /Подарить|Give/ }).first();
  await button.waitFor();
  await button.evaluate((node: HTMLElement) => node.click());
  const window = page.locator(".checkout");
  await expect(window.locator(".payment-submit-button")).toBeVisible();
  return window;
}

/** The address of the still picture of the object in front. */
const still = (window: Locator) =>
  window.evaluate((card) => {
    const pages = [...card.querySelectorAll<HTMLElement>(".co-scene-page")];
    const shown = pages.find((page) => Number(getComputedStyle(page).opacity) > 0.9);
    return shown?.querySelector("img")?.getAttribute("src") || "";
  });
const plate = (window: Locator) =>
  window.locator(".co-plate .co-poster-page:not([aria-hidden]), .co-lead-piece .co-plate").first();
/** The object in front: its neighbours wait beside it, out of sight. */
const glassOf = (window: Locator) => window.locator(".co-scene-page.is-front .co-glass");
/** All tariffs of the choice: two of them are drawn, the others are for the keyboard. */
const tariffs = (window: Locator) =>
  window.locator(":is(.co-beside, .co-turner-names) [role=radio]");

/** The prism with another way to choose a tariff on all its screens. */
function withSwitcher(switcher: string, more: Record<string, unknown> = {}): string {
  type Blocks = { blocks?: Record<string, unknown>[] };
  const change = ({ blocks }: Blocks) =>
    blocks?.map((block) => (block.type === "tariffs" ? { ...block, switcher } : block));
  const { prism } = builtins as unknown as Record<string, Blocks & { scenarios: object }>;
  const scenarios = Object.fromEntries(
    Object.entries(prism.scenarios as Record<string, Blocks>).map(([name, screen]) => [
      name,
      screen.blocks ? { ...screen, blocks: change(screen) } : screen,
    ])
  );
  return patch({ based_on: "prism", blocks: change(prism), scenarios, ...more });
}

/** The visible part of the object in front, and the place between the header and the words. */
const standing = (window: Locator) =>
  window.evaluate((card) => {
    const page =
      card.querySelector(".co-scene-page.is-front") || card.querySelector(".co-scene-page")!;
    const image = page.querySelector<HTMLImageElement>(".co-sharp img, img.co-sharp, .co-art-file");
    const side = 240;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = side;
    const context = canvas.getContext("2d")!;
    context.drawImage(image!, 0, 0, side, side);
    const pixels = context.getImageData(0, 0, side, side).data;
    let [top, bottom] = [side, 0];
    for (let at = 3; at < pixels.length; at += 4) {
      if (pixels[at] < 27) continue;
      const row = Math.floor(at / 4 / side);
      [top, bottom] = [Math.min(top, row), Math.max(bottom, row + 1)];
    }
    const box = image!.getBoundingClientRect();
    const words = ":is(.co-title-line, .co-subtitle, .co-header-number, .co-progress, svg)";
    const header = [...card.querySelectorAll(`.dialog-head ${words}`)]
      .filter((node) => !node.closest(".co-scene"))
      .map((node) => node.getBoundingClientRect().bottom);
    return {
      over: box.top + (box.height * top) / side - Math.max(...header),
      under:
        card.querySelector(".co-picture-room")!.getBoundingClientRect().bottom -
        (box.top + (box.height * bottom) / side),
      middle: box.top + (box.height * (top + bottom)) / 2 / side,
    };
  });

/** Nothing sticks out sideways, no word of the plate is broken, and the button can be pressed. */
async function expectTidy(window: Locator): Promise<void> {
  const report = () =>
    window.evaluate((card) => {
      const frame = card.getBoundingClientRect();
      const viewport = card.querySelector(".scroll-area__viewport")!;
      const box = card.querySelector(".payment-submit-button")!.getBoundingClientRect();
      const cut = [...card.querySelectorAll<HTMLElement>(".co-strip-cell, .co-plate, .co-beside")]
        .map((node) => node.getBoundingClientRect())
        .filter(({ left, right }) => left < frame.left - 0.5 || right > frame.right + 0.5).length;
      const broken: string[] = [];
      for (const owner of card.querySelectorAll(
        ".co-poster-page:not([aria-hidden]) .co-lead-title, .co-turner .co-lead-title, .co-plate-cell b"
      )) {
        const texts = document.createTreeWalker(owner, NodeFilter.SHOW_TEXT);
        while (texts.nextNode()) {
          const text = texts.currentNode as Text;
          for (const word of text.data.matchAll(/\S+/g)) {
            const range = document.createRange();
            range.setStart(text, word.index);
            range.setEnd(text, word.index + word[0].length);
            const lines = new Set([...range.getClientRects()].map((part) => Math.round(part.top)));
            if (lines.size > 1) broken.push(word[0]);
          }
        }
      }
      return {
        sideways: viewport.scrollWidth - viewport.clientWidth,
        cut,
        broken,
        onScreen: box.top >= 0 && box.bottom <= innerHeight,
      };
    });
  await expect.poll(report).toEqual({ sideways: 0, cut: 0, broken: [], onScreen: true });
}

for (const theme of THEMES) {
  test(`${theme}: every screen has its object, a plate and can be paid`, async ({ page }) => {
    for (const [name, screen] of Object.entries(SCREENS)) {
      const window = await open(page, name, { query: `&theme_preview=${theme}` });
      await expect.poll(() => still(window), { message: name }).toMatch(screen.object);
      await expect(plate(window)).toBeVisible();
      await expect(window.locator(".payment-submit-button")).toBeEnabled();
      await expectTidy(window);
    }
  });
}

test("small phones keep the choices and whole words", async ({ page }) => {
  for (const size of [
    { width: 320, height: 568 },
    { width: 360, height: 640 },
    { width: 844, height: 390 },
    { width: 667, height: 375 },
  ]) {
    await page.setViewportSize(size);
    for (const name of ["purchase", "renewal", "addon", "topup"]) {
      await expectTidy(await open(page, name));
    }
  }
});

test.describe("the object", () => {
  /** Chromium without the codecs of Chrome decodes no clip: there the picture stays. */
  const decodes = (page: Page) =>
    page.evaluate(async () => {
      if (typeof VideoDecoder !== "function") return false;
      const support = await VideoDecoder.isConfigSupported({ codec: "avc1.640028" });
      return Boolean(support.supported);
    });

  test("is a picture at once, and its clip plays over it from the same pose", async ({ page }) => {
    const window = await open(page, "purchase");
    await expect(glassOf(window).locator("img")).toHaveCSS("opacity", "1");
    test.skip(!(await decodes(page)), "this browser has no H.264");
    await expect(window.locator(".co-glass.is-playing .co-sharp canvas")).toHaveCount(1);
    // Only the one in front moves, and its clip is asked for before any other.
    const clips = await page.evaluate(() =>
      performance
        .getEntriesByType("resource")
        .map((entry) => entry.name)
        .filter((name) => name.includes(".mp4"))
    );
    expect(clips[0]).toContain("/crystal-dark.mp4");
    const looks = () =>
      window.locator(".co-sharp canvas").evaluate((node) => {
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = 32;
        const ctx = canvas.getContext("2d")!;
        return new Promise<string>((resolve) =>
          requestAnimationFrame(() => {
            ctx.drawImage(node as HTMLCanvasElement, 0, 0, 32, 32);
            resolve(canvas.toDataURL());
          })
        );
      });
    const first = await looks();
    await expect.poll(looks).not.toBe(first);

    await tariffs(window).nth(3).click();
    await expect.poll(() => still(window)).toMatch(/cube/);
    await expect(window.locator(".co-glass.is-playing .co-sharp canvas")).toHaveCount(1);
  });

  test("stands still for those who asked for it, and downloads no clip", async ({ page }) => {
    const clips: string[] = [];
    page.on("request", (request) => {
      if (request.url().includes(".mp4")) clips.push(request.url());
    });
    await page.emulateMedia({ reducedMotion: "reduce" });
    for (const name of ["purchase", "renewal", "addon"]) {
      const window = await open(page, name);
      await expect(glassOf(window)).toHaveClass(/is-loaded/);
      await expect(window.locator(".co-sharp canvas")).toHaveCount(0);
    }
    // Leave the add-on page before restoring motion so its phone clip cannot start.
    await page.goto("about:blank");
    await page.emulateMedia({ reducedMotion: "no-preference" });
    const window = await open(page, "purchase", {
      layout: patch({ based_on: "prism", motion: "none" }),
    });
    await expect(glassOf(window)).toHaveClass(/is-loaded/);
    expect(clips).toEqual([]);
  });

  test("ends in its place when the clip cannot be loaded", async ({ page }) => {
    await page.route("**/*.mp4*", (route) => route.fulfill({ status: 404, body: "gone" }));
    const window = await open(page, "addon");
    await expect.poll(() => still(window)).toMatch(/phones-ru-dark\.webp/);
    await expect(window.locator(".co-sharp canvas")).toHaveCount(0);
    // The browser itself reports the missing file.
    errors.length = 0;
  });

  test("is a picture again when the browser takes the video card away", async ({ page }) => {
    const window = await open(page, "purchase");
    test.skip(!(await decodes(page)), "this browser has no H.264");
    const canvas = window.locator(".co-glass.is-playing .co-sharp canvas");
    await expect(canvas).toHaveCount(1);
    await canvas.evaluate((node) =>
      (node as HTMLCanvasElement)
        .getContext("webgl")!
        .getExtension("WEBGL_lose_context")!
        .loseContext()
    );
    await expect(canvas).toHaveCount(0);
    await expect(glassOf(window).locator("img")).toBeVisible();
  });

  test("goes on from where it stands when its clip is late", async ({ page }) => {
    await page.route("**/*.mp4*", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 2200));
      await route.continue();
    });
    const window = await open(page, "renewal");
    // Empty at first; after a moment of waiting the picture says what the clip would have.
    await expect.poll(() => still(window)).toMatch(/ring-dark\.webp/);
    test.skip(!(await decodes(page)), "this browser has no H.264");
    await expect(window.locator(".co-glass.is-playing .co-sharp canvas")).toHaveCount(1);
    expect(await still(window)).toMatch(/ring-dark\.webp/);
  });

  test("of a renewal is filled with the days that are added", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const window = await open(page, "renewal");
    /** Rolling digits live in a shadow tree: the number is what a screen reader says. */
    const gain = window.locator(".co-object-gain number-flow-svelte");
    await expect(gain).toHaveAttribute("aria-label", "30");
    await expect(window.locator(".co-object-gain small")).toHaveText("дней");
    await expect.poll(() => still(window)).toMatch(/ring-dark\.webp/);
    const periods = window.locator('[data-block="periods"] [role=radio]');
    await periods.nth(1).click();
    await expect(gain).toHaveAttribute("aria-label", /^9\d$/);
    await expect.poll(() => still(window)).toMatch(/ring-dark-75\.webp/);
    await periods.nth(3).click();
    await expect(gain).toHaveAttribute("aria-label", /^36\d$/);
    await expect.poll(() => still(window)).toMatch(/ring-dark-100\.webp/);
  });

  test("never freezes: a filled ring turns on, a coin sways after its turn", async ({ page }) => {
    // Keep animation frames regular even on a busy runner. Slow frames intentionally
    // replace the canvas with a still, which is covered separately in glass.test.ts.
    await page.clock.install();
    const ring = await open(page, "renewal");
    test.skip(!(await decodes(page)), "this browser has no H.264");
    const canvas = ring.locator(".co-glass.is-playing .co-sharp canvas");
    await expect(canvas).toHaveCount(1);
    await page.clock.runFor(2500);
    const looks = () =>
      canvas.evaluate(
        (node) =>
          new Promise<string>((resolve) =>
            requestAnimationFrame(() => {
              const small = document.createElement("canvas");
              small.width = small.height = 64;
              small.getContext("2d")!.drawImage(node as HTMLCanvasElement, 0, 0, 64, 64);
              resolve(small.toDataURL());
            })
          )
      );
    const filled = await looks();
    await expect.poll(looks).not.toBe(filled);

    const coin = glassOf(await open(page, "topup"));
    await expect(coin).toHaveClass(/is-swaying/);
    await expect(coin.locator(".co-sharp")).toHaveCSS("animation-name", "co-glass-sway");
  });

  test("plays on when the page is dragged: one for the screen, and one of a tariff", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    for (const [name, way] of [
      ["gift", -220],
      ["purchase", 30],
    ] as const) {
      const window = await open(page, name);
      test.skip(!(await decodes(page)), "this browser has no H.264");
      const canvas = window.locator(".co-glass.is-playing .co-sharp canvas");
      await expect(canvas).toHaveCount(1);
      await canvas.evaluate((node) => node.setAttribute("data-first", ""));
      const stage = (await window.locator(".co-stage").boundingBox())!;
      const [x, y] = [stage.x + stage.width / 2, stage.y + stage.height * 0.3];
      await page.mouse.move(x, y);
      await page.mouse.down();
      await page.mouse.move(x + way, y, { steps: 8 });
      await page.waitForTimeout(400);
      await page.mouse.up();
      // Longer than a clip that is let go stays, and a new one takes to come.
      await page.waitForTimeout(1500);
      await expect(canvas).toHaveCount(1);
      await expect(canvas).toHaveAttribute("data-first", "");
    }
  });

  test("leaves the pay button lit while the price is asked for", async ({ page }) => {
    const window = await open(page, "renewal");
    const pay = window.locator(".payment-submit-button");
    await expect(pay).not.toHaveAttribute("aria-disabled", "true");
    await pay.evaluate((node) => {
      const seen = ((node.ownerDocument.defaultView as unknown as { seen: Set<string> }).seen =
        new Set<string>());
      const look = () => {
        seen.add(`${getComputedStyle(node).opacity} ${(node as HTMLButtonElement).disabled}`);
        requestAnimationFrame(look);
      };
      look();
    });
    await window.locator('[data-block="periods"] [role=radio]').nth(2).click();
    // It waits for the answer, though nobody sees it.
    await expect(pay).toHaveAttribute("aria-disabled", "true");
    await expect(pay).not.toHaveAttribute("aria-disabled", "true");
    const seen = await page.evaluate(() => [
      ...(globalThis as unknown as { seen: Set<string> }).seen,
    ]);
    expect(seen).toEqual(["1 false"]);
  });

  test("stands for what is sold and speaks the customer's language", async ({ page }) => {
    const english = await open(page, "addon", { query: "&lang=en" });
    await expect.poll(() => still(english)).toMatch(/phones-en/);
    await page.goto("/demo/runtime/home?mock=depleted&checkout_layout=prism");
    await page.locator('[data-webapp-action="open-regular-topup"]:visible').first().click();
    await expect.poll(() => still(page.locator(".checkout"))).toMatch(/arrows/);
  });

  test("takes the colour of its tariff, and an uploaded picture stands whole", async ({ page }) => {
    const tinted = await open(page, "purchase", {
      layout: patch({
        based_on: "prism",
        tariffs: { standard: { image: "builtin:cube", accent: "#35d3a6" } },
      }),
    });
    await expect(glassOf(tinted)).toHaveCSS("filter", /hue-rotate/);
    const own =
      "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
    const uploaded = await open(page, "purchase", {
      layout: patch({ based_on: "prism", tariffs: { standard: { image: own } } }),
    });
    await expect(uploaded.locator(".is-front .co-own.is-loaded")).toBeVisible();
  });
});

test.describe("the plate", () => {
  test("is chosen by its neighbours, a finger and the arrow keys", async ({ page }) => {
    const window = await open(page, "purchase");
    await expect(tariffs(window)).toHaveCount(4);
    const before = window.locator(".co-beside .is-before");
    const after = window.locator(".co-beside .is-after");
    await expect(before).toHaveText(/Базовый/);
    await expect(after).toHaveText(/Премиум/);
    for (const button of [before, after]) {
      const box = (await button.boundingBox())!;
      expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
    }
    await expect(plate(window)).toContainText("Стандарт");
    const height = (await window.locator(".co-plate").boundingBox())!.height;
    await after.click();
    await expect(plate(window)).toContainText("Премиум");
    // The last one has nobody behind it, and the arrow keys do not go round.
    await expect(after).toHaveCount(0);
    await expect(before).toHaveText(/Стандарт/);
    expect((await window.locator(".co-plate").boundingBox())!.height).toBeCloseTo(height, 0);
    await page.keyboard.press("ArrowRight");
    await expect(plate(window)).toContainText("Премиум");
    await page.keyboard.press("ArrowLeft");
    await expect(plate(window)).toContainText("Стандарт");
    await expect(tariffs(window).nth(2)).toBeFocused();
    await page.keyboard.press("Home");
    await expect(plate(window)).toContainText("Пробный");
    await expect(before).toHaveCount(0);
  });

  test("has the figures of its neighbours at the edges, and a tap leads there", async ({
    page,
  }) => {
    const window = await open(page, "purchase");
    const sides = () =>
      window.evaluate((card) =>
        [...card.querySelectorAll(".co-scene-page")]
          .filter((node) => getComputedStyle(node).visibility === "visible")
          .map((node) => {
            const { left, right } = node.querySelector(".co-glass")!.getBoundingClientRect();
            return left < 0 ? "left" : right > innerWidth ? "right" : "middle";
          })
      );
    await expect.poll(sides).toEqual(["left", "middle", "right"]);
    // A blur is drawn once: nothing on the stage is filtered while it moves.
    const blurred = await window.evaluate(
      (card) =>
        [...card.querySelectorAll(".co-stage-set *")].filter((node) =>
          getComputedStyle(node).filter.includes("blur")
        ).length
    );
    expect(blurred).toBe(0);
    const room = (await window.locator(".co-picture-room").boundingBox())!;
    await page.mouse.click(PHONE.width - 20, room.y + room.height / 2);
    await expect(plate(window)).toContainText("Премиум");
    await expect.poll(sides).toEqual(["left", "middle"]);
    await page.mouse.click(20, room.y + room.height / 2);
    await expect(plate(window)).toContainText("Стандарт");
    // Half the width is the whole way to a neighbour.
    await page.mouse.move(250, room.y + 120);
    await page.mouse.down();
    await page.mouse.move(200, room.y + 120, { steps: 4 });
    await page.mouse.move(150, room.y + 120, { steps: 4 });
    await page.mouse.up();
    await expect(plate(window)).toContainText("Премиум");
    // A gift has one box on the stage, and only the names beside it.
    const gift = await open(page, "gift");
    await expect(gift.locator(".co-beside .is-after")).toBeVisible();
    await expect(gift.locator(".co-scene-page")).toHaveCount(1);
    // Where a tariff is left, it is not a third figure among its neighbours.
    const change = await open(page, "change");
    await expect(change.locator(".co-object.is-before")).toHaveCount(0);
    const one = await open(page, "change", { cases: "change-one" });
    await expect(one.locator(".co-object.is-before")).toHaveCount(1);
    await expect(one.locator(".co-beside")).toHaveCount(0);
  });

  test("is chosen by names that turn", async ({ page }) => {
    const window = await open(page, "purchase", { layout: withSwitcher("names") });
    const name = (index: number) => tariffs(window).nth(index);
    const [back, on] = [0, 1].map((index) => window.locator(".co-turner-arrow").nth(index));
    /** How far the middle of a name is from the middle of the plate, and how big it is drawn. */
    const place = (index: number) =>
      name(index).evaluate((node) => {
        const { left, width } = node.getBoundingClientRect();
        const row = node.parentElement!.getBoundingClientRect();
        return {
          // `+ 0`: a hair to the left is rounded to minus nought, which is not nought here.
          off: Math.round(left + width / 2 - row.left - row.width / 2) + 0,
          size: Math.round((width / (node as HTMLElement).offsetWidth) * 100),
        };
      });
    await expect.poll(() => place(2)).toEqual({ off: 0, size: 100 });
    expect((await place(1)).size).toBe(68);
    expect((await place(1)).off).toBeLessThan(0);
    // The name stands once, and the description under it.
    await expect(window.locator(".co-plate-head")).toHaveCount(0);
    await expect(
      window.locator(".co-turner-notes .co-poster-page:not([aria-hidden])")
    ).toContainText("Все обычные локации");
    for (const arrow of [back, on]) {
      const box = (await arrow.boundingBox())!;
      expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
    }
    await on.click();
    await expect.poll(() => place(3)).toEqual({ off: 0, size: 100 });
    await expect.poll(() => still(window)).toMatch(/cube/);
    // At the end the arrow stays where it is, with the keyboard on it, and does nothing.
    await expect(on).toHaveAttribute("aria-disabled", "true");
    await on.press("Enter");
    await expect(on).toBeFocused();
    await expect(name(3)).toHaveAttribute("aria-checked", "true");
    // A part of the strip under the description is a way there too.
    const strip = (await window.locator(".co-turner-parts").boundingBox())!;
    await page.mouse.click(strip.x + strip.width * 0.1, strip.y + 4);
    await expect(name(0)).toHaveAttribute("aria-checked", "true");
    await expect(back).toHaveAttribute("aria-disabled", "true");
    await name(1).click();
    await page.keyboard.press("ArrowRight");
    await expect(name(2)).toBeFocused();
    await expect(plate(window)).toContainText("Все обычные локации");
    await expectTidy(window);

    const many = await open(page, "purchase", {
      layout: withSwitcher("names"),
      cases: "nine-tariffs",
    });
    await expect(many.locator(".co-turner-parts.is-line i")).toHaveCount(1);
    const long = await open(page, "purchase", {
      layout: withSwitcher("names"),
      cases: "long-names",
    });
    await expectTidy(long);
    await expect(long.locator(".co-turner-arrow").first()).toBeInViewport();
    for (const screen of ["change", "gift"]) {
      const other = await open(page, screen, { layout: withSwitcher("names") });
      await expect(other.locator(".co-turner")).toBeVisible();
      await expectTidy(other);
    }
  });

  test("shows once that the names turn, unless the customer is quicker", async ({ page }) => {
    const peeks = async (window: Locator, touch: boolean) => {
      if (touch) await page.keyboard.press("Tab");
      return window.locator(".co-turner-names [aria-checked=true]").evaluate(async (node, time) => {
        const start = node.getBoundingClientRect().left;
        let far = 0;
        const end = performance.now() + time;
        while (performance.now() < end) {
          far = Math.max(far, Math.abs(node.getBoundingClientRect().left - start));
          await new Promise(requestAnimationFrame);
        }
        return { far, back: Math.abs(node.getBoundingClientRect().left - start) < 1 };
      }, 2600);
    };
    const layout = withSwitcher("names");
    // On a busy computer the key may come after the movement has begun.
    await expect(async () => {
      expect((await peeks(await open(page, "purchase", { layout }), true)).far).toBeLessThan(1);
    }).toPass({ timeout: 45_000 });
    const window = await open(page, "purchase", { layout });
    const shown = await peeks(window, false);
    expect(shown.far).toBeGreaterThan(5);
    expect(shown.back).toBe(true);
    // Once is enough: the window that is opened again stands still.
    await page.keyboard.press("Escape");
    await expect(window).toHaveCount(0);
    await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
    expect((await peeks(page.locator(".checkout"), false)).far).toBeLessThan(1);
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect((await peeks(await open(page, "purchase", { layout }), false)).far).toBeLessThan(1);
  });

  test("compares tariffs with bars of one width, filled up to the chosen one", async ({ page }) => {
    const window = await open(page, "purchase");
    const bars = () =>
      plate(window)
        .locator(".co-scale rect")
        .evaluateAll((nodes) =>
          nodes.map((node) => ({
            width: node.getAttribute("width"),
            state: node.getAttribute("class"),
          }))
        );
    const standard = await bars();
    expect(standard.map((bar) => bar.state)).toEqual(["is-on", "is-on", "is-on", "is-off"]);
    expect(new Set(standard.map((bar) => bar.width)).size).toBe(1);
    await tariffs(window).nth(2).focus();
    await page.keyboard.press("Home");
    await expect
      .poll(async () => (await bars()).map((bar) => bar.state))
      .toEqual(["is-on", "is-off", "is-off", "is-off"]);
  });

  test("has no bars of traffic where traffic is not told", async ({ page }) => {
    for (const switcher of ["neighbours", "names"]) {
      for (const [show, cells] of [
        [["traffic"], 2],
        [["devices"], 1],
        [[], 0],
      ] as const) {
        const tariffs = { type: "tariffs", view: "poster", figures: true, scale: true, switcher };
        const window = await open(page, "purchase", {
          layout: patch({
            based_on: "prism",
            blocks: [
              { type: "header", view: "caption" },
              { ...tariffs, show },
              { type: "periods", view: "strip" },
              { type: "methods" },
              { type: "summary" },
            ],
          }),
        });
        const front = window.locator(
          ".co-poster-stack > .co-poster-page:not([aria-hidden]):not(.co-turner-notes *)"
        );
        const name = `${switcher} ${show.join()}`;
        await expect(front.locator(".co-plate-cell"), name).toHaveCount(cells);
        await expect(front.locator(".is-scale"), name).toHaveCount(cells === 2 ? 1 : 0);
      }
    }
  });

  test("counts the devices of an add-on purchase", async ({ page }) => {
    const window = await open(page, "addon");
    const states = () =>
      window
        .locator(".co-scale rect")
        .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("class")));
    expect(await states()).toEqual(["is-had", "is-had", "is-had", "is-on"]);
    await window.locator('[data-block="addons"] [role=radio]').nth(1).click();
    await expect.poll(states).toEqual(["is-had", "is-had", "is-had", "is-on", "is-on", "is-on"]);
  });

  test("counts many tariffs, and one tariff needs no choice", async ({ page }) => {
    const many = await open(page, "purchase", { cases: "nine-tariffs" });
    await expect(tariffs(many)).toHaveCount(9);
    await expect(many.locator(".co-header-number")).toHaveText("03/09");
    await expect(many.locator(".co-scale")).toHaveCount(0);
    await many.locator(".co-beside .is-after").click();
    await expect(many.locator(".co-header-number")).toHaveText("04/09");
    await expectTidy(many);
    await page.goto("/demo/runtime/home?mock=checkout-tariffs-one&checkout_layout=prism");
    await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
    const one = page.locator(".checkout");
    await expect(plate(one)).toBeVisible();
    await expect(one.locator(".co-beside, .co-turner, .co-names, .co-scale")).toHaveCount(0);
  });

  test("keeps the object under the bar of steps and on the ground of the window", async ({
    page,
  }) => {
    const window = await open(page, "purchase", {
      layout: patch({ based_on: "prism", flow: "steps" }),
    });
    const gap = () =>
      window.evaluate(
        (card) =>
          card.querySelector(".is-front .co-glass")!.getBoundingClientRect().top -
          card.querySelector(".co-progress")!.getBoundingClientRect().bottom
      );
    await expect.poll(gap).toBeGreaterThanOrEqual(0);
    // Windows 95 has a teal page and grey windows: a stage without a sky is grey.
    const layout = patch({
      based_on: "prism",
      surface: {
        corners: "theme",
        edges: "lines",
        palette: "theme",
        lead: "plate",
        tiles: "glass",
      },
    });
    const grey = await open(page, "purchase", {
      layout,
      query: "&theme_preview=windows95",
    });
    await expect(grey.locator(".co-stage")).toHaveCSS("background-color", "rgb(192, 192, 192)");
  });

  test("never breaks a name in a narrow window", async ({ page }) => {
    for (const width of [360, 390]) {
      for (const kind of ["center", "sheet"]) {
        await page.setViewportSize({ width, height: 800 });
        const layout = patch({ based_on: "prism", window: { phone: kind, desktop: kind } });
        const window = await open(page, "purchase", { layout });
        const lines = await window
          .locator(".co-poster-page:not([aria-hidden]) .co-lead-title > span")
          .evaluate((node) => node.getClientRects().length);
        expect(lines, `${kind} ${width}`).toBe(1);
      }
    }
  });

  test("holds special customers without breaking a word", async ({ page }) => {
    for (const [name, cases] of [
      ["purchase", "long-names"],
      ["purchase", "no-description"],
      ["purchase", "seven-periods"],
      ["purchase", "free-promo"],
      ["purchase", "no-tariffs"],
      ["purchase", "paid-limit"],
      ["renewal", "hwid-renewal"],
      ["renewal", "endless"],
      ["renewal", "retired-tariff"],
      ["change", "change-kinds"],
      ["change", "change-one"],
      ["addon", "unknown-devices"],
    ]) {
      const window = await open(page, name, { cases });
      await expect(plate(window), cases).toBeVisible();
      await expectTidy(window);
    }
  });
});

test("an unfinished payment leaves the object and the choice in sight", async ({ page }) => {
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
  const bottom = async (selector: string) => {
    const box = (await window.locator(selector).first().boundingBox())!;
    return box.y + box.height;
  };
  const button = (await window.locator(".payment-submit-button").boundingBox())!;
  await expect.poll(() => bottom('[data-block="periods"] .co-strip')).toBeLessThanOrEqual(button.y);
  const object = (await window.locator(".is-front .co-glass").boundingBox())!;
  expect(object.y).toBeGreaterThanOrEqual(await bottom(".pending-payment-card"));
});

test.describe("a computer", () => {
  test("has the object on the left and the order on the right", async ({ page }) => {
    await page.setViewportSize(DESKTOP);
    for (const name of Object.keys(SCREENS)) {
      const window = await open(page, name);
      await expect(window).toHaveAttribute("data-window", "split");
      const stage = (await window.locator(".co-object:not(.is-before)").first().boundingBox())!;
      const order = (await window.locator(".co-order").boundingBox())!;
      expect(stage.x + stage.width / 2).toBeLessThan(order.x);
      await expect(window.locator(".co-strip-caption").first(), name).toBeVisible();
      await expectTidy(window);
    }
  });
});

test.describe("the stage", () => {
  const SIZES = [
    [390, 844],
    [320, 568],
    [430, 932],
    [900, 700],
    [1366, 650],
    [1920, 950],
  ];

  test("keeps every object off the header and the words", async ({ page }) => {
    test.slow();
    await page.emulateMedia({ reducedMotion: "reduce" });
    for (const [width, height] of SIZES) {
      await page.setViewportSize({ width, height });
      for (const name of Object.keys(SCREENS)) {
        const window = await open(page, name);
        if (width === 320 && !["renewal", "addon", "topup"].includes(name)) continue;
        await expect(glassOf(window)).toHaveClass(/is-loaded/);
        const { over, under } = await standing(window);
        const least = width === 320 ? 4 : height > 640 && width !== 900 ? 12 : 6;
        expect(over, `${name} ${width}: the header`).toBeGreaterThanOrEqual(least);
        expect(under, `${name} ${width}: the words`).toBeGreaterThanOrEqual(least);
        expect(Math.abs(over - under), `${name} ${width}: the middle`).toBeLessThan(16);
        // Lines and their point stay beside the object.
        const line = await window.evaluate((card) => {
          const lines = card.querySelector(".co-stage-lines")!.getBoundingClientRect();
          const title = card.querySelector(".co-title-line:last-child")!.getBoundingClientRect();
          return lines.top - title.bottom;
        });
        expect(line).toBeGreaterThanOrEqual(0);
      }
    }
  });

  test("has figures of any shape in one place", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const layout = patch({
      based_on: "prism",
      tariffs: {
        trial: { image: "builtin:flame" },
        base: { image: "builtin:planet" },
        standard: { image: "builtin:crystal" },
        premium: { image: "builtin:infinity" },
      },
    });
    for (const [width, height] of [
      [390, 844],
      [1366, 650],
      [1920, 950],
    ]) {
      await page.setViewportSize({ width, height });
      const window = await open(page, "purchase", { layout });
      const middles: number[] = [];
      await tariffs(window).nth(2).focus();
      await page.keyboard.press("Home");
      for (const name of ["flame", "planet", "crystal", "infinity"]) {
        await expect.poll(() => still(window)).toContain(`/${name}-`);
        // Reduced motion crossfades the two sets. The incoming image can already
        // be visible while Svelte still holds the outgoing set in the DOM.
        await expect(glassOf(window)).toHaveCount(1);
        await expect(glassOf(window)).toHaveClass(/is-loaded/);
        await page.waitForTimeout(350);
        middles.push((await standing(window)).middle);
        await page.keyboard.press("ArrowRight");
      }
      expect(Math.max(...middles) - Math.min(...middles), `${width}`).toBeLessThanOrEqual(7);
    }
  });

  test("shows a tariff's picture once: behind the window or on the cards", async ({ page }) => {
    const blocks = (base: string, view: string) => {
      const layouts = builtins as unknown as Record<
        string,
        { blocks: Record<string, unknown>[]; scenarios: Record<string, unknown> }
      >;
      return layouts[base].blocks.map((block) =>
        block.type === "tariffs" ? { ...block, view } : block
      );
    };
    for (const size of [PHONE, DESKTOP]) {
      await page.setViewportSize(size);
      for (const base of ["prism", "poster"]) {
        for (const view of ["grid", "list", "carousel", "tabs"]) {
          const window = await open(page, "purchase", {
            layout: patch({ based_on: base, blocks: blocks(base, view) }),
          });
          const behind = view === "tabs" ? 1 : 0;
          const note = `${base} ${view} ${size.width}`;
          await expect(window.locator(".co-scene-page"), note).toHaveCount(behind);
          await expect(window.locator(".co-picture-room"), note).toHaveCount(behind);
          if (behind) continue;
          await expect(window.locator(".co-picture").first(), note).toBeVisible();
          await expect(window.locator(".co-stage-lines"), note).toHaveCount(0);
          // The cards start under the header, not where a picture would end.
          const gap = await window.evaluate((card) => {
            const top = (part: string) => card.querySelector(part)!.getBoundingClientRect();
            return top('[data-block="tariffs"]').top - top(".co-title").bottom;
          });
          expect(gap, note).toBeGreaterThan(0);
          if (size === PHONE) expect(gap, note).toBeLessThan(70);
        }
      }
    }
    await page.setViewportSize(PHONE);
    // Cards without pictures leave theirs on the stage, and so does a screen with its own.
    const plain = blocks("prism", "list").map((block) =>
      block.type === "tariffs" ? { ...block, show: ["traffic"] } : block
    );
    const bare = await open(page, "purchase", {
      layout: patch({ based_on: "prism", blocks: plain }),
    });
    await expect(bare.locator(".co-scene-page")).toHaveCount(1);
    const own = await open(page, "purchase", {
      layout: patch({
        based_on: "prism",
        blocks: blocks("prism", "grid"),
        picture: "builtin:shield",
      }),
    });
    await expect.poll(() => still(own)).toMatch(/shield/);
    const pair = await open(page, "change", {
      layout: patch({
        based_on: "prism",
        scenarios: {
          tariff_change: {
            blocks: [
              { type: "header", view: "caption" },
              { type: "tariffs", view: "pair", show: ["image"] },
              { type: "strategy", view: "strip" },
              { type: "methods", view: "strip" },
              { type: "summary", view: "sticky" },
            ],
          },
        },
      }),
    });
    await expect(pair.locator(".co-pair-picture").first()).toBeVisible();
    await expect(pair.locator(".co-scene-page, .co-object")).toHaveCount(0);
  });

  test("moves an own picture only when asked, and only the one in front", async ({ page }) => {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200"><path d="M200 20L260 180H140Z" fill="red"/></svg>`;
    const shape = `data:image/svg+xml,${encodeURIComponent(svg).replace(/'/g, "%27")}`;
    const tariffsOf = { standard: { image: shape }, premium: { image: shape } };
    const moving = (window: Locator) =>
      window.evaluate(
        (card) =>
          card.getAnimations({ subtree: true }).filter((animation) => {
            const { animationName } = animation as CSSAnimation;
            return animationName?.startsWith("co-float") && animation.playState === "running";
          }).length
      );
    const floats = { object_motion: "float" };
    const still = await open(page, "purchase", {
      layout: patch({ based_on: "prism", tariffs: tariffsOf }),
    });
    expect(await moving(still)).toBe(0);
    // The shape stands in the middle though the file has it at its side.
    const { over, under } = await standing(still);
    expect(Math.abs(over - under)).toBeLessThan(6);
    const layout = patch({ based_on: "prism", tariffs: tariffsOf, surface: floats });
    const window = await open(page, "purchase", { layout });
    await expect(window.locator(".is-moving")).toHaveCount(1);
    await expect.poll(() => moving(window)).toBeGreaterThan(0);
    for (let time = 0; time < 5; time += 1) {
      const place = await standing(window);
      expect(Math.min(place.over, place.under)).toBeGreaterThanOrEqual(4);
      await page.waitForTimeout(450);
    }
    // Glass has a motion of its own.
    const glass = await open(page, "purchase", {
      layout: patch({ based_on: "prism", surface: floats }),
    });
    expect(await moving(glass)).toBe(0);
    const none = await open(page, "purchase", {
      layout: patch({ based_on: "prism", tariffs: tariffsOf, surface: floats, motion: "none" }),
    });
    expect(await moving(none)).toBe(0);
    await page.emulateMedia({ reducedMotion: "reduce" });
    const calm = await open(page, "purchase", { layout });
    expect(await moving(calm)).toBe(0);
  });
});

test("its pieces serve any template, and one of them is enough", async ({ page }) => {
  const window = await open(page, "purchase", {
    layout: patch({
      based_on: "poster",
      surface: { lead: "plate" },
      picture: "builtin:shield",
    }),
  });
  await expect(plate(window)).toContainText("Стандарт");
  await expect(window.locator(".co-names")).toBeVisible();
  await expect(window.locator(".co-art-file").first()).toHaveAttribute("src", /glass\/shield-dark/);
  const tiles = await open(page, "purchase", {
    layout: patch({ based_on: "poster", surface: { tiles: "glass" } }),
  });
  await expect(tiles.locator(".co-poster:not(.is-plate)")).toBeVisible();
  await expect(tiles.locator(".co-strip-cell").first()).toHaveCSS("border-radius", /[1-9]/);
  const card = await open(page, "purchase", {
    layout: patch({ based_on: "showcase", tariffs: { standard: { image: "builtin:crown" } } }),
  });
  await expect(card.locator(".co-picture .co-art-file").first()).toBeVisible();
});

test("a shop without the template downloads none of its files", async ({ page }) => {
  const files: string[] = [];
  page.on("request", (request) => {
    if (/checkout-art|Manrope|IBMPlexMono/.test(request.url())) files.push(request.url());
  });
  for (const layout of ["classic", "steps", "compact", "showcase"]) {
    await page.goto(`/demo/runtime/${SCREENS.purchase.address}&checkout_layout=${layout}`);
    await page.locator('[data-webapp-action="open-payment"]:visible').first().click();
    await expect(page.locator(".dialog-card").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
  }
  expect(files).toEqual([]);
});

test("the editor offers figures in groups, and the preview takes one", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page
    .locator('[data-layout-key="prism"]')
    .getByRole("button", { name: /^Настроить/ })
    .click();
  const editor = page.locator(".cb-editor-dialog");
  // On a stage the window opens on the glass figures, in their groups.
  const window = await openMedia(editor.locator(".cb-look").first());
  await expect(window.locator('[role="tab"][aria-selected="true"]')).toHaveAttribute(
    "data-media-tab",
    "figures"
  );
  await expect(window.locator("[data-picture-group] h5")).toHaveText([
    "Тариф",
    "Защита и VPN",
    "Сеть",
  ]);
  await chooseMedia(page, "builtin:shield");
  const preview = editor.locator(".checkout-layout-preview .checkout");
  await expect.poll(() => still(preview)).toMatch(/shield-/);

  await editor.locator('.cb-rail-item[data-step="first_purchase"]').click();
  await editor.getByRole("tab", { name: "Фон и постановка" }).click();
  await editor
    .getByRole("group", { name: "Название и цифры" })
    .getByRole("button", { name: "На фоне" })
    .click();
  await expect(preview.locator(".co-plate")).toHaveCount(0);
  await expect(preview.locator(".co-poster .co-lead-title").first()).toBeVisible();
  // Bars belong to a plate: without one their switch is gone.
  await editor.locator('.cb-part[data-block="tariffs"] .cb-part-head').click();
  await expect(editor.getByText("Шкала трафика")).toHaveCount(0);
});

test("the sizes of prices and titles are seen on every screen", async ({ page }) => {
  const sizes = async (name: string, typography: Record<string, string>) => {
    const own = Object.fromEntries(
      ["renewal", "tariff_change", "addon", "balance_topup", "gift"].map((screen) => [
        screen,
        { typography },
      ])
    );
    const window = await open(page, name, {
      layout: patch({ based_on: "prism", typography, scenarios: own }),
    });
    return window.evaluate((card) => {
      const size = (query: string) => {
        const node = [...card.querySelectorAll(query)].find((one) => one.getClientRects().length);
        return node ? Number.parseFloat(getComputedStyle(node).fontSize) : 0;
      };
      const fits = [...card.querySelectorAll<HTMLElement>(".co-strip-value")].every(
        (value) => value.scrollWidth <= value.clientWidth + 1 && value.offsetHeight < 40
      );
      const pay = ".payment-submit-button :is(number-flow-svelte, .co-pay-price)";
      return { tile: size(".co-strip-value"), pay: size(pay), title: size(".co-title"), fits };
    });
  };
  for (const name of ["purchase", "renewal", "addon", "topup"]) {
    const usual = await sizes(name, { price: "m", title: "l" });
    const large = await sizes(name, { price: "l", title: "xl" });
    const huge = await sizes(name, { price: "xl", title: "xl" });
    // A purchase has its periods on tiles; here the others have other views.
    if (name === "purchase" || name === "renewal") {
      expect(large.tile, name).toBeGreaterThan(usual.tile * 1.15);
      expect(huge.tile, name).toBeGreaterThan(large.tile);
    }
    expect(large.pay, name).toBeGreaterThan(usual.pay * 1.15);
    expect(large.title, name).toBeGreaterThan(usual.title * 1.15);
    expect([usual.fits, large.fits, huge.fits], name).toEqual([true, true, true]);
  }
});

test("the editor offers the ways to choose a tariff", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/demo/runtime/app/?screen=admin&admin_section=appearance");
  await page
    .locator('[data-layout-key="prism"]')
    .getByRole("button", { name: /^Настроить/ })
    .click();
  const editor = page.locator(".cb-editor-dialog");
  await editor.locator('.cb-rail-item[data-step="first_purchase"]').click();
  await editor.getByRole("tab", { name: "Фон и постановка" }).click();
  await editor.locator('.cb-part[data-block="tariffs"] .cb-part-head').click();
  const ways = editor.getByRole("group", { name: "Как выбирают тариф" });
  const preview = editor.locator(".checkout-layout-preview .checkout");
  await expect(ways.getByRole("button", { name: "Соседи на сцене" })).toHaveAttribute(
    "aria-pressed",
    "true"
  );
  await expect(preview.locator(".co-beside").first()).toBeAttached();
  await ways.getByRole("button", { name: "Названия листаются" }).click();
  await expect(preview.locator(".co-turner-names")).toBeVisible();
  await ways.getByRole("button", { name: "Полоса названий" }).click();
  await expect(preview.locator(".co-turner-names, .co-beside")).toHaveCount(0);
  // Glass moves by itself: there is nothing to switch on before a picture of one's own.
  await editor.getByRole("tab", { name: "Окно" }).click();
  await expect(editor.getByText("Своя картинка покачивается")).toHaveCount(0);
});

test("the order of a wide window shares its free space, and after a row the total has no second line", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  const look = (window: Locator) =>
    window.locator(".co-order").evaluate((order) => {
      const blocks = ([...order.children] as HTMLElement[]).filter((node) => node.offsetHeight);
      const gaps = blocks
        .slice(1)
        .map((node, i) => node.offsetTop - blocks[i].offsetTop - blocks[i].offsetHeight);
      const row = order.querySelector("[data-last] > :is(.co-disclosure, .balance-discount)");
      const total = order.querySelector(".co-total")!;
      return {
        air: Number.parseFloat((order as HTMLElement).style.getPropertyValue("--co-air")),
        hole: gaps.at(-1)!,
        row: row && getComputedStyle(row).borderBottomColor,
        line: getComputedStyle(total).borderTopColor,
        long: order.scrollHeight > order.clientHeight,
      };
    });

  for (const screen of ["purchase", "change", "addon"]) {
    const window = await open(page, screen);
    await expect.poll(async () => (await look(window)).air, { message: screen }).toBeGreaterThan(0);
    const { air, hole, long } = await look(window);
    expect(air, screen).toBeLessThanOrEqual(24);
    expect(hole, screen).toBeLessThan(60);
    expect(long, screen).toBe(false);
  }

  const gift = await open(page, "gift");
  await expect.poll(async () => (await look(gift)).line).toBe("rgba(0, 0, 0, 0)");
  const full = await look(gift);
  expect(full.row).not.toBe("rgba(0, 0, 0, 0)");
  // The choice to tell the name fills this window, and nothing in it scrolls.
  await expect(gift.getByText("Показать получателю моё имя")).toBeVisible();
  expect(full.long).toBe(false);
  expect(full.hole).toBeLessThan(60);

  // A row that opens takes the space back before anything has to scroll.
  const purchase = await open(page, "purchase");
  await expect.poll(async () => (await look(purchase)).air).toBeGreaterThan(0);
  const before = await look(purchase);
  await purchase.locator('[data-block="promo"] .co-row-button').click();
  await expect.poll(async () => (await look(purchase)).air).toBeLessThan(before.air);

  // Under tiles there is no line yet, so the total keeps its own.
  const change = await open(page, "change");
  expect((await look(change)).line).not.toBe("rgba(0, 0, 0, 0)");
});
