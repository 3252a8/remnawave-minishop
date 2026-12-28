/**
 * The style sheets of the views of the subscription block on the home screen
 * (`home_view` of a theme): what the views share (`home-views.css`) and the view's own file
 * (`views/styles/<view>.css`). The stage and the poster draw with parts of the checkout
 * windows — a glass figure, a picture — and the hero of the screen with the windows' whole
 * stage and scene, so their sheets take the same files as the windows: one source, no copy.
 *
 * Each sheet is those files with every rule put under the view's attribute
 * (`[data-home-view="stage"] …`): only a shop whose theme chose the view loads it,
 * and nothing in it reaches another view or the windows. The window's root
 * `.checkout` is read as the view's root `.home-sub-view`, so the parts get the
 * same variables from the same rules; rules that need a window
 * (`.checkout[data-window] …`) find none on the home screen and stay idle. The
 * server serves the sheets in the cascade layer `core.looks`
 * (`backend/bot/app/web/webapp/assets_looks.py`), as `/webapp-looks/home-<view>.css`.
 * `src/lib/theme/looks.ts` lists the same views.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import postcss from "postcss";

const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src");

/**
 * The source files of each view, relative to `src`, in the window's order
 * (`webapp/checkout/checkoutStyles.ts`): the parts' styles, then the home's own.
 */
const CO = (name) => `webapp/checkout/checkout${name}.css`;
/**
 * Of the window's base only what its root gives to every part: the `--co-*` values. They are
 * the hero's alone: the window puts the roles of the cabinet aside, and a card of the home
 * screen lives by them.
 */
const ROOT = "webapp/checkout/checkout.css#root";
const HOME = "webapp/home/";
const own = (view) => [`${HOME}home-views.css`, `${HOME}views/styles/${view}.css`];
const HERO = `${HOME}home-hero.css`;
export const HOME_VIEW_SOURCES = {
  line: own("line"),
  ticket: own("ticket"),
  ring: own("ring"),
  plate: own("plate"),
  stage: [ROOT, CO("-poster"), CO("-stage"), ...own("stage"), HERO],
  poster: [ROOT, CO("-poster"), ...own("poster"), HERO],
  scale: own("scale"),
  compact: own("compact"),
};

/** `.checkout`, `.checkout[data-density="compact"]`, `.theme-light .checkout`. */
const ROOT_SELECTOR = /^(\.theme-(?:light|dark)\s+)?\.checkout(\[[^\]]+\])*$/;

/** The rules of `css` about the window's root alone, at-rules around them kept. */
function rootRules(css) {
  const root = postcss.parse(css);
  root.walkRules((rule) => {
    if (!rule.selectors.every((selector) => ROOT_SELECTOR.test(selector.trim()))) rule.remove();
  });
  root.walkAtRules((rule) => {
    if (rule.nodes && !rule.nodes.length) rule.remove();
  });
  return root.toString();
}

/** The window's root class, read as the view's root on the home screen; its base, as the hero's. */
const WINDOW_ROOT = /\.checkout(?![\w-])/g;
export const HOME_VIEWS = Object.keys(HOME_VIEW_SOURCES);

/** The attribute every rule of a view's sheet stands under. */
export const homeViewAttribute = (view) => `[data-home-view="${view}"]`;

/**
 * Rules about the window itself (its kinds, its blocks, the room it leaves for a
 * picture, the dialog around it) find nothing on the home screen: the sheet goes
 * without them.
 */
const WINDOW_ONLY =
  /\.co-window|\.dialog-card|\.checkout-block|\.co-picture-room|\.checkout\[data-/;

/** The window's rules of `css` without those that need the window itself. */
function withoutWindowRules(css) {
  const root = postcss.parse(css);
  root.walkRules((rule) => {
    if (nested(rule)) return;
    const kept = rule.selectors.filter((selector) => !WINDOW_ONLY.test(selector));
    if (kept.length) rule.selectors = kept;
    else rule.remove();
  });
  root.walkAtRules((rule) => {
    if (rule.nodes && !rule.nodes.length) rule.remove();
  });
  return root.toString();
}

/** The view's root and all inside it: the window's own parts are never reached. */
const INSIDE = ":is(.home-sub-view, .home-sub-view *)";
/** The home's own rules also reach the card the view stands in. */
const INSIDE_CARD = ":is(.home-sub-card, .home-sub-view, .home-sub-view *)";
/** A pseudo-element cannot stand inside `:is()`: it goes after it. */
const PSEUDO_ELEMENT = /(::[\w-]+(?:\([^)]*\))?)$/;

function nested(rule) {
  for (let parent = rule.parent; parent; parent = parent.parent)
    if (parent.type === "rule" || (parent.type === "atrule" && KEYFRAMES.test(parent.name)))
      return true;
  return false;
}
const KEYFRAMES = /keyframes$/i;

/**
 * `css` with every rule under `attribute` and inside the view's root. A selector
 * keeps its own context: `.theme-light .co-plate` still needs a light shell above,
 * which `:is()` finds anywhere. Nested rules (`&:has(…)`) follow their parent.
 */
export function scopeUnder(css, attribute, inside = INSIDE) {
  const root = postcss.parse(css);
  root.walkRules((rule) => {
    if (nested(rule)) return;
    rule.selectors = rule.selectors.map((selector) => {
      const trimmed = selector.trim();
      const pseudo = PSEUDO_ELEMENT.exec(trimmed);
      const own = pseudo ? trimmed.slice(0, -pseudo[1].length) : trimmed;
      return `${attribute} ${inside}:is(${own})${pseudo ? pseudo[1] : ""}`;
    });
  });
  return root.toString();
}

/** The sheet of `view`, scoped, without its layer (the server and the demo add it). */
export async function homeViewSheet(view) {
  const files = HOME_VIEW_SOURCES[view];
  if (!files) throw new Error(`no home view ${view}`);
  const attribute = homeViewAttribute(view);
  const texts = await Promise.all(
    files.map(async (source) => {
      const [file, part] = source.split("#");
      const text = await readFile(path.join(SRC, file), "utf8");
      if (file.startsWith(HOME)) return scopeUnder(text, attribute, INSIDE_CARD);
      const css = part === "root" ? rootRules(text) : withoutWindowRules(text);
      const as = part === "root" ? ":is(.home-hero-frame, .home-hero-own)" : ".home-sub-view";
      return scopeUnder(css.replace(WINDOW_ROOT, as), attribute);
    })
  );
  const header =
    `/* The «${view}» view of the subscription on the home screen; generated by ` +
    `frontend/scripts/home-view-sheets.mjs from ${files.join(", ")}. */\n`;
  return header + texts.join("\n");
}
