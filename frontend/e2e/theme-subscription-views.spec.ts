import { expect, test, type Locator, type Page } from "@playwright/test";
import sharp from "sharp";
import { HOME_SUBSCRIPTION_VARIANTS } from "../src/lib/theme/homeComposition";
import { emptyFloor } from "./empty-floor";
import { drawDraft, openPreview, still, textContrast, type Draft } from "./theme-cabinet-preview";

// The views of the subscription a theme chooses (webapp/home/views): in every state of the
// customer, in every width of the block. The words stay whole and clear of the edge, nothing
// lies over anything, the figure keeps to its own card, and the one action is the state's.

const VIEWS = HOME_SUBSCRIPTION_VARIANTS.filter((view) => view !== "card");
const SMALL = { width: 320, height: 900 };
const PHONE = { width: 390, height: 900 };
const COMPUTER = { width: 1280, height: 900 };

type Block = { type: string; [setting: string]: unknown };
const NEIGHBOURS: Block[] = ["traffic", "premium_traffic", "devices", "balance"].map((type) => ({
  type,
  width: 3,
  phone_width: 3,
}));
const home = (blocks: Block[], extra: object = {}): Draft => ({
  screens: { cabinet: { home: { blocks, ...extra } } },
});
/** The subscription alone, so that it says everything itself. */
const alone = (variant: string, settings: object = {}): Block[] => [
  { type: "subscription", variant, ...settings },
  ...NEIGHBOURS.map((block) => ({ ...block, hidden: true })),
];
const cardOf = (app: { locator: (selector: string) => Locator }) => app.locator(".home-sub-card");

/** What takes a place on the card besides its words, and the figure that may stand over them. */
const HOME_PARTS = {
  things:
    ".btn, [role=switch], [data-part=progress], .home-rings, .home-dial, .home-ticks, " +
    ".home-figure-object, .home-print-picture, .home-ticket-stub, .home-sub-renew, svg",
  figure: ".home-figure-object",
  words: ".home-figure-words",
};

/** What is wrong with the card: words broken, cut, too near the edge, things over things. */
function faults(card: HTMLElement | SVGElement): string[] {
  const found = new Set<string>();
  const edge = card.getBoundingClientRect();
  type Item = { name: string; box: DOMRect; node: Element };
  const items: Item[] = [];
  const texts = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const parent = text.parentElement!;
    const words = text.textContent!.trim();
    if (!words || !parent.checkVisibility({ visibilityProperty: true })) continue;
    // A word too long for any size ends with an ellipsis: that is no fault.
    if (parent.closest(".is-cut")) continue;
    // The name of an icon button is for a screen reader alone.
    if (parent.getBoundingClientRect().width < 2) continue;
    for (const word of text.textContent!.matchAll(/[^\s\-–—/]+/g)) {
      const range = document.createRange();
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      const lines = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
      if (new Set(lines.map((rect) => Math.round(rect.top / 4))).size > 1)
        found.add(`broken: ${word[0]}`);
      for (const line of lines)
        if (line.left < edge.left + 10 || line.right > edge.right - 10)
          found.add(`near the edge: ${word[0]}`);
    }
    const range = document.createRange();
    range.selectNodeContents(text);
    const box = range.getBoundingClientRect();
    // The box of a line is higher than its letters.
    const trim = Math.min(box.height * 0.16, 14);
    items.push({
      name: words,
      node: parent,
      box: new DOMRect(box.x, box.y + trim, box.width, Math.max(1, box.height - 2 * trim)),
    });
    if (box.bottom - trim > edge.bottom - 8) found.add(`under the edge: ${words}`);
  }
  for (const node of card.querySelectorAll(
    ".btn, [role=switch], [data-part=progress], .home-rings, .home-dial"
  ))
    if (node.checkVisibility()) {
      const box = node.getBoundingClientRect();
      items.push({ name: node.className.toString().split(" ")[0], node, box });
      if (
        box.left < edge.left + 9.5 ||
        box.right > edge.right - 9.5 ||
        box.bottom > edge.bottom - 9.5
      )
        found.add(`near the edge: ${node.className}`);
    }
  const figure = card.querySelector(".home-figure-object");
  if (figure) {
    // The object is round or a star: the corners of its box are clear.
    const { x, y, width, height } = figure.getBoundingClientRect();
    const inner = new DOMRect(x + width * 0.14, y + height * 0.14, width * 0.72, height * 0.72);
    items.push({ name: "figure", node: figure, box: inner });
  }
  for (const [index, a] of items.entries())
    for (const b of items.slice(index + 1)) {
      if (a.node.contains(b.node) || b.node.contains(a.node)) continue;
      const wide = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
      const high = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
      if (wide > 1.5 && high > 1.5) found.add(`over: ${a.name} / ${b.name}`);
    }
  return [...found];
}

/**
 * Groups of a different sense nearer than they should be: the tariff with its end, what it
 * gives, the bars, the action, auto-renewal. Inside a group things stand twice as near.
 */
function groups(card: HTMLElement | SVGElement): string[] {
  const near: string[] = [];
  const end = card.querySelector(".home-end");
  const name = end?.parentElement!.querySelector(".home-name");
  if (end && name) {
    const gap = end.getBoundingClientRect().top - name.getBoundingClientRect().bottom;
    if (gap < 3 || gap > 8) near.push(`the end is ${gap} from the tariff`);
  }
  const boxes = [
    ...card.querySelectorAll(
      ".home-name, .home-end, .home-scale-head > div, .fact-list:not(.home-end), .home-act, " +
        ".home-meter, .home-all-money, .home-sub-renew"
    ),
  ]
    .filter((node) => node.checkVisibility())
    .map((node) => ({ node, box: node.getBoundingClientRect() }));
  for (const [index, a] of boxes.entries())
    for (const b of boxes.slice(index + 1)) {
      const same = ".home-name, .home-end";
      if (a.node.contains(b.node) || (a.node.matches(same) && b.node.matches(same))) continue;
      const beside = a.box.left >= b.box.right || b.box.left >= a.box.right;
      const gap = Math.max(b.box.top - a.box.bottom, a.box.top - b.box.bottom);
      // Auto-renewal has a line over it.
      const least = [a, b].some(({ node }) => node.matches(".home-sub-renew")) ? 11 : 13;
      if (!beside && gap < least)
        near.push(`${a.node.className} / ${b.node.className}: ${Math.round(gap)}`);
    }
  return near;
}

/** The states the preview's switch gives, with the action each asks for. */
const STATES: [customer: string, action: string][] = [
  ["", "change"],
  ["expiring", "renew"],
  ["inactive", "renew"],
  ["trial", "choose"],
  ["depleted", "topup"],
];
/** The states with data of their own. */
const DATA: [mock: string, action: string][] = [
  ["theme-long", "change"],
  ["theme-endless", "change"],
  ["theme-none", "choose"],
];
const WIDTHS: [typeof PHONE, object[]][] = [
  [SMALL, [{}, { phone_width: 3 }]],
  [PHONE, [{}, { phone_width: 3 }]],
  [COMPUTER, [{}, { width: 4 }, { width: 3 }, { width: 2 }]],
];

for (const view of VIEWS)
  for (const [size, widths] of WIDTHS)
    test(`«${view}» at ${size.width}: whole words, clear edges and the action of the state`, async ({
      page,
    }) => {
      test.setTimeout(240_000);
      const look = async (customer: string, action: string, name: string) => {
        for (const settings of widths) {
          const app = await drawDraft(page, home(alone(view, settings)), { customer });
          const card = cardOf(app);
          await expect(card.locator(".home-sub-view > *").first()).toBeVisible();
          const button = card.locator("[data-home-action]");
          await expect(button, name).toHaveCount(1);
          await expect(button, name).toHaveAttribute("data-home-action", action);
          // When it is time to act the card has the main button and the group stays calm.
          const acts = action !== "change";
          await expect(app.locator(".home-bottom .btn-primary"), name).toHaveCount(1);
          await expect(button).toHaveClass(acts ? /btn-primary/ : /btn-secondary/);
          await expect
            .poll(() => card.evaluate(faults), {
              message: `${name} ${JSON.stringify(settings)}`,
            })
            .toEqual([]);
        }
      };
      await openPreview(page, size);
      for (const [customer, action] of STATES) await look(customer, action, customer || "active");
      for (const [mock, action] of DATA) {
        await openPreview(page, size, `app/?mock=${mock}&`);
        await look("", action, mock);
      }
    });

/** The highest empty floor a card may have: a row of a button's height and the gaps around it, and
    a step of the measure: beside others a card is as tall as the font makes them. */
const FLOOR = 76;
/** In the bottom corner: a line of words with nothing beside it is higher. */
const FOOT = 44;
/** Beside a ring or a figure, and in a narrow card, things stand in the middle of a height. */
const TALL = ["ring", "stage"];
for (const view of VIEWS)
  test(`«${view}» has no empty floor, whatever is left in the card`, async ({ page }) => {
    test.setTimeout(300_000);
    const wide = NEIGHBOURS.map((block) => ({ ...block, width: 6, phone_width: 6 }));
    const near = (hidden: string[]) => (settings: object) => [
      { type: "subscription", variant: view, ...settings },
      ...wide.map((block) => ({ ...block, hidden: hidden.includes(block.type) })),
    ];
    const around: [string, (settings: object) => Block[]][] = [
      ["alone", (settings) => alone(view, settings)],
      ["with neighbours", near([])],
      ["with the traffic beside", near(["devices", "balance"])],
    ];
    for (const [size, widths] of WIDTHS.slice(1)) {
      await openPreview(page, size);
      for (const [name, blocks] of around)
        for (const settings of widths)
          for (const [customer] of STATES)
            for (const auto_renew of ["auto", "hidden"]) {
              const show = { subscription: { show: { auto_renew } } };
              const app = await drawDraft(page, home(blocks(settings), show), { customer });
              const card = cardOf(app);
              await expect(card.locator(".home-sub-view > *").first()).toBeVisible();
              await app.locator("body").evaluate(still);
              const where = [size.width, name, JSON.stringify(settings), customer, auto_renew];
              const { floor, foot, width } = await card.evaluate(emptyFloor, HOME_PARTS);
              expect.soft(floor, where.join(" ")).toBeLessThanOrEqual(FLOOR);
              expect
                .soft(foot, `${where.join(" ")} foot`)
                .toBeLessThanOrEqual(TALL.includes(view) || width < 300 ? FLOOR : FOOT);
            }
    }
  });

test("the term, the traffic and the devices stand apart, each with its icon", async ({ page }) => {
  test.setTimeout(180_000);
  for (const [size, widths] of WIDTHS) {
    await openPreview(page, size);
    for (const base of [{}, { based_on: "windows95" }, { based_on: "ascii" }] as Draft[])
      for (const view of VIEWS.filter((name) => name !== "line"))
        for (const settings of widths) {
          const app = await drawDraft(page, { ...base, ...home(alone(view, settings)) });
          const card = cardOf(app);
          const facts = card.locator(".fact-list > li");
          const name = `${size.width} ${JSON.stringify(base)} ${view} ${JSON.stringify(settings)}`;
          await expect(facts.last(), name).toHaveText(/^\s*5\s+устройств$/);
          const { icons, gap } = await facts.evaluateAll((nodes) => {
            const boxes = nodes.map((node) => node.getBoundingClientRect());
            let least = Infinity;
            for (const [index, a] of boxes.entries())
              for (const b of boxes.slice(index + 1))
                least = Math.min(
                  least,
                  Math.max(b.top - a.bottom, a.top - b.bottom, (b.left - a.right) / 2)
                );
            return {
              icons: nodes.map((node) => node.querySelector("svg")!.innerHTML),
              gap: least,
            };
          });
          expect(new Set(icons).size, name).toBe(icons.length);
          // Lines of one paragraph stand closer than this.
          if (icons.length > 1) expect(gap, name).toBeGreaterThanOrEqual(7);
          expect(await card.evaluate(groups), name).toEqual([]);
        }
  }
});

/**
 * The unit of the large number («11 years») as `value` and `word`: how far it is from its
 * number and from the name of the tariff; null for a view that says the term in a sentence.
 */
async function unit(card: HTMLElement | SVGElement, [value, word]: readonly [string, string]) {
  const term = card.querySelector<HTMLElement>(
    "[class$='-term']:has(> b), [class*='-term ']:has(> b), .home-large-figure"
  );
  const [number, span] = [term?.querySelector("b"), term?.querySelector("span")];
  if (!term || !number || !span) return null;
  term
    .closest<HTMLElement>("[style*='--letters']")
    ?.style.setProperty("--letters", String(value.length));
  for (const [node, text] of [
    [number, value],
    [span, word],
  ] as const)
    [...node.childNodes].find(
      (child) => child.nodeType === 3 && child.textContent!.trim()
    )!.textContent = text;
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const box = (node: Element) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return range.getBoundingClientRect();
  };
  const apart = (a: DOMRect, b: DOMRect) =>
    Math.hypot(
      Math.max(0, a.left - b.right, b.left - a.right),
      Math.max(0, a.top - b.bottom, b.top - a.bottom)
    );
  const own = box(span);
  return {
    number: apart(own, box(number)),
    name: apart(own, box(card.querySelector(".home-name")!)),
  };
}

test("the unit of the large number is the number's, not the tariff's", async ({ page }) => {
  test.setTimeout(300_000);
  const samples = [
    ["11", "лет"],
    ["5", "минут"],
    ["365", "дней"],
    ["10,5", "лет"],
    ["45", "minutes"],
  ] as const;
  for (const [size, widths] of WIDTHS) {
    await openPreview(page, size);
    for (const base of [{}, { based_on: "windows95" }, { based_on: "ascii" }] as Draft[])
      for (const view of VIEWS.filter((name) => !["poster", "scale"].includes(name)))
        for (const settings of widths)
          for (const customer of ["", "expiring"])
            for (const blocks of [
              alone(view, settings),
              [{ type: "subscription", variant: view, ...settings }, { type: "traffic" }],
            ]) {
              const app = await drawDraft(page, { ...base, ...home(blocks) }, { customer });
              const card = cardOf(app);
              await expect(card.locator(".home-sub-view > *").first()).toBeVisible();
              for (const sample of customer ? samples.slice(1, 3) : samples) {
                const found = await card.evaluate(unit, sample);
                const name = `${size.width} ${JSON.stringify([base, settings])} ${view} ${customer} ${sample.join(" ")}`;
                expect(found, name).not.toBeNull();
                expect.soft(found!.number, name).toBeLessThan(12);
                expect.soft(found!.name, name).toBeGreaterThan(found!.number + 4);
                expect.soft(await card.evaluate(faults), name).toEqual([]);
              }
            }
  }
});

test("the devices the cabinet knows of are «3 of 5», as large as the other facts", async ({
  page,
}) => {
  await openPreview(page, PHONE);
  // The block of the devices asks for them; hidden after that, it leaves them known.
  const known = await drawDraft(page, home([{ type: "subscription" }, { type: "devices" }]));
  await expect(known.locator('[data-part="home.devices"]')).toContainText("3");
  for (const view of ["compact", "plate", "ring"]) {
    const app = await drawDraft(page, home(alone(view)));
    const fact = app.locator(".home-given > li").last();
    await expect(fact, view).toHaveText(/3 из 5$/);
    await app.locator("body").evaluate(still);
    expect(
      await fact.evaluate((node) => {
        const own = getComputedStyle(node.querySelector("span:not(.sr-only)")!).fontSize;
        return own === getComputedStyle(node.parentElement!).fontSize;
      }),
      view
    ).toBe(true);
  }
});

test("what a block beside it says, the view does not, unless the owner asks", async ({ page }) => {
  await openPreview(page, PHONE);
  for (const view of VIEWS) {
    const blocks = [{ type: "subscription", variant: view, phone_width: 3 }, ...NEIGHBOURS];
    const app = await drawDraft(page, home(blocks));
    const card = cardOf(app);
    await expect(app.locator('[data-part="home.traffic"]'), view).toBeVisible();
    await expect(card, view).toBeVisible();
    await expect(card, view).not.toContainText(/ГБ|устройств/);
    // The block beside it is there, so half of the row is half.
    const [cell, row] = [app.locator('[data-block="subscription"]'), app.locator(".home-bottom")];
    await expect
      .poll(async () => (await cell.boundingBox())!.width / (await row.boundingBox())!.width, view)
      .toBeLessThan(0.51);
    const asked = await drawDraft(
      page,
      home(blocks, { subscription: { show: { regular_traffic: "visible" } } })
    );
    await expect(cardOf(asked), view).toContainText("ГБ");
  }
});

test("the figure never lies on another block, whatever stands over the card", async ({ page }) => {
  await openPreview(page, PHONE);
  const stage = { type: "subscription", variant: "stage" };
  const layouts: [string, Block[], object][] = [
    ["first", [stage, ...NEIGHBOURS], {}],
    ["under a wide block", [{ type: "actions" }, stage, ...NEIGHBOURS], {}],
    ["half a row", [...NEIGHBOURS.slice(0, 2), { ...stage, phone_width: 3 }, NEIGHBOURS[2]], {}],
    ["a small gap", [NEIGHBOURS[0], NEIGHBOURS[1], stage], { spacing: { gap: 2 } }],
    ["joined", [NEIGHBOURS[0], NEIGHBOURS[1], stage], { spacing: { gap: 0 } }],
  ];
  for (const [name, blocks, extra] of layouts) {
    const app = await drawDraft(page, home(blocks, extra));
    await expect(app.locator(".home-figure-object img")).toBeVisible();
    await app.locator("body").evaluate(still);
    const touched = await app.locator(".home-bottom").evaluate((bottom) => {
      const {
        left,
        right,
        top,
        bottom: end,
      } = bottom.querySelector(".home-figure-object")!.getBoundingClientRect();
      const own = bottom.querySelector('[data-block="subscription"]')!;
      return [...bottom.querySelectorAll(".home-cell > *")]
        .filter((node) => !own.contains(node) && node.checkVisibility())
        .filter((node) => {
          const box = node.getBoundingClientRect();
          return box.left < right && box.right > left && box.top < end && box.bottom > top;
        })
        .map((node) => node.className);
    });
    expect(touched, name).toEqual([]);
  }
});

test("the ticket is cut along its notches: the page shows through", async ({ page }) => {
  await openPreview(page, PHONE);
  const blocks = alone("ticket", { outline: { color: "#ff8800", width: 3, halo: 3 } });
  for (const style of [{}, { material: { kind: "glass" } }, { shape: { radius: { card: 24 } } }]) {
    const app = await drawDraft(page, { ...home(blocks), style });
    const card = cardOf(app);
    await expect
      .poll(() => card.evaluate((node) => getComputedStyle(node).clipPath))
      .toMatch(/^path/);
    // The point in the middle of a notch is not of the card any more; one beside it is.
    const [cut, whole] = await card.evaluate((node) => {
      const box = node.getBoundingClientRect();
      const stub = node.querySelector(".home-ticket-stub")!.getBoundingClientRect();
      const at = (x: number) => node.contains(document.elementFromPoint(x, box.top + 3));
      return [!at(stub.left), at(stub.left - 30)];
    });
    expect([cut, whole]).toEqual([true, true]);
  }
  const plain = await drawDraft(page, { based_on: "windows95", ...home(blocks) });
  await expect(cardOf(plain).locator(".home-ticket-stub")).toBeVisible();
  await expect
    .poll(() => cardOf(plain).evaluate((node) => getComputedStyle(node).clipPath))
    .toBe("none");
});

test("the compact view of a shop that arranges nothing is the core's own", async ({ page }) => {
  await openPreview(page, PHONE, "app/?mock=auto-renew-compact&");
  const app = page.frameLocator("iframe");
  await expect(app.locator(".home-compact-summary")).toBeVisible();
  await expect(app.locator(".home-sub-card")).toHaveCount(0);
});

test("the words of every view read on its card in both schemes and on glass", async ({ page }) => {
  test.setTimeout(240_000);
  await openPreview(page, PHONE);
  const bases: Draft[] = [
    {},
    { style: { shape: { radius: { card: 4 } }, type: { ui: "unbounded" } } },
    { based_on: "windows95" },
    { based_on: "ascii" },
  ];
  for (const base of bases)
    for (const variant of ["dark", "light"])
      for (const view of VIEWS.filter((name) => !["stage", "poster"].includes(name)))
        for (const customer of ["", "expiring", "depleted"]) {
          const app = await drawDraft(
            page,
            { ...base, ...home(alone(view)) },
            { variant, customer }
          );
          const card = cardOf(app);
          await expect(card.locator(".home-sub-view > *").first()).toBeVisible();
          for (const text of await card
            .locator(":is(b, strong, span, li):not(.btn *):visible")
            .all()) {
            if (
              !(await text.evaluate((node) =>
                [...node.childNodes].some((it) => it.nodeType === 3 && it.textContent!.trim())
              ))
            )
              continue;
            const name = `${JSON.stringify(base)} ${variant} ${view} ${customer}: ${await text.textContent()}`;
            expect.soft(await text.evaluate(textContrast), name).toBeGreaterThan(4.5);
          }
        }
});

/** The least contrast of the words of a card to what is really under them, by its pixels. */
async function pixelContrast(page: Page, card: Locator): Promise<[string, number][]> {
  const words = await card.evaluate((node) => {
    const canvas = document.createElement("canvas").getContext("2d")!;
    const edge = node.getBoundingClientRect();
    return [...node.querySelectorAll<HTMLElement>("b, strong, span, li")]
      .filter((it) => it.checkVisibility() && !it.closest(".btn"))
      .filter((it) =>
        [...it.childNodes].some((text) => text.nodeType === 3 && text.textContent!.trim())
      )
      .map((it) => {
        canvas.fillStyle = getComputedStyle(it).color;
        canvas.fillRect(0, 0, 1, 1);
        const box = it.getBoundingClientRect();
        const ink = [...canvas.getImageData(0, 0, 1, 1).data].slice(0, 3);
        return {
          name: it.textContent!.trim(),
          ink,
          box: [box.left - edge.left, box.top - edge.top, box.width, box.height],
        };
      })
      .filter(({ box }) => box[2] > 2);
  });
  const style = await card.evaluateHandle((node) => {
    const sheet = document.createElement("style");
    sheet.textContent = ".home-sub-view * { color: transparent !important; }";
    node.append(sheet);
    return sheet;
  });
  const { data, info } = await sharp(await card.screenshot())
    .removeAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });
  await style.evaluate((sheet) => (sheet as HTMLElement).remove());
  const light = (rgb: readonly number[]) => {
    const [r, g, b] = rgb.map((value) => {
      const share = value / 255;
      return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  return words.map(({ name, ink, box: [left, top, width, height] }) => {
    const all: number[] = [];
    for (let y = Math.max(0, Math.round(top)); y < Math.min(info.height, top + height); y += 2)
      for (let x = Math.max(0, Math.round(left)); x < Math.min(info.width, left + width); x += 2) {
        const at = (y * info.width + x) * 3;
        const [a, b] = [light(ink), light([data[at], data[at + 1], data[at + 2]])];
        all.push((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05));
      }
    all.sort((a, b) => a - b);
    // The grain of a picture is not the ground: the worst twentieth is left out.
    return [name, all[Math.floor(all.length * 0.05)] ?? 21];
  });
}

test("the words read on the light of the figure, on a picture and on glass", async ({ page }) => {
  test.setTimeout(240_000);
  await openPreview(page, PHONE);
  const glass = {
    material: { kind: "glass" },
    background: { kind: "shapes", params: { design: "spheres" } },
  };
  const looks: [string, Draft][] = [
    ...["stage", "poster"].map((view): [string, Draft] => [view, home(alone(view))]),
    ...VIEWS.map((view): [string, Draft] => [
      `${view} on glass`,
      { style: glass, ...home(alone(view)) },
    ]),
  ];
  for (const variant of ["dark", "light"])
    for (const [name, draft] of looks)
      for (const customer of ["", "expiring", "depleted"]) {
        const app = await drawDraft(page, draft, { variant, customer });
        const card = cardOf(app);
        await expect(card.locator(".home-sub-view > *").first()).toBeVisible();
        await app.locator("body").evaluate(still);
        for (const [word, contrast] of await pixelContrast(page, card))
          expect.soft(contrast, `${variant} ${name} ${customer}: ${word}`).toBeGreaterThan(4.5);
      }
});

test("the button of the ticket's stub is as wide as the stub", async ({ page }) => {
  for (const [size, settings] of [
    [PHONE, {}],
    [{ width: 1280, height: 900 }, {}],
    [{ width: 1280, height: 900 }, { width: 2 }],
  ] as const) {
    await openPreview(page, size);
    const app = await drawDraft(page, home(alone("ticket", settings)), { customer: "expiring" });
    const stub = app.locator(".home-ticket-stub");
    await expect(stub.locator(".is-main")).toBeVisible();
    const sides = await stub.evaluate((node) => {
      const [box, button] = [node, node.querySelector(".is-main")!].map((it) =>
        it.getBoundingClientRect()
      );
      return [button.left - box.left, box.right - button.right];
    });
    expect(Math.abs(sides[0] - sides[1]), JSON.stringify(size)).toBeLessThanOrEqual(3);
    expect(Math.max(...sides)).toBeLessThan(20);
  }
});

test("a wide font of the theme keeps the words whole", async ({ page }) => {
  test.setTimeout(240_000);
  for (const [size, widths] of WIDTHS.slice(1)) {
    await openPreview(page, size, "app/?mock=theme-long&");
    const style = { type: { ui: "unbounded", display: "unbounded" } };
    for (const view of VIEWS)
      for (const settings of widths)
        for (const customer of ["", "inactive"]) {
          const app = await drawDraft(
            page,
            { style, ...home(alone(view, settings)) },
            { customer }
          );
          const card = cardOf(app);
          await expect
            .poll(() => card.evaluate(faults), {
              message: `${size.width} ${view} ${JSON.stringify(settings)} ${customer}`,
            })
            .toEqual([]);
        }
  }
});
