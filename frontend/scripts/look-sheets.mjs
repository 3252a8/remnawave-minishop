/**
 * The style sheets of the looks the core draws, for the build and the tools that
 * serve them the way the server does (`backend/bot/app/web/webapp/assets_looks.py`):
 * the inherited looks, the style sheets of the built-in themes with the theme's class
 * read as the look's attribute (`themes/<key>/style.css` of the backend), the views of
 * the home screen's subscription, made from the checkout window's parts
 * (`home-<view>.css`, see home-view-sheets.mjs), and the effects of themes.
 * `src/lib/theme/looks.ts` lists the same names.
 */
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { LOOK_SHEETS_LAYER, wrapInLayer } from "./css-layers.mjs";
import { HOME_VIEWS, homeViewSheet } from "./home-view-sheets.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
/** The built-in themes whose sheets are looks (LOOK_THEMES of assets_looks.py). */
export const THEME_SHEETS = { win95: "windows95", ascii: "ascii" };
const THEMES_DIR = path.resolve(HERE, "../../backend/bot/app/web/themes");
const HOME_PREFIX = "home-";
/** The effects of themes: `src/styles/effects/<id>.css`, served as `effect-<id>`. */
export const EFFECTS_SOURCE_DIR = path.resolve(HERE, "../src/styles/effects");
const EFFECT_PREFIX = "effect-";
/** The layer of the home views: new looks, above the core's base. */
export const HOME_VIEW_SHEETS_LAYER = "core.looks";

/** The sheets the build makes, without `.css`; the server reads the themes' own itself. */
export async function builtLookSheetNames() {
  const effects = (await readdir(EFFECTS_SOURCE_DIR))
    .filter((file) => file.endsWith(".css"))
    .map((file) => `${EFFECT_PREFIX}${file.slice(0, -".css".length)}`);
  return [...HOME_VIEWS.map((view) => `${HOME_PREFIX}${view}`), ...effects.sort()];
}

/** Every look sheet's name, without `.css`, in a stable order. */
export async function lookSheetNames() {
  return [...Object.keys(THEME_SHEETS).sort(), ...(await builtLookSheetNames())];
}

/** The layer the server serves a look sheet in. */
export function lookSheetLayer(name) {
  // The home views and the effects of themes are new looks, above the core's base.
  return name.startsWith(HOME_PREFIX) || name.startsWith(EFFECT_PREFIX)
    ? HOME_VIEW_SHEETS_LAYER
    : LOOK_SHEETS_LAYER;
}

/** The text of a look sheet (no layer), or null for an unknown one. */
export async function lookSheetCss(name) {
  if (name.startsWith(HOME_PREFIX)) {
    const view = name.slice(HOME_PREFIX.length);
    return HOME_VIEWS.includes(view) ? homeViewSheet(view) : null;
  }
  if (name.startsWith(EFFECT_PREFIX)) {
    const effect = name.slice(EFFECT_PREFIX.length);
    if (!/^[a-z0-9]+$/.test(effect)) return null;
    try {
      return await readFile(path.join(EFFECTS_SOURCE_DIR, `${effect}.css`), "utf8");
    } catch {
      return null;
    }
  }
  if (!Object.hasOwn(THEME_SHEETS, name)) return null;
  const key = THEME_SHEETS[name];
  const css = await readFile(path.join(THEMES_DIR, key, "style.css"), "utf8");
  return css.replace(
    new RegExp(`\\.theme-key-${key}(?![\\w-])`, "g"),
    `[data-look-surface="${name}"]`
  );
}

/** A look sheet as the server answers it: in its layer. */
export async function servedLookSheet(name) {
  const css = await lookSheetCss(name);
  return css === null ? null : wrapInLayer(css, lookSheetLayer(name));
}
