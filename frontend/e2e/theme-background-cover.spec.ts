import { test, expect, type Page } from "@playwright/test";
import sharp from "sharp";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import {
  ASCII_THEME,
  DEFAULT_DARK_THEME,
  WINDOWS_95_THEME,
} from "../src/lib/webapp/previewMock/themes";

// With a background of the theme no wrapper of the cabinet hides it with a colour of its
// own: only the cards and the menu do. On every screen the grid runs on around the cards
// — beside them, between them, behind the logo, over the menu. Where it shows is where a
// picture with the grid differs from one with the plain page; each cell of 8 by 40 px
// outside the cards has some of it. The home screen is walked with every format of the
// menu, the tiles of the sections («No menu») among them — their row is no surface, only
// the tiles are — and with the hero and a point of a plugin.

const HOST = "/demo/runtime/background-cover-host.html";
const SIZES = { phone: { width: 390, height: 844 }, desktop: { width: 1440, height: 900 } };
const SCREENS: [string, string][] = [
  ["home", "app/?mock=theme-home"],
  ["devices", "devices?mock=devices"],
  ["invite", "app/?"],
  ["support", "app/?"],
  ["settings", "app/?"],
];
// The formats of the menu (builder_nav.py) and the blocks of home besides the usual ones.
const PHONE_MENUS: Cabinet[] = [
  ...["bar", "island", "seg"].flatMap((format) =>
    ["bottom", "top"].map((place) => ({ format, place }))
  ),
  ...["sheet", "fab", "launcher"].map((format) => ({ format })),
];
const DESKTOP_MENUS: Cabinet[] = ["column", "topbar", "launcher"].map((format) => ({ format }));
type Cabinet = Record<string, unknown>;
type Case = {
  name: string;
  screen: string;
  address: string;
  cabinet: Cabinet;
  material?: string;
  plugin?: boolean;
};
type Box = { x: number; y: number; width: number; height: number };

function cases(device: "phone" | "desktop"): Case[] {
  const home = "app/?mock=theme-home";
  const menus = (device === "phone" ? PHONE_MENUS : DESKTOP_MENUS).map((menu) => ({
    name: `home, menu ${Object.values(menu).join(" ")}`,
    screen: "home",
    address: home,
    cabinet: { nav: { [device]: menu } },
  }));
  // The material of the surfaces paints the menu: the row of the tiles must not take it.
  const tiles = ["glass", "solid", "tint"].map((material) => ({
    name: `home, menu launcher, material ${material}`,
    screen: "home",
    address: home,
    cabinet: { nav: { [device]: { format: "launcher" } } },
    material,
  }));
  return [
    ...SCREENS.map(([screen, address]) => ({ name: screen, screen, address, cabinet: {} })),
    ...menus,
    ...tiles,
    {
      name: "home, the hero and a plugin's point",
      screen: "home",
      address: home,
      cabinet: { home: { blocks: [{ type: "hero", variant: "glass" }] } },
      plugin: true,
    },
  ];
}

async function open(page: Page, device: keyof typeof SIZES, address: string) {
  const { width, height } = SIZES[device];
  await page.setViewportSize({ width, height });
  const src = `/demo/runtime/${address}${address.endsWith("?") ? "" : "&"}preview=builder`;
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0"><iframe src="${src}" style="border:0;width:${width}px;height:${height}px;display:block"></iframe><script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto(HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
}

async function picture(page: Page, kind: string, item: Case, scheme: string) {
  const builder = {
    schema_version: 1,
    theme_api: 2,
    based_on: "dark",
    style: {
      scheme,
      background: { kind },
      ...(item.material ? { material: { kind: item.material } } : {}),
    },
    screens: { cabinet: item.cabinet },
  };
  const entry = builderThemeEntry("cover", builder as never, DEFAULT_DARK_THEME);
  await page.evaluate(
    (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
    {
      type: "minishop:builder-preview",
      key: "cover",
      catalog: {
        default_theme: "cover",
        themes: [DEFAULT_DARK_THEME, WINDOWS_95_THEME, ASCII_THEME, entry],
      },
      css: "",
      variant: scheme,
      screen: item.screen,
    }
  );
  const app = page.frameLocator("iframe");
  await expect(app.locator(`html[data-look-background="${kind}"]`)).toHaveCount(1);
  if (item.plugin) {
    // A point of a plugin as the core wraps it: the plugin's own block is a card of its.
    await app.locator(".home-layout").evaluate((home) => {
      if (home.querySelector("[data-cover-plugin]")) return;
      const point = home.ownerDocument.createElement("section");
      point.className = "extension-content";
      point.dataset.coverPlugin = "";
      point.innerHTML = '<div class="card" style="height:56px"></div>';
      home.append(point);
    });
  }
  await page.waitForTimeout(600);
  return page.locator("iframe").screenshot({ animations: "disabled" });
}

/** The places outside the cards: beside, between and over them, and over the menu. */
async function places(page: Page): Promise<Box[]> {
  return page.evaluate(() => {
    const doc = document.querySelector("iframe")!.contentDocument!;
    const view = { width: doc.documentElement.clientWidth, height: innerHeight };
    const opaque = (node: Element) => {
      const style = getComputedStyle(node);
      const colour = style.backgroundColor;
      const alpha = colour.startsWith("rgba")
        ? Number(colour.split(",")[3].replace(")", ""))
        : colour.includes("/")
          ? Number(colour.split("/")[1].replace(")", ""))
          : colour === "transparent"
            ? 0
            : 1;
      return alpha > 0.4 || style.backgroundImage.includes("gradient");
    };
    const shell = doc.querySelector(".app-shell")!;
    // What may paint a ground of its own: the cards and the menu, and the controls,
    // marks and bars in them. Anything else that does is probed like the page.
    const ALLOWED = [
      ".card",
      "article",
      // The menu, but not the row of the sections' tiles: only the tiles are surfaces.
      "nav:not(.home-sections)",
      "button",
      "input",
      "textarea",
      ".progress",
      ".settings-group",
      '[data-part="segmented"]',
      '[class*="badge"]',
      '[class*="icon"]',
      '[class*="status"]',
      '[class*="chip"]',
    ].join(", ");
    const covers: DOMRect[] = [];
    for (const node of shell.querySelectorAll("*")) {
      // A picture paints itself: the logo, the hero's figure, an icon are content.
      const content = node.matches("img, svg, video, canvas");
      if (!content && (!opaque(node) || !node.closest(ALLOWED))) continue;
      const rect = node.getBoundingClientRect();
      if (rect.width * rect.height < 400 || rect.bottom < 0 || rect.top > view.height) continue;
      if (
        covers.some(
          (box) =>
            box.left <= rect.left &&
            box.right >= rect.right &&
            box.top <= rect.top &&
            box.bottom >= rect.bottom
        )
      )
        continue;
      covers.push(rect);
    }
    // Words are content too: a big title's strokes may hide a line of the grid.
    const walker = doc.createTreeWalker(shell, NodeFilter.SHOW_TEXT);
    for (let text = walker.nextNode(); text; text = walker.nextNode()) {
      if (!text.textContent?.trim()) continue;
      const range = doc.createRange();
      range.selectNodeContents(text);
      covers.push(...range.getClientRects());
    }
    const free = (box: { x: number; y: number; width: number; height: number }) =>
      !covers.some(
        (rect) =>
          rect.left < box.x + box.width &&
          rect.right > box.x &&
          rect.top < box.y + box.height &&
          rect.bottom > box.y
      );
    // Cells 8 px wide and 40 px high: a line of the grid (24 px apart) crosses each, and
    // the narrow side of a phone's screen holds one.
    const out: { x: number; y: number; width: number; height: number }[] = [];
    for (let x = 0; x + 8 <= view.width; x += 8)
      for (let y = 0; y + 40 <= view.height; y += 40) {
        const box = { x, y, width: 8, height: 40 };
        if (free(box)) out.push(box);
      }
    return out;
  });
}

async function gridIn(withGrid: Buffer, plain: Buffer, boxes: Box[]) {
  const [a, b] = await Promise.all(
    [withGrid, plain].map((image) => sharp(image).raw().toBuffer({ resolveWithObject: true }))
  );
  const { width, channels } = a.info;
  return boxes.map((box) => {
    let count = 0;
    for (let y = box.y; y < box.y + box.height; y += 1)
      for (let x = box.x; x < box.x + box.width; x += 1) {
        const i = (y * width + x) * channels;
        if (Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) > 6)
          count += 1;
      }
    return count;
  });
}

for (const device of ["phone", "desktop"] as const)
  for (const scheme of ["dark", "light"])
    test(`the grid runs on around the cards: ${device} ${scheme}`, async ({ page }) => {
      test.setTimeout(240_000);
      for (const item of cases(device)) {
        await open(page, device, item.address);
        const plain = await picture(page, "plain", item, scheme);
        const withGrid = await picture(page, "grid", item, scheme);
        // What covers the background while it is drawn.
        const boxes = await places(page);
        expect(boxes.length, `${item.name}: places outside the cards`).toBeGreaterThan(4);
        const counts = await gridIn(withGrid, plain, boxes);
        const hidden = boxes.filter((_, index) => counts[index] === 0);
        expect(hidden, `${item.name}: cells where something hides the grid`).toEqual([]);
      }
    });
