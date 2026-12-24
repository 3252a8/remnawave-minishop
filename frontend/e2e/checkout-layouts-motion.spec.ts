import { expect, test, type Locator, type Page } from "@playwright/test";

// How checkout windows move: what leaves fades instead of vanishing, rows and edges
// glide to their new places, and nothing starts anew that is already there. Every test
// looks at the frames as they are painted, not at the places things end up in.

const PHONE = { width: 390, height: 844 };
const DESKTOP = { width: 1366, height: 860 };

const ADDRESSES = {
  purchase: ["home?mock=checkout-tariffs", "open-payment"],
  renewal: ["home?mock=checkout-tariffs-renewal", "open-payment"],
  change: ["home?mock=checkout-tariffs-renewal", "open-tariff-change"],
  addon: ["devices?mock=devices", "open-device-topup"],
  methods: ["home?mock=balance-recurring-methods", "open-payment"],
} as const;

async function open(
  page: Page,
  name: keyof typeof ADDRESSES,
  layout: string | Record<string, unknown>
): Promise<Locator> {
  const [address, action] = ADDRESSES[name];
  const key = typeof layout === "string" ? layout : encodeURIComponent(JSON.stringify(layout));
  await page.goto(`/demo/runtime/${address}&checkout_layout=${key}`);
  const button = page.locator(`[data-webapp-action="${action}"]:visible`).first();
  await button.waitFor();
  await button.click();
  const window = page.locator(".checkout");
  await expect(window.locator(".payment-submit-button")).toBeVisible();
  // The window has come, and so have its pictures.
  await page.waitForTimeout(900);
  return window;
}

type Look = {
  top: number;
  left: number;
  bottom: number;
  width: number;
  opacity: number;
  hidden: boolean;
};

/**
 * Presses `press` and writes down where every one of `names` is in the painted frames
 * after it; the first entry is from before. A frame is looked at once it is laid out
 * and painted, when the observers of sizes have had their say.
 */
async function film(
  window: Locator,
  press: string,
  names: Record<string, string>,
  time = 700
): Promise<Record<string, Look[]>> {
  return window.evaluate(
    async (card, [press, names, time]) => {
      const nodes = Object.entries(names).map(
        ([name, query]) => [name, card.querySelector<HTMLElement>(query)!] as const
      );
      const seen = Object.fromEntries(nodes.map(([name]) => [name, [] as Look[]]));
      const look = () => {
        for (const [name, node] of nodes) {
          const { top, left, bottom, width } = node.getBoundingClientRect();
          const { opacity, visibility } = getComputedStyle(node);
          const hidden = visibility === "hidden";
          seen[name].push({ top, left, bottom, width, opacity: Number(opacity), hidden });
        }
      };
      const painted = () =>
        new Promise<void>((resolve) =>
          requestAnimationFrame(() => {
            const { port1, port2 } = new MessageChannel();
            port1.onmessage = () => resolve();
            port2.postMessage(0);
          })
        );
      await painted();
      look();
      const target = card.querySelector<HTMLElement>(press)!;
      target.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, button: 1 }));
      target.click();
      const end = performance.now() + time;
      while (performance.now() < end) {
        await painted();
        look();
      }
      return seen;
    },
    [press, names, time] as const
  );
}

/** The share of the whole way that was made between two frames at most: all of it is a jump. */
function longestStep(frames: Look[], of: (look: Look) => number): number {
  const places = frames.map(of);
  const way = Math.abs(places.at(-1)! - places[0]);
  const steps = places.slice(1).map((place, index) => Math.abs(place - places[index]));
  return Math.max(...steps) / Math.max(1, way);
}

test.beforeEach(async ({ page }) => {
  await page.setViewportSize(PHONE);
});

for (const template of ["poster", "prism"]) {
  test(`${template}: a tariff that is left fades out, it is not gone at once`, async ({ page }) => {
    // A busy computer may paint nothing of the way: then it is filmed once more.
    await expect(async () => {
      const window = await open(page, "change", template);
      const seen = await film(
        window,
        '[data-block="tariffs"] [role=radio][aria-checked=false]',
        { words: ".co-poster-page:not([aria-hidden])", picture: ".co-scene-page.is-front" },
        500
      );
      for (const frames of Object.values(seen)) {
        // It is seen while it has any strength left, and it loses it step by step.
        expect(frames.filter(({ hidden, opacity }) => hidden && opacity > 0.05)).toEqual([]);
        expect(frames.some(({ opacity }) => opacity > 0.1 && opacity < 0.9)).toBe(true);
      }
    }).toPass({ timeout: 30_000 });
  });
}

test("the names of posters are not washed over while one turns", async ({ page }) => {
  const window = await open(page, "purchase", "poster");
  const names = window.locator(".co-names");
  await names.evaluate((row) => {
    row.querySelector<HTMLElement>("[role=radio]:last-child")!.click();
    return new Promise<void>((resolve) =>
      requestAnimationFrame(() =>
        requestAnimationFrame(() => {
          for (const animation of document.getAnimations()) {
            const { target } = animation.effect as KeyframeEffect;
            if (!target?.closest(".co-poster")) continue;
            animation.pause();
            animation.currentTime = 200;
          }
          resolve();
        })
      )
    );
  });
  // The strongest ink of a name that is not chosen: ground over it would make it pale.
  const strongest = async () => {
    const shot = await names.getByRole("radio").first().screenshot();
    return page.evaluate(async (data) => {
      const image = new Image();
      image.src = `data:image/png;base64,${data}`;
      await image.decode();
      const canvas = document.createElement("canvas");
      [canvas.width, canvas.height] = [image.width, image.height];
      const context = canvas.getContext("2d")!;
      context.drawImage(image, 0, 0);
      // Away from the edges of the cell.
      const { data: pixels } = context.getImageData(8, 10, image.width - 16, image.height - 20);
      let best = 0;
      for (let at = 0; at < pixels.length; at += 4) best = Math.max(best, pixels[at + 1]);
      return best;
    }, shot.toString("base64"));
  };
  const turning = await strongest();
  await page.evaluate(() => document.getAnimations().forEach((one) => one.play()));
  await page.waitForTimeout(700);
  expect(Math.abs((await strongest()) - turning)).toBeLessThan(12);
});

test("what is left gives way to what is chosen: the place is never empty", async ({ page }) => {
  for (const [name, layout, shown] of [
    ["change", "showcase", ".is-target .co-pair-content:not(.is-ghost)"],
    // Without a slide the figures of a stage take their new places all at once.
    ["purchase", { based_on: "prism", motion: "subtle" }, ".co-scene-page"],
  ] as const) {
    const window = await open(page, name, layout);
    const first = await window.evaluate(async (card, shown) => {
      const strongest = () =>
        Math.max(
          ...[...card.querySelectorAll(shown)].map((node) => Number(getComputedStyle(node).opacity))
        );
      card
        .querySelector<HTMLElement>(
          '[data-block="tariffs"] [role=radio][aria-checked=true] ~ [role=radio]'
        )!
        .click();
      const seen: number[] = [];
      const start = performance.now();
      while (performance.now() - start < 80) {
        await new Promise(requestAnimationFrame);
        seen.push(strongest());
      }
      return Math.min(...seen);
    }, shown);
    // A part of the way: soon after it both are half there.
    expect(first, name).toBeGreaterThan(0.15);
  }
});

test("a tariff that is chosen again on its way out turns back from there", async ({ page }) => {
  const window = await open(page, "change", "showcase");
  const steps = await window.evaluate(async (card) => {
    const content = card.querySelector(".is-target .co-pair-content:not(.is-ghost)")!;
    const [first, second] = card.querySelectorAll<HTMLElement>(
      '[data-block="tariffs"] [role=radio]'
    );
    const seen = [1];
    const watch = async (time: number) => {
      const end = performance.now() + time;
      while (performance.now() < end) {
        await new Promise(requestAnimationFrame);
        seen.push(Number(getComputedStyle(content).opacity));
      }
    };
    second.click();
    await watch(130);
    first.click();
    await watch(500);
    return { lowest: Math.min(...seen), last: seen.at(-1), still: content.isConnected, seen };
  });
  expect(steps.lowest).toBeLessThan(0.8);
  expect(steps.still).toBe(true);
  expect(steps.last).toBe(1);
  const way = 1 - steps.lowest;
  const jumps = steps.seen.slice(1).map((at, index) => Math.abs(at - steps.seen[index]));
  expect(Math.max(...jumps) / way).toBeLessThan(0.92);
});

test("a sheet grows upwards: the pay button stays, the rows over it go along", async ({ page }) => {
  const window = await open(page, "purchase", "compact");
  const { pay, card, methods } = await film(
    window,
    '[data-block="methods"] .co-row-button',
    {
      pay: ".payment-submit-button",
      card: ":scope > .dialog-head",
      methods: '[data-block="methods"]',
    },
    800
  );
  for (const { top } of pay) expect(Math.abs(top - pay[0].top)).toBeLessThan(2);
  expect(card[0].top - card.at(-1)!.top).toBeGreaterThan(60);
  for (const frames of [card, methods]) {
    expect(longestStep(frames, ({ top }) => top)).toBeLessThan(0.92);
  }
});

test("the words beside the pay button never cross it on their way", async ({ page }) => {
  const names = { words: ".co-bar-copy", pay: ".payment-submit-button" };
  // A price in words needs the whole row for the button, and the words go over it.
  const wide = await open(page, "methods", "showcase");
  const { words, pay } = await film(
    wide,
    '[data-block="methods"] [role=radio]:nth-child(3)',
    names
  );
  expect(pay.at(-1)!.width).toBeGreaterThan(pay[0].width + 100);
  for (const [index, { bottom }] of words.entries()) {
    if (index) expect(bottom).toBeLessThanOrEqual(pay[index].top + 1);
  }
  // As long as they stay beside it they only step up or down, and do not go out.
  const narrow = await open(page, "renewal", "showcase");
  const another = '[data-block="periods"] [role=radio][aria-checked=false]';
  const { words: same } = await film(narrow, another, names);
  expect(same.filter(({ opacity }) => opacity < 1)).toEqual([]);
});

test("a centred window moves both of its edges, and back from halfway", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  const window = await open(page, "purchase", "compact");
  const places = await window.evaluate(async (card) => {
    const row = card.querySelector<HTMLElement>('[data-block="methods"] .co-row-button')!;
    const seen: { top: number; bottom: number }[] = [];
    const painted = () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => {
          const { port1, port2 } = new MessageChannel();
          port1.onmessage = () => resolve();
          port2.postMessage(0);
        })
      );
    const watch = async (time: number) => {
      const end = performance.now() + time;
      while (performance.now() < end) {
        await painted();
        const { top, bottom } = card.getBoundingClientRect();
        seen.push({ top, bottom });
      }
    };
    await watch(50);
    row.click();
    await watch(90);
    row.click();
    await watch(600);
    return seen;
  });
  const [first, last] = [places[0], places.at(-1)!];
  expect(Math.abs(first.top - last.top)).toBeLessThan(2);
  const highest = Math.min(...places.map(({ top }) => top));
  const lowest = Math.max(...places.map(({ bottom }) => bottom));
  expect(first.top - highest).toBeGreaterThan(20);
  // Both edges go the same way out: none runs ahead of the other.
  expect(Math.abs(first.top - highest - (lowest - first.bottom))).toBeLessThan(4);
});

test("rows of an order glide when the one over them gets smaller", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  const window = await open(page, "purchase", "prism");
  const order = window.locator(".co-order");
  // A scroll bar that comes with a row more takes no place from the rows.
  await expect(order).toHaveCSS("scrollbar-gutter", "stable");
  const { promo, close } = await film(
    window,
    '[data-block="balance"] [role=switch]',
    { promo: '[data-block="promo"]', close: ".co-close" },
    600
  );
  expect(Math.abs(promo.at(-1)!.top - promo[0].top)).toBeGreaterThan(20);
  expect(longestStep(promo, ({ top }) => top)).toBeLessThan(0.92);
  for (const { left } of close) expect(Math.abs(left - close[0].left)).toBeLessThan(1);
});

test("rows of a window that was scrolled stay where they are seen", async ({ page }) => {
  const window = await open(page, "purchase", "showcase");
  // With a dearer tariff the balance pays a part, and its row opens another one under it.
  await window.locator('[data-block="tariffs"] [role=radio]').last().click({ force: true });
  const balance = window.locator('[data-block="balance"] [role=switch]').first();
  await balance.click();
  await page.waitForTimeout(900);
  await window
    .locator(".scroll-area__viewport")
    .evaluate((node) => node.scrollTo({ top: node.scrollHeight, behavior: "instant" }));
  await page.waitForTimeout(300);
  const { periods } = await film(window, '[data-block="balance"] [role=switch]', {
    periods: '[data-block="periods"]',
  });
  const way = Math.abs(periods.at(-1)!.top - periods[0].top);
  const tops = periods.map(({ top }) => top);
  expect(Math.max(...tops) - Math.min(...tops)).toBeLessThan(way + 3);
  if (way > 8) expect(longestStep(periods, ({ top }) => top)).toBeLessThan(0.92);
});

test("the title makes room for the way back", async ({ page }) => {
  const window = await open(page, "purchase", "steps");
  const { title } = await film(window, ".payment-submit-button", { title: ".co-header-copy" });
  expect(title.at(-1)!.left - title[0].left).toBeGreaterThan(30);
  expect(longestStep(title, ({ left }) => left)).toBeLessThan(0.92);
});

test("rolling digits bring no scroll bar with them", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  const window = await open(page, "addon", "poster");
  const over = await window.evaluate(async (card) => {
    const column = card.querySelector(".co-choices")!;
    card
      .querySelector<HTMLElement>('[data-block="addons"] [role=radio][aria-checked=false]')!
      .click();
    const seen = new Set<number>();
    const end = performance.now() + 1200;
    while (performance.now() < end) {
      await new Promise(requestAnimationFrame);
      seen.add(column.scrollHeight - column.clientHeight);
    }
    return [...seen];
  });
  expect(over).toEqual([0]);
});

test("an object goes to the place that is left for it", async ({ page }) => {
  const window = await open(page, "change", "prism");
  const { object } = await film(
    window,
    '[data-block="strategy"] [role=radio][aria-checked=false]',
    { object: ".co-scene-page.is-front .co-object" },
    700
  );
  expect(Math.abs(object.at(-1)!.width - object[0].width)).toBeGreaterThan(30);
  expect(longestStep(object, ({ width }) => width)).toBeLessThan(0.92);
  expect(longestStep(object, ({ top, bottom }) => top + bottom)).toBeLessThan(0.92);
});

test("the light behind a window turns from colour to colour and never goes out", async ({
  page,
}) => {
  const window = await open(page, "purchase", "showcase");
  const lights = await window.evaluate(async (card) => {
    const cards = [...card.querySelectorAll<HTMLElement>(".co-carousel-card")];
    const at = cards.findIndex((node) => node.ariaChecked === "true");
    const seen: number[][] = [];
    for (const [press, time] of [
      [cards[at + 1] || cards[at - 1], 200],
      [cards[at], 200],
      [cards[at + 1] || cards[at - 1], 900],
    ] as const) {
      press.click();
      const end = performance.now() + time;
      while (performance.now() < end) {
        await new Promise(requestAnimationFrame);
        seen.push(
          [...card.querySelectorAll(".co-backdrop")].map((light) =>
            Number(getComputedStyle(light).opacity)
          )
        );
      }
    }
    return seen;
  });
  // One light all the time: two that take turns are half as strong between them.
  expect(lights.filter((frame) => frame.length !== 1 || frame[0] !== 1)).toEqual([]);
});

/** The colour of the chosen period in the painted frames after a press. */
async function colours(window: Locator, press: string, time = 700): Promise<number[][]> {
  return window.evaluate(
    async (card, [press, time]) => {
      const seen: number[][] = [];
      const look = () => {
        const cell = card.querySelector('[data-block="periods"] .co-strip-cell.is-active');
        if (cell)
          seen.push(
            (getComputedStyle(cell).boxShadow.match(/[\d.]+/g) || []).slice(0, 3).map(Number)
          );
      };
      look();
      card.querySelector<HTMLElement>(press)!.click();
      const end = performance.now() + time;
      while (performance.now() < end) {
        await new Promise<void>((resolve) =>
          requestAnimationFrame(() => {
            const { port1, port2 } = new MessageChannel();
            port1.onmessage = () => resolve();
            port2.postMessage(0);
          })
        );
        look();
      }
      return seen;
    },
    [press, time] as const
  );
}
const different = (looks: number[][]) => new Set(looks.map((look) => look.join())).size;

for (const template of ["prism", "poster"]) {
  test(`${template}: the chosen period turns to the colour of another tariff`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: "dark" });
    await page.setViewportSize(DESKTOP);
    const window = await open(page, "purchase", template);
    const other = '[data-block="tariffs"] [role=radio][aria-checked=true] ~ [role=radio]';
    expect(different(await colours(window, other))).toBeGreaterThan(4);
    // Another period of the same tariff has its colour at once.
    const period = '[data-block="periods"] [role=radio][aria-checked=false]';
    expect(different(await colours(window, period))).toBe(1);
  });
}

test("the pay button comes to life without a dark flash", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  for (const template of ["prism", "poster"]) {
    const window = await open(page, "purchase", template);
    const seen = await window.locator(".payment-submit-button").evaluate(async (node) => {
      const button = node as HTMLButtonElement;
      const colours = new Set<string>();
      const look = () => colours.add(getComputedStyle(button).backgroundColor);
      button.disabled = true;
      await new Promise((resolve) => setTimeout(resolve, 400));
      look();
      button.disabled = false;
      const end = performance.now() + 400;
      while (performance.now() < end) {
        await new Promise(requestAnimationFrame);
        look();
      }
      return [...colours];
    });
    expect(seen, template).toHaveLength(1);
  }
});

test("the names of both neighbours come in, they are not there at once", async ({ page }) => {
  const window = await open(page, "purchase", "prism");
  const before = window.locator(".co-beside button.is-before");
  await window.locator(".co-beside button.is-after").click();
  await expect(before).toHaveCSS("animation-name", "co-beside-before");
  await expect(before).toHaveCSS("opacity", "0.86");
});

test("a step more or less: its line grows, and the others make room", async ({ page }) => {
  const window = await open(page, "purchase", "steps");
  const lines = window.locator(".co-progress span");
  const tariffs = window.locator('[data-block="tariffs"] [role=radio]');
  await tariffs.nth(1).click();
  await expect(lines).toHaveCount(3);
  await page.waitForTimeout(500);
  // The first tariff has one period: there is nothing to ask about it.
  const seen = await film(
    window,
    '[data-block="tariffs"] [role=radio]',
    { line: ".co-progress span" },
    600
  );
  await expect(lines).toHaveCount(2);
  expect(seen.line.at(-1)!.width).toBeGreaterThan(seen.line[0].width * 1.3);
  expect(longestStep(seen.line, ({ width }) => width)).toBeLessThan(0.6);
});

test("a page that is caught on its way goes on from there", async ({ page }) => {
  for (const [template, place, front] of [
    ["poster", ".co-picture-room", ".co-scene-page.is-front"],
    ["prism", ".co-picture-room", ".co-scene-page.is-front"],
    ["showcase", ".co-carousel-track", ".co-carousel-card.is-active"],
  ] as const) {
    // It may have arrived before a busy computer catches it: then it is caught once more.
    await expect(async () => {
      const window = await open(page, "purchase", template);
      const box = (await window.locator(place).first().boundingBox())!;
      const jump = await window.evaluate(
        async (card, [place, front, x, y]) => {
          const surface = card.querySelector<HTMLElement>(place)!;
          const finger = (type: string, by = 0) =>
            surface.dispatchEvent(
              new PointerEvent(type, {
                bubbles: true,
                pointerId: 1,
                button: 0,
                clientX: x + by,
                clientY: y,
              })
            );
          surface.setPointerCapture = () => {};
          const radios = [
            ...card.querySelectorAll<HTMLElement>('[data-block="tariffs"] [role=radio]'),
          ];
          const at = radios.findIndex((node) => node.ariaChecked === "true");
          (radios[at + 1] || radios[at - 1]).click();
          await new Promise((resolve) => setTimeout(resolve, 70));
          const left = () => card.querySelector(front)!.getBoundingClientRect().left;
          await new Promise(requestAnimationFrame);
          finger("pointerdown");
          finger("pointermove", 4);
          const before = left();
          finger("pointermove", 8);
          await new Promise((resolve) => queueMicrotask(() => resolve(undefined)));
          const after = left();
          const going = Math.abs(
            new DOMMatrix(getComputedStyle(card.querySelector(front)!).transform).m41
          );
          finger("pointerup", 8);
          return { by: Math.abs(after - before), going };
        },
        [place, front, box.x + box.width / 2, box.y + Math.min(box.height / 2, 120)] as const
      );
      expect(jump.going, template).toBeGreaterThan(20);
      expect(jump.by, template).toBeLessThan(24);
    }).toPass({ timeout: 30_000 });
  }
});

test("the mark of a saving takes the colour of the chosen part straight away", async ({ page }) => {
  const window = await open(page, "purchase", "compact");
  const saving = window.locator('[data-block="periods"] .co-saving');
  const colours = await saving.evaluate(async (node) => {
    const strength = () => {
      const [r, g, b] = getComputedStyle(node)
        .color.match(/[\d.]+/g)!
        .map(Number);
      return r + g + b;
    };
    const seen = [strength()];
    node.closest<HTMLElement>("button")!.click();
    const end = performance.now() + 600;
    while (performance.now() < end) {
      await new Promise(requestAnimationFrame);
      seen.push(strength());
    }
    return seen;
  });
  // From yellow to dark, without a flash of white between them.
  expect(Math.max(...colours)).toBeLessThanOrEqual(Math.max(colours[0], colours.at(-1)!) + 4);
});

test.describe("a clip of glass", () => {
  const decodes = (page: Page) =>
    page.evaluate(
      async () =>
        typeof VideoDecoder === "function" &&
        (await VideoDecoder.isConfigSupported({ codec: "avc1.640028" })).supported
    );

  test("goes on when its tariff is back before it is let go", async ({ page }) => {
    const window = await open(page, "purchase", "prism");
    test.skip(!(await decodes(page)), "this browser has no H.264");
    const canvas = window.locator(".co-scene-page.is-front .co-glass.is-playing canvas").first();
    await expect(canvas).toBeVisible();
    await canvas.evaluate((node) => node.setAttribute("data-first", ""));
    await window.evaluate(async (card) => {
      const radios = [...card.querySelectorAll<HTMLElement>(".co-beside [role=radio]")];
      const at = radios.findIndex((node) => node.ariaChecked === "true");
      (radios[at + 1] || radios[at - 1]).click();
      await new Promise((resolve) => setTimeout(resolve, 250));
      radios[at].click();
    });
    // Longer than a clip that is let go stays, and a new one takes to come.
    await page.waitForTimeout(1800);
    const clips = window.locator(".co-scene-page.is-front .co-sharp canvas");
    await expect(clips).toHaveCount(1);
    await expect(clips).toHaveAttribute("data-first", "");
  });

  test("makes its entrance once, whatever light the window is in", async ({ page }) => {
    const window = await open(page, "addon", "prism");
    test.skip(!(await decodes(page)), "this browser has no H.264");
    const phones = window.locator(".co-scene-page.is-front .co-glass");
    await expect(phones).toHaveClass(/is-swaying/, { timeout: 10_000 });
    const clips = await window.evaluate(async (card) => {
      const seen = new Set<string>();
      const glass = card.querySelector(".co-scene-page.is-front .co-glass")!;
      const shell = document.querySelector(".theme-light, .theme-dark")!;
      shell.classList.toggle("theme-light");
      shell.classList.toggle("theme-dark");
      const end = performance.now() + 1800;
      while (performance.now() < end) {
        await new Promise(requestAnimationFrame);
        seen.add(`${glass.querySelectorAll("canvas:not(.co-soft)").length}`);
        seen.add(/-0\.webp/.test(glass.querySelector("img")!.src) ? "start" : "rest");
      }
      return [...seen].sort();
    });
    expect(clips).toEqual(["0", "rest"]);
  });
});
