import { expect, test, type Locator } from "@playwright/test";
import { brokenWords, drawDraft, openPreview, still, type Draft } from "./theme-cabinet-preview";

// The views of «Devices» a theme chooses, on real widths and states of a customer: words are
// whole, nothing lies over anything, the glass figure is cut by nothing but the edge of its
// card, every button says what it does.

const PLACES = ["seats", "number", "stage", "line"] as const;
const LISTS = ["list", "shelf", "focus"] as const;
const SMALL = { width: 320, height: 900 };
const PHONE = { width: 390, height: 900 };
const TABLET = { width: 768, height: 1000 };
const COMPUTER = { width: 1280, height: 900 };
/** The customers of the preview's switch: free places, none left, no devices, a trial, no limit. */
const CUSTOMERS = ["", "devices_reached", "devices_none", "trial", "devices_unlimited"];

type Block = Record<string, unknown>;
const draft = (summary: Block, list: Block, topup: Block = {}): Draft => ({
  screens: {
    cabinet: {
      devices: {
        blocks: [
          { type: "summary", ...summary },
          { type: "topup", ...topup },
          { type: "list", ...list },
        ],
      },
    },
  },
});

/** What is wrong with a card: words near its edge or over each other, a cut figure, a mute button. */
function flaws(card: HTMLElement | SVGElement): string[] {
  const found = new Set<string>();
  const edge = card.getBoundingClientRect();
  type Item = { name: string; node: Element; box: DOMRect };
  const items: Item[] = [];
  const seen = (node: Element) => node.checkVisibility({ visibilityProperty: true });
  const texts = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const parent = text.parentElement!;
    const words = text.textContent!.trim();
    if (!words || !seen(parent) || parent.closest(".sr-only")) continue;
    const range = document.createRange();
    range.selectNodeContents(text);
    const box = range.getBoundingClientRect();
    // The box of a line is higher than its letters.
    const trim = Math.min(box.height * 0.18, 16);
    items.push({
      name: words,
      node: parent,
      box: new DOMRect(box.x, box.y + trim, box.width, Math.max(1, box.height - 2 * trim)),
    });
    if (box.left < edge.left + 7 || box.right > edge.right - 7) found.add(`edge: ${words}`);
    if (box.bottom - trim > edge.bottom - 5) found.add(`under the edge: ${words}`);
  }
  for (const node of card.querySelectorAll("button, .device-drawing, .devices-segments")) {
    if (!seen(node) || node.matches(".devices-tile-board .device-drawing[data-fresh=ghost]"))
      continue;
    // A drawing stands in the middle of its place: the device itself, not the place.
    const drawn = node.querySelector(".device-drawing-body");
    const box = (node.matches("svg") && drawn ? drawn : node).getBoundingClientRect();
    items.push({ name: node.getAttribute("class") || node.tagName, node, box });
    if (node.tagName !== "BUTTON") continue;
    const visible = [...node.querySelectorAll("span, strong")].some(
      (part) => part.textContent!.trim() && !part.closest(".sr-only") && seen(part)
    );
    const own = [...node.childNodes].some(
      (part) => part.nodeType === 3 && part.textContent!.trim()
    );
    if (!visible && !own) {
      if (!node.getAttribute("aria-label")) found.add(`no name: ${node.outerHTML.slice(0, 90)}`);
      // An icon alone is a square; a wide button without a word says nothing.
      if (node.matches(".btn") && box.width > box.height * 1.5)
        found.add("a wide button of an icon");
    }
  }
  // Lines of one group stand near, groups of different kinds twice as far: the numbers, the
  // facts, the actions. Side by side they need a column between them.
  const groups: [from: string, to: string, down: number][] = [
    [".devices-places-say, .devices-places-large, .devices-seats", ".devices-places-acts", 12.5],
    [".devices-places-note, .fact-list", ".devices-places-acts", 12.5],
    [".devices-seats", ".devices-places-say", 13.5],
    [".devices-places-count", ".devices-status:not(.sr-only)", 4.5],
    [".devices-row-name", ".fact-list", 9.5],
    [".devices-row > .fact-list", ".devices-row-idle > .btn", 12.5],
    [".devices-tile .devices-open", ".fact-list", 4.5],
    [".devices-focus-text h2", ".fact-list", 13.5],
    [".devices-focus-text", ".devices-places-acts", 13.5],
  ];
  for (const [from, to, down] of groups)
    for (const a of card.querySelectorAll(from))
      for (const b of card.querySelectorAll(to)) {
        // Parts of one row, one tile.
        const row = a.closest(".devices-row, .devices-tile");
        if (!seen(a) || !seen(b) || (row && !row.contains(b)) || a.contains(b)) continue;
        const [one, two] = [a.getBoundingClientRect(), b.getBoundingClientRect()];
        const side = Math.max(two.left - one.right, one.left - two.right);
        const under = Math.max(two.top - one.bottom, one.top - two.bottom);
        if (under < down && side < 5.5) found.add(`stuck: ${from} / ${to} ${under.toFixed(1)}`);
      }
  const image = card.querySelector(".devices-stage-figure > img");
  if (image) {
    const { x, y, width, height } = image.getBoundingClientRect();
    // The objects are round, the phones narrower than their file.
    const phones = Boolean(card.querySelector('[data-figure="phones"]'));
    const inset = phones ? [0.17, 0.05] : [0.24, 0.24];
    const box = new DOMRect(
      x + width * inset[0],
      y + height * inset[1],
      width * (1 - 2 * inset[0]),
      height * (1 - 2 * inset[1])
    );
    const room = card.querySelector(".devices-stage-room")!;
    if (getComputedStyle(room).overflow === "hidden") {
      const clip = room.getBoundingClientRect();
      if (box.top < clip.top - 0.5 || box.left < clip.left - 0.5 || box.right > clip.right + 0.5)
        found.add("the figure is cut at its top or side");
      if (box.bottom > clip.bottom + 0.5 && Math.abs(clip.bottom - edge.bottom) > 2)
        found.add("the figure is cut inside the card");
      if (clip.bottom - box.bottom > 1) found.add("the figure hangs over the edge it is cut by");
    } else if (box.bottom > edge.bottom + 1) found.add("the figure is out of the card");
    items.push({ name: "figure", node: image, box });
  }
  for (const [index, a] of items.entries())
    for (const b of items.slice(index + 1)) {
      if (a.node.contains(b.node) || b.node.contains(a.node)) continue;
      // The name of a row is a button over the whole row.
      const wide = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
      const high = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
      if (wide > 1.5 && high > 1.5) found.add(`over: ${a.name} / ${b.name}`);
    }
  return [...found];
}

async function check(app: Awaited<ReturnType<typeof drawDraft>>, what: string) {
  const root = app.locator(".app-shell");
  await root.evaluate(still);
  const image = app.locator(".devices-stage-figure > img");
  if (await image.count()) await expect(image).toHaveClass(/is-loaded/);
  expect
    .soft(await app.locator("main.content").evaluate(brokenWords), `${what}: words`)
    .toEqual([]);
  const cards: Locator = app.locator(
    ".devices-places-card, .devices-rows-card, .devices-tile, .devices-focus-card, .devices-none"
  );
  for (const card of await cards.all()) expect.soft(await card.evaluate(flaws), what).toEqual([]);
}

for (const [index, view] of PLACES.entries())
  for (const [size, widths] of [
    [SMALL, [{}, { phone_width: 3 }]],
    [PHONE, [{}, { phone_width: 3 }]],
    [TABLET, [{}]],
    [COMPUTER, [{}, { width: 4 }, { width: 3 }, { width: 2 }]],
  ] as const)
    test(`«${view}» at ${size.width} px in every state`, async ({ page }) => {
      test.slow();
      await openPreview(page, size);
      for (const width of widths)
        for (const customer of CUSTOMERS) {
          const list = LISTS[index % LISTS.length];
          const app = await drawDraft(
            page,
            draft(
              { variant: view, ...width },
              { variant: list, ...("width" in width ? { width: 6 } : {}) },
              // A narrow card with the button in it too: the button follows it in a whole row.
              "phone_width" in width ? { phone_width: 3 } : {}
            ),
            { screen: "devices", customer }
          );
          await check(app, `${view} ${size.width} ${JSON.stringify(width)} ${customer || "free"}`);
        }
    });

test("the stage with other figures, in both schemes and the built-in themes", async ({ page }) => {
  test.slow();
  await openPreview(page, PHONE);
  for (const size of [SMALL, PHONE, COMPUTER]) {
    await page.setViewportSize(size);
    for (const figure of ["builtin:shield", "builtin:router", "builtin:coin"])
      for (const own of [{}, { width: 3, phone_width: 3 }]) {
        const app = await drawDraft(
          page,
          draft({ variant: "stage", params: { figure }, ...own }, { variant: "list" }, own),
          { screen: "devices" }
        );
        await expect(app.locator(".devices-stage-figure > img")).toHaveAttribute(
          "src",
          new RegExp(`/${figure.slice(8)}-`)
        );
        await check(app, `${figure} ${size.width} ${JSON.stringify(own)}`);
      }
  }
  await page.setViewportSize(PHONE);
  for (const based_on of ["windows95", "ascii"] as const)
    for (const variant of ["dark", "light"])
      for (const [index, view] of PLACES.entries()) {
        const app = await drawDraft(
          page,
          { based_on, ...draft({ variant: view }, { variant: LISTS[index % 3] }) },
          { screen: "devices", variant, customer: "devices_reached" }
        );
        await check(app, `${based_on} ${variant} ${view}`);
      }
});

test("a seat and a tile are buttons with names, the latest device first", async ({ page }) => {
  await openPreview(page, PHONE);
  const app = await drawDraft(page, draft({ variant: "seats" }, { variant: "shelf" }), {
    screen: "devices",
  });
  const seats = app.locator(".devices-seats");
  await expect(seats.getByRole("button")).toHaveCount(3);
  await expect(seats.getByRole("button").first()).toHaveAccessibleName(/^iPhone 15 Pro, \S/);
  await expect(seats.locator("[data-free-place]")).toHaveCount(2);
  const names = app.locator(".devices-tile .devices-open");
  await expect(names).toHaveText(["iPhone 15 Pro", "MacBook Air", "Android Phone", /\S{4,}/]);
  // The whole tile opens the device, from the keyboard too.
  const tile = (await app.locator(".devices-tile").nth(1).boundingBox())!;
  await page.mouse.click(tile.x + tile.width / 2, tile.y + 30);
  const window = app.locator(".webapp-device-window");
  await expect(window).toContainText("MacBook Air");
  await expect(window).toContainText("HWID");
  await page.keyboard.press("Escape");
  await expect(window).toHaveCount(0);
  await seats.getByRole("button").first().focus();
  await page.keyboard.press("Enter");
  await expect(window).toContainText("iPhone 15 Pro");
});

test("the close-up shows the chosen device and, with no place left, the unused one", async ({
  page,
}) => {
  await openPreview(page, COMPUTER);
  const blocks = draft({ variant: "line" }, { variant: "focus" });
  let app = await drawDraft(page, blocks, { screen: "devices" });
  const name = app.locator(".devices-focus-text h2");
  await expect(name).toHaveText("iPhone 15 Pro");
  await app.locator(".devices-reel-item", { hasText: "MacBook Air" }).click();
  await expect(name).toHaveText("MacBook Air");
  await expect(app.locator('.devices-reel-item[aria-pressed="true"]')).toHaveCount(1);
  await expect(app.locator(".devices-focus-idle")).toHaveCount(0);
  await openPreview(page, COMPUTER);
  app = await drawDraft(page, blocks, { screen: "devices", customer: "devices_reached" });
  await expect(name).toHaveText("Android Phone");
  await expect(app.locator(".devices-focus-idle")).toHaveText(/\S/);
  await app.locator('.devices-focus-main [data-webapp-action="open-device-disconnect"]').click();
  await expect(app.locator(".dialog")).toContainText("Android Phone");
});
