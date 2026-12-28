import { expect, test, type FrameLocator, type Page } from "@playwright/test";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import { BLOCK_WIDTHS } from "../src/lib/theme/composition";
import { HOME_REGISTRY } from "../src/lib/theme/homeComposition";
import { SCREEN_REGISTRIES } from "../src/lib/theme/screensComposition";
import { DEFAULT_DARK_THEME } from "../src/lib/webapp/previewMock/themes";
import { still } from "./theme-cabinet-preview";

// The width of a block on a phone (`phone_width`, lib/theme/phoneWidths.ts): every block the
// editor offers half of a phone for reads in it, in every view; two halves join and share
// their row; a computer keeps its own rows. Drawn through the editor's preview channel.

const HOST = "/demo/runtime/phone-width-host.html";
type Block = { type: string; [setting: string]: unknown };

async function open(page: Page, address: string, width: number, height = 900) {
  await page.setViewportSize({ width, height });
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0">
<iframe src="/demo/runtime/${address}preview=builder" style="border:0;width:${width}px;height:${height}px;display:block"></iframe>
<script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto(HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
}

/** The draft of a theme, without a reload: as the editor sends every change. */
async function draw(
  page: Page,
  key: string,
  blocks: readonly Block[],
  { style = {}, customer = "" } = {}
): Promise<FrameLocator> {
  const cabinet = { [key]: { blocks } };
  const builder = {
    schema_version: 1,
    theme_api: 2,
    based_on: "dark",
    style,
    screens: { cabinet },
  };
  const entry = builderThemeEntry("half", builder as never, DEFAULT_DARK_THEME);
  await page.evaluate(
    (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
    {
      type: "minishop:builder-preview",
      key: "half",
      catalog: { default_theme: "half", themes: [DEFAULT_DARK_THEME, entry] },
      css: "",
      variant: "dark",
      screen: key === "bonuses" ? "invite" : key,
      customer,
      // The groups of «Settings» the demo's shop has nothing for, as the editor shows them.
      examples: key === "settings",
    }
  );
  return page.frameLocator("iframe");
}

const cellOf = (app: FrameLocator, type: string) =>
  app.locator(`:is(.home-cell, .screen-cell)[data-block="${type}"]`);
const box = async (app: FrameLocator, type: string) => (await cellOf(app, type).boundingBox())!;

/** Words broken by letters, words cut or past the edge of the cell. */
function unread(node: HTMLElement | SVGElement): string[] {
  const cell = node.getBoundingClientRect();
  const found = new Set<string>();
  const texts = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const element = text.parentElement!;
    // An address has no place to break at.
    if (text.textContent!.includes("@")) continue;
    if (!element.checkVisibility() || parseFloat(getComputedStyle(element).fontSize) === 0)
      continue;
    // What is there for a screen reader alone is a box of one pixel.
    if (element.closest(".sr-only")) continue;
    if (element.closest('[data-variant="line"] .promo-heading')) continue;
    const style = getComputedStyle(element);
    if (style.textOverflow === "ellipsis" && element.scrollWidth > element.clientWidth + 1)
      found.add(`cut: ${element.textContent}`);
    for (const word of text.textContent!.matchAll(/[^\s\-–—/@._]+/g)) {
      const range = document.createRange();
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      const lines = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
      if (new Set(lines.map((rect) => Math.round(rect.top))).size > 1)
        found.add(`broken: ${word[0]}`);
      if (lines.some((rect) => rect.right > cell.right + 1 || rect.left < cell.left - 1))
        found.add(`outside: ${word[0]}`);
    }
  }
  return [...found];
}

/** The demo data each screen shows its blocks with; a block the data has none of is skipped. */
const DATA: Record<string, string[]> = {
  home: [
    "app/?mock=theme-home&",
    "app/?mock=trial&",
    "app/?mock=server-status&",
    "app/?mock=notifications&",
  ],
  devices: ["devices?mock=devices&"],
  bonuses: ["app/?"],
  settings: ["app/?mock=user-balance&"],
  support: ["app/?"],
};
const REGISTRIES = { home: HOME_REGISTRY, ...SCREEN_REGISTRIES };

for (const width of [390, 320])
  for (const [screen, registry] of Object.entries(REGISTRIES))
    test(`${screen} at ${width}: a block offered half a phone reads in it`, async ({ page }) => {
      test.setTimeout(180_000);
      const offered = registry.blocks.filter(
        (type) => !(registry.wideOnPhone as readonly string[]).includes(type)
      );
      const drawn = new Set<string>();
      for (const address of DATA[screen]) {
        await open(page, address, width, 1600);
        for (const type of offered) {
          const views = (registry.variants as Record<string, readonly string[]>)[type] || [""];
          // The last day has the longest line of the subscription.
          const states = type === "subscription" ? ["", "expiring", "inactive"] : [""];
          for (const variant of views)
            for (const customer of states) {
              const own = { type, ...(variant ? { variant } : {}), phone_width: 3 };
              const app = await draw(page, screen, [own], { customer });
              const cell = cellOf(app, type);
              await expect(cell).toHaveAttribute("data-phone-width", "3");
              await page.waitForTimeout(250);
              if (!(await cell.isVisible())) continue;
              drawn.add(type);
              const name = `${type} ${variant} ${customer}`;
              await expect.poll(() => cell.evaluate(unread), { message: name }).toEqual([]);
            }
        }
      }
      expect(offered.filter((type) => !drawn.has(type))).toEqual([]);
    });

test("halves on a phone: beside each other, alone, before a whole one, moved", async ({ page }) => {
  await open(page, "app/?mock=theme-home&", 390);
  const half = { phone_width: 3 };
  let app = await draw(page, "home", [
    { type: "subscription", ...half },
    { type: "traffic", ...half },
    { type: "banners" },
    { type: "premium_traffic", ...half },
  ]);
  await expect(cellOf(app, "traffic").locator('[data-part="home.traffic"]')).toBeVisible();
  await expect(cellOf(app, "banners")).toBeVisible();
  // The boxes are measured one after another: on a screen that has settled.
  await app.locator("body").evaluate(still);
  const row = (await app.locator(".home-bottom").boundingBox())!;
  const [left, right] = [await box(app, "subscription"), await box(app, "traffic")];
  expect(Math.abs(left.y - right.y)).toBeLessThan(1);
  expect(Math.abs(left.width - right.width)).toBeLessThan(1);
  expect(right.x + right.width).toBeCloseTo(row.x + row.width, 0);
  expect((await box(app, "banners")).width).toBeCloseTo(row.width, 0);
  // Alone in its row it stays at its left half.
  const alone = await box(app, "premium_traffic");
  expect(alone.width / row.width).toBeCloseTo(0.5, 1);
  expect(alone.x).toBeCloseTo(row.x, 0);
  // Moved under the first two: the whole block no longer stands between.
  app = await draw(page, "home", [
    { type: "traffic", ...half },
    { type: "premium_traffic", ...half },
    { type: "subscription", ...half, hidden: false },
    { type: "banners" },
  ]);
  await expect
    .poll(async () => (await box(app, "premium_traffic")).y - (await box(app, "traffic")).y)
    .toBeLessThan(1);
});

test("without a gap a pair on a phone is one surface, and again after a change of width", async ({
  page,
}) => {
  await open(page, "app/?mock=theme-home&", 390);
  const style = { spacing: { gap: 0 } };
  const sides = (app: FrameLocator, type: string) =>
    cellOf(app, type).evaluate((cell) => {
      const surface = cell.querySelector("[data-join]");
      return (surface?.getAttribute("data-join") ?? "").split(" ").sort().join(" ");
    });
  const pair = (width: number) => [
    { type: "subscription" },
    { type: "traffic", variant: "num", width: 3, phone_width: width },
    // Not named, it would stand under the traffic, between the two.
    { type: "premium_traffic", hidden: true },
    { type: "balance", width: 3, phone_width: width },
    { type: "server_status" },
  ];
  const app = await draw(page, "home", pair(3), { style });
  await expect.poll(() => sides(app, "traffic")).toBe("bottom right top");
  await expect.poll(() => sides(app, "balance")).toBe("bottom left top");
  const [a, b] = [await box(app, "traffic"), await box(app, "balance")];
  expect(Math.abs(a.height - b.height)).toBeLessThan(1);
  await draw(page, "home", pair(6), { style });
  await expect.poll(() => sides(app, "traffic")).toBe("bottom top");
  await expect.poll(() => sides(app, "balance")).toBe("bottom top");
  await draw(page, "home", pair(3), { style });
  await expect.poll(() => sides(app, "balance")).toBe("bottom left top");
});

test("a third of the home's column on a computer reads too", async ({ page }) => {
  for (const address of DATA.home) {
    await open(page, address, 1440);
    for (const type of ["banners", "trial", "server_status"]) {
      const app = await draw(page, "home", [{ type, width: 2 }]);
      await expect(cellOf(app, type)).toHaveAttribute("data-width", "2");
      await page.waitForTimeout(250);
      if (!(await cellOf(app, type).isVisible())) continue;
      await expect
        .poll(() => cellOf(app, type).evaluate(unread), { message: `${address} ${type}` })
        .toEqual([]);
    }
  }
});

for (const size of [1024, 1440])
  test(`a computer of ${size} keeps its own rows`, async ({ page }) => {
    await open(page, "devices?mock=devices&", size);
    const share = async (app: FrameLocator, type: string) => {
      const row = (await app.locator(".screen-grid").boundingBox())!;
      return Math.round(((await box(app, type)).width / row.width) * 6);
    };
    for (const width of BLOCK_WIDTHS) {
      const app = await draw(page, "devices", [
        { type: "summary", width, phone_width: 3 },
        { type: "list" },
      ]);
      await expect(cellOf(app, "summary").locator('[data-part="devices.summary"]')).toBeVisible();
      // Under 1280 px a third of a computer's row is a column of letters: it takes half.
      const drawn = width === 2 && size < 1280 ? 3 : width;
      await expect.poll(() => share(app, "summary"), { message: `${width}` }).toBe(drawn);
    }
    // The button for more places leaves the card only where the theme gave it a half: a phone.
    const blocks = [
      { type: "summary", phone_width: 3 },
      { type: "topup", phone_width: 3 },
    ];
    await draw(page, "devices", blocks);
    const inCard = '[data-part="devices.summary"] [data-webapp-action="open-device-topup"]';
    await expect(page.frameLocator("iframe").locator(inCard)).toBeVisible();
    await open(page, "devices?mock=devices&", 390);
    const app = await draw(page, "devices", blocks);
    await expect(cellOf(app, "topup")).toBeVisible();
    await expect(app.locator(inCard)).toHaveCount(0);
  });
