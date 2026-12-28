import { expect, type FrameLocator, type Page } from "@playwright/test";
import { builderThemeEntry } from "../src/lib/theme/builderCompile";
import {
  ASCII_THEME,
  DEFAULT_DARK_THEME,
  WINDOWS_95_THEME,
} from "../src/lib/webapp/previewMock/themes";

// The cabinet through the theme editor's preview channel (`?preview=builder`): a draft of a
// theme is drawn without a reload, so one page shows many of them.

const HOST = "/demo/runtime/cabinet-preview-host.html";
const BASES = { dark: DEFAULT_DARK_THEME, windows95: WINDOWS_95_THEME, ascii: ASCII_THEME };

export type Draft = { based_on?: keyof typeof BASES } & Record<string, unknown>;
export type Screen = "home" | "devices" | "invite" | "support" | "settings";

export async function openPreview(
  page: Page,
  size: { width: number; height: number },
  address = "app/?mock=theme-home&"
): Promise<void> {
  await page.setViewportSize(size);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route(`**${HOST}`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0">
<iframe src="/demo/runtime/${address}preview=builder" style="border:0;width:100vw;height:100vh;display:block"></iframe>
<script>window.ready=false;addEventListener("message",(e)=>{if(e.data&&e.data.type==="minishop:builder-preview-ready")window.ready=true;});</script></body></html>`,
    })
  );
  await page.goto(HOST);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { ready: boolean }).ready))
    .toBe(true);
}

export async function drawDraft(
  page: Page,
  draft: Draft,
  { screen = "home", variant = "dark", customer = "" } = {}
): Promise<FrameLocator> {
  const base = BASES[draft.based_on ?? "dark"];
  const builder = { schema_version: 1, theme_api: 2, based_on: "dark", ...draft };
  const entry = builderThemeEntry("draft", builder as never, base);
  await page.evaluate(
    (data) => document.querySelector("iframe")!.contentWindow!.postMessage(data, location.origin),
    {
      type: "minishop:builder-preview",
      key: "draft",
      catalog: { default_theme: "draft", themes: [DEFAULT_DARK_THEME, entry] },
      css: "",
      variant,
      screen,
      customer,
    }
  );
  const app = page.frameLocator("iframe");
  await expect(app.locator(".app-shell")).toBeVisible();
  await expect(app.locator("html[data-look-pending]")).toHaveCount(0);
  return app;
}

/** Comes when nothing on the page moved or changed for a while: its data and fonts are there. */
export async function still(root: HTMLElement | SVGElement): Promise<void> {
  const outline = () =>
    [...root.querySelectorAll("main *")]
      .map((node) => {
        const { left, top, width, height } = node.getBoundingClientRect();
        return [left, top, width, height].map(Math.round).join();
      })
      .join("|") + root.textContent;
  const limit = performance.now() + 5000;
  let [seen, since] = ["", performance.now()];
  while (performance.now() < limit) {
    const now = outline();
    // A font still on its way changes the width of the words when it comes.
    if (now !== seen || document.fonts.status === "loading")
      [seen, since] = [now, performance.now()];
    else if (performance.now() - since > 160) return;
    await new Promise((done) => setTimeout(done, 40));
  }
}

/** The words of the page as they are on it: broken by letters, or past the edge of a card. */
export function brokenWords(root: HTMLElement | SVGElement): string[] {
  const found = new Set<string>();
  const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const element = text.parentElement!;
    // Addresses and codes have no place to break at.
    if (/[@:_]|\.\w/.test(text.textContent!) || !element.checkVisibility()) continue;
    if (element.closest(".sr-only") || element.getBoundingClientRect().width < 2) continue;
    for (const word of text.textContent!.matchAll(/[^\s\-–—/.]+/g)) {
      const range = document.createRange();
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      const lines = [...range.getClientRects()].filter((rect) => rect.width > 0.5);
      if (new Set(lines.map((rect) => Math.round(rect.top / 4))).size > 1) found.add(word[0]);
    }
  }
  return [...found];
}

/** The contrast of an element's text to the first opaque colour under it. */
export function textContrast(node: HTMLElement | SVGElement): number {
  const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
  const paint = (colors: string[]) => {
    canvas.clearRect(0, 0, 1, 1);
    for (const color of colors) {
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
    }
    return [...canvas.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const light = (rgb: number[]) => {
    const [r, g, b] = rgb.map((value) => {
      const share = value / 255;
      return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const grounds: string[] = [];
  for (let at: Element | null = node; at; at = at.parentElement) {
    const style = getComputedStyle(at);
    grounds.unshift(style.backgroundColor);
    // A gradient of one colour over the card counts by its colour.
    const first = /^linear-gradient\(\s*(?:[\d.]+deg,\s*)?((?:rgba?|color)\([^)]*\))/.exec(
      style.backgroundImage
    );
    if (first) grounds.splice(1, 0, first[1]);
  }
  const [ground, ink] = [paint(grounds), paint([...grounds, getComputedStyle(node).color])];
  const [a, b] = [light(ground), light(ink)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
