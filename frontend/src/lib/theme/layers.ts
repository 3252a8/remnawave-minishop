/**
 * Cascade layers of the Mini App (theme contract, docs/features/theme-contract.md).
 *
 * The order is declared first in every style sheet the core writes, so whichever
 * sheet a browser reads first fixes the same order. A later layer wins over an
 * earlier one whatever the specificity; `!important` turns the order around.
 *
 * Everything that existed before the layers is in one layer, `core.base`: the
 * core's own styles, themes of `theme_api` 1 (their packages, the built-in
 * Windows 95 and ASCII, the first-frame style), plugin style sheets and the
 * styles libraries inject. Inside the layer the cascade is what it was:
 * specificity, then order. Themes of `theme_api` 2 are served in `theme.custom`.
 *
 * `frontend/scripts/css-layers.mjs` (the build) and
 * `backend/config/theme_packages/css.py` (the server) repeat the list; tests
 * compare them with this one.
 */

export const THEME_CASCADE_LAYERS = [
  "core.reset",
  "core.base",
  "core.looks",
  "plugins",
  "theme.style",
  "theme.custom",
] as const;
export type ThemeCascadeLayer = (typeof THEME_CASCADE_LAYERS)[number];

/** What each layer holds, for the generated contract and its documentation page. */
export const THEME_CASCADE_LAYER_SUMMARIES: Record<ThemeCascadeLayer, string> = {
  "core.reset": "Reserved for the core's resets; empty today.",
  "core.base":
    "Everything that existed before the layers: the core's styles, themes of theme_api 1, plugin style sheets and styles injected by libraries. Specificity and order decide inside it, as before.",
  "core.looks": "Looks the core draws by data-look-* attributes of the shell; empty today.",
  plugins: "Reserved for plugin style sheets of a later plugin contract; empty today.",
  "theme.style": "Reserved for the style a theme builds from its settings; empty today.",
  "theme.custom": "The style sheets of themes of theme_api 2, served by the core in this layer.",
};

/**
 * Query added to the address of a theme's style sheet. The server serves it in
 * its layer; the marker keeps copies a browser cached before that apart.
 * `backend/config/theme_packages/css.py` has the same.
 */
export const THEME_CSS_LAYERS_QUERY = "layers=1";

/** The layer of everything that predates the layers. */
export const LEGACY_LAYER: ThemeCascadeLayer = "core.base";

/** The statement that fixes the order; first in every style sheet of the core. */
export const LAYER_ORDER_RULE = `@layer ${THEME_CASCADE_LAYERS.join(", ")};`;

/** Style sheet text (without `@import`) put into a layer, after the order statement. */
export function layeredCss(css: string, layer: ThemeCascadeLayer = LEGACY_LAYER): string {
  return `${LAYER_ORDER_RULE}\n@layer ${layer} {\n${css}\n}\n`;
}

/**
 * Puts a `<style>` a library inserted by itself into a layer, once. Its rules
 * stay where they were in the document, so the cascade inside the layer is the
 * same as before.
 */
export function layerInjectedStyle(
  element: Pick<HTMLElement, "tagName" | "textContent" | "dataset"> | null,
  layer: ThemeCascadeLayer = LEGACY_LAYER
): void {
  if (element?.tagName !== "STYLE" || element.dataset.cascadeLayer) return;
  element.textContent = layeredCss(element.textContent || "", layer);
  element.dataset.cascadeLayer = layer;
}
