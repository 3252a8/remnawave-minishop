/**
 * The checkout template of this page. The server injects it into the Mini App
 * config as `checkoutLayout` (resolved, or null for classic). Part of the code a
 * shop without a template never downloads: `webapp/checkout/checkoutTemplate`
 * decides when to load it and keeps what is read here.
 */
import { CHECKOUT_TITLE_FONTS, type CheckoutLayout, type CheckoutTitleFont } from "./layout.js";
import { CHECKOUT_GRAIN_URL, pictureUrl, type CheckoutTone } from "$lib/appearance/art/pictures.js";
import { isClassicCheckoutLayout, normalizeCheckoutLayout } from "./resolve.js";

type ConfigWithCheckoutLayout = { checkoutLayout?: unknown };

/** Reads the template from the Mini App config; classic and garbage become null. */
export function checkoutLayoutFromConfig(config: unknown): CheckoutLayout | null {
  if (!config || typeof config !== "object") return null;
  const layout = normalizeCheckoutLayout((config as ConfigWithCheckoutLayout).checkoutLayout);
  return isClassicCheckoutLayout(layout) ? null : layout;
}

type Connection = { saveData?: boolean; effectiveType?: string };
const preloaded = new Set<string>();

/**
 * Picture URLs of a template's tariffs (unique, in template order). A picture of
 * the set has a file for each tone of the theme; a window with one behind it
 * needs the shared grain too.
 */
export function checkoutImageUrls(
  layout: CheckoutLayout | null,
  tone: CheckoutTone = "dark"
): string[] {
  if (!layout) return [];
  const pictures = Object.values(layout.tariffs)
    .map((tariff) => tariff.image || "")
    .filter(Boolean)
    .map((image) => pictureUrl(image, tone));
  return [
    ...new Set([
      ...pictures,
      ...(["picture", "object"].includes(layout.backdrop) ? [CHECKOUT_GRAIN_URL] : []),
    ]),
  ];
}

/** The prints the windows of the template are written in, apart from the theme's own. */
export function layoutFonts(layout: CheckoutLayout | null): CheckoutTitleFont[] {
  if (!layout) return [];
  const screens = [layout, ...Object.values(layout.scenarios)];
  const fonts = new Set(screens.map((screen) => screen?.typography?.title_font));
  return CHECKOUT_TITLE_FONTS.filter((font) => font !== "theme" && fonts.has(font));
}

const FONT_FACES: Record<
  CheckoutTitleFont,
  readonly [style: string, theme: string, own: string][]
> = {
  theme: [],
  serif: [["400 46px", "--checkout-serif-font", "Checkout Serif"]],
  grotesque: [
    ["800 33px", "--checkout-sans-font", "Checkout Sans"],
    ["600 10px", "--checkout-mono-font", "Checkout Mono"],
  ],
};

/**
 * The theme's font of this print, or the bundled one; without it the window uses the
 * system's. Cyrillic letters may be a file of their own: it is for pages written in them.
 */
function preloadFonts(fonts: readonly CheckoutTitleFont[], shell: Element): void {
  const letters = /[\u0400-\u04ff]/.test(shell.textContent || "") ? "A\u0416" : "A";
  for (const [style, theme, own] of fonts.flatMap((font) => FONT_FACES[font])) {
    const family = getComputedStyle(shell).getPropertyValue(theme).trim() || `"${own}"`;
    document.fonts?.load(`${style} ${family}`, letters).catch(() => {});
  }
}

/**
 * Downloads the tariff pictures and the font once the browser is idle after start, like
 * the plugin module preloads, so the purchase window draws them at once.
 * Skipped when the user saves data or the connection is 2G; the cards keep
 * their picture space either way, so nothing jumps when a picture arrives.
 */
export function preloadCheckoutImages(layout: CheckoutLayout | null): void {
  if (typeof window === "undefined" || typeof Image === "undefined") return;
  const connection = (navigator as Navigator & { connection?: Connection }).connection;
  if (connection?.saveData || /(^|-)2g$/.test(connection?.effectiveType || "")) return;
  const fonts = layoutFonts(layout);
  if (!fonts.length && !checkoutImageUrls(layout).length) return;
  let attempts = 0;
  const run = () => {
    // The shell names the tone of its theme: until it is there, nothing is known.
    const shell = document.querySelector(".theme-light, .theme-dark");
    if (!shell) {
      if (attempts++ < 5) window.setTimeout(run, 800);
      return;
    }
    preloadFonts(fonts, shell);
    const tone = shell.classList.contains("theme-light") ? "light" : "dark";
    for (const url of checkoutImageUrls(layout, tone)) {
      if (preloaded.has(url)) continue;
      preloaded.add(url);
      const image = new Image();
      image.decoding = "async";
      image.src = url;
    }
  };
  const idle = () => {
    if (typeof window.requestIdleCallback === "function") {
      window.requestIdleCallback(run, { timeout: 4000 });
    } else {
      window.setTimeout(run, 1500);
    }
  };
  // The customer's own theme may come with their data: a picture of the set is
  // not asked for in the wrong tone.
  const ofSet = checkoutImageUrls(layout).some((url) => url.startsWith("/checkout-art/"));
  if (ofSet) window.setTimeout(idle, 2000);
  else idle();
}
