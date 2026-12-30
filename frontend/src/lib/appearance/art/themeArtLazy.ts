/**
 * The file of a built-in picture of a theme for the shell's own style (the background):
 * the catalogue of the built-in pictures (`themeArtView.ts`) is not in the start of the
 * Mini App, so it is loaded the first time a theme names one. Until it has come there
 * is no file; then every effect or derived value that asked runs anew. A plain module,
 * without runes: tests outside Svelte read the background's style too.
 */
import { createSubscriber } from "svelte/reactivity";
import type { CheckoutTone } from "./pictures";
import { screenPoints } from "./screenPoints";
import { isThemeBuiltin, isThemeFigure } from "./themeArt";
import type { ThemeFigure } from "./themeArtView";

let view: typeof import("./themeArtView") | null = null;
let asked = false;
let failed = false;
let changed: (() => void) | null = null;
const follow = createSubscriber((update) => {
  changed = update;
  return () => (changed = null);
});

/** The file of a built-in picture; `screen`: the one drawn to cover the whole screen. */
export function themeArtFile(value: string, tone: CheckoutTone, screen = false): string {
  const art = loadedArt();
  if (!art) return "";
  return screen ? art.themeScreenUrl(value, tone, wholeScreen()) : art.themePictureUrl(value, tone);
}

/** A figure shown whole over the screen is as wide as its shorter side, in points. */
function wholeScreen(): number {
  if (typeof window === "undefined") return 0;
  return screenPoints(Math.min(window.innerWidth, window.innerHeight));
}

/**
 * The small file of a figure that stands for an icon of the menu: `null` until the catalogue
 * has come, "" when it could not be loaded.
 */
export function themeArtIcon(value: string): string | null {
  return loadedArt()?.themeIconUrl(value) ?? (failed ? "" : null);
}

/** A glass figure of the background `shapes`; `null` until the catalogue has come. */
export function themeArtFigure(
  value: string,
  tone: CheckoutTone,
  lang: string,
  points = 0
): ThemeFigure | null {
  return loadedArt()?.themeFigureView(value, tone, lang, points) ?? null;
}

function loadedArt(): typeof view {
  follow();
  if (!view && !asked) {
    asked = true;
    void import("./themeArtView").then(
      (module) => {
        view = module;
        failed = false;
        changed?.();
      },
      () => {
        // Whoever asked draws without the picture at once, and may ask again later.
        failed = true;
        changed?.();
        setTimeout(() => (asked = false), 10_000);
      }
    );
  }
  return view;
}

/**
 * The variable of a background's built-in picture (`--bg-media-<name>`), "" for none: the
 * dark one's file in the dark, the light one's in the light (the light scheme without a
 * picture of its own shows the dark one's in its light tone), the phone's in the scheme
 * of the entry.
 *
 * Filling the screen (`bg_fit`, the default), a flat picture is the one drawn for it; whole
 * or as tiles it stays the transparent one, for the other is a square with hard edges. A
 * glass figure has no such copy and would be cut on every screen: it is shown whole
 * (`--bg-media-<name>-size`).
 */
export function builtinBackgroundMedia(
  entry: unknown,
  media: Record<string, unknown>,
  name: "dark" | "light" | "phone"
): string {
  const { tokens, looks } = (entry ?? {}) as {
    tokens?: Record<string, unknown>;
    looks?: Record<string, unknown>;
  };
  const scheme = tokens?.color_scheme === "light" ? "light" : "dark";
  const fills = !looks?.bg_fit || looks.bg_fit === "cover";
  const ofScheme = (tone: CheckoutTone) => media[tone] || media.dark;
  const own = name === "phone" ? media.phone : ofScheme(name);
  // A phone without its own picture shows the scheme's, at the size of that one.
  const shown = own || ofScheme(scheme);
  const size = fills && isThemeFigure(shown) ? `--bg-media-${name}-size:contain` : "";
  if (!isThemeBuiltin(own)) return size;
  const file = themeArtFile(own, name === "phone" ? scheme : name, fills);
  return file ? [`--bg-media-${name}:url("${file}")`, size].filter(Boolean).join(";") : "";
}
