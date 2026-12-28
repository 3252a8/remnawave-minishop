/**
 * A picture a theme names (the hero, its frames): one of the media library, or a
 * built-in picture or glass figure of the purchase windows, `builtin:<name>` as a
 * template names it. Every shop has the built-in ones, so a theme's ZIP carries no
 * copy. The objects of whole screens (the ring, the coin) are the purchase windows'
 * own; a theme takes them only among the figures of its background and on the stage of
 * «Devices». Mirrors `backend/config/theme_packages/builder_art.py`.
 *
 * Only names here: the files are found by `themeArtView.ts`, which the start of the
 * Mini App does not load (`themeArtLazy.ts` loads it when a theme names one).
 */
import { CHECKOUT_FIGURES, CHECKOUT_OBJECTS, CHECKOUT_PICTURES } from "../../checkout/artNames";

const PREFIX = "builtin:";
const NAMES: ReadonlySet<string> = new Set([...CHECKOUT_PICTURES, ...CHECKOUT_FIGURES]);

/** A built-in picture or figure a theme may name. */
export function isThemeBuiltin(value: unknown): value is string {
  return (
    typeof value === "string" && value.startsWith(PREFIX) && NAMES.has(value.slice(PREFIX.length))
  );
}

const FIGURES: ReadonlySet<unknown> = new Set(CHECKOUT_FIGURES.map((name) => PREFIX + name));

/** A glass figure a theme may name: an object on its own, not a scene. */
export function isThemeFigure(value: unknown): boolean {
  return FIGURES.has(value);
}

const GLASS: ReadonlySet<unknown> = new Set([
  ...FIGURES,
  ...CHECKOUT_OBJECTS.map((name) => PREFIX + name),
]);
/** A glass figure or an object of the screens: the background's and the stage's of «Devices». */
export function isThemeGlass(value: unknown): value is string {
  return GLASS.has(value);
}
/** How many glass figures the background shows at once. */
export const BACKGROUND_FIGURES = 3;

/** The figures of the background by name; one this version does not have is left out. */
export function themeGlass(value: unknown): string[] {
  const named: unknown[] = Array.isArray(value) ? value : [];
  return named.filter(isThemeGlass).slice(0, BACKGROUND_FIGURES);
}
