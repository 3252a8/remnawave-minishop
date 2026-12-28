/**
 * Cascade layers for build tools: the core's bundle (vite-core-css-layers.mjs)
 * and the theme style sheets the screenshot tool serves the way the server does.
 *
 * The list repeats src/lib/theme/layers.ts (a TypeScript module the build cannot
 * import); src/lib/theme/layers.test.ts compares them.
 */
import postcss from "postcss";

export const CASCADE_LAYERS = [
  "core.reset",
  "core.base",
  "core.looks",
  "plugins",
  "theme.style",
  "theme.custom",
];
export const LEGACY_LAYER = "core.base";
// The layer the server serves the look sheets in (backend/bot/app/web/webapp/assets_looks.py).
export const LOOK_SHEETS_LAYER = "core.base";
export const LAYER_ORDER_RULE = `@layer ${CASCADE_LAYERS.join(", ")};`;

// Rules a layer block cannot hold, or that do not cascade by layer.
const HOISTED = new Set(["charset", "import", "namespace", "property"]);

/** `@import` of a sheet in a layer puts what it imports into the same layer. */
function layerImport(node, layer) {
  const params = node.params;
  const named = /\slayer\(([^)]*)\)/i.exec(params);
  if (named) {
    node.params = params.replace(named[0], ` layer(${layer}.${named[1].trim()})`);
    return;
  }
  if (/\slayer(?=\s|$)/i.test(params)) {
    node.params = params.replace(/\slayer(?=\s|$)/i, ` layer(${layer})`);
    return;
  }
  const url = /^\s*(url\([^)]*\)|"[^"]*"|'[^']*')/i.exec(params);
  if (url) node.params = `${url[1]} layer(${layer})${params.slice(url[0].length)}`;
}

/**
 * Puts a style sheet into `@layer <layer> { … }` after the order statement.
 * `@charset`, `@import`, `@namespace` and `@property` stay on top; what an
 * `@import` brings goes into the same layer. The result matches
 * backend/config/theme_packages/css.py `wrap_in_layer`.
 *
 * With `keepContractLayers` (the core's own bundle), a top-level block of another
 * layer of the contract (`@layer core.looks { … }`) stays that layer instead of
 * becoming a sub-layer: that is how the core puts its looks above its base.
 */
export function wrapInLayer(css, layer = LEGACY_LAYER, { keepContractLayers = false } = {}) {
  const root = postcss.parse(css);
  const block = postcss.atRule({ name: "layer", params: layer, raws: { afterName: " " } });
  const hoisted = [];
  const kept = [];
  for (const node of [...root.nodes]) {
    if (
      keepContractLayers &&
      node.type === "atrule" &&
      node.name.toLowerCase() === "layer" &&
      node.nodes &&
      CASCADE_LAYERS.includes(node.params.trim()) &&
      node.params.trim() !== layer
    ) {
      kept.push(node.remove());
    } else if (node.type === "atrule" && HOISTED.has(node.name.toLowerCase())) {
      if (node.name.toLowerCase() === "import") layerImport(node, layer);
      hoisted.push(node.remove());
    } else {
      block.append(node.remove());
    }
  }
  const charset = hoisted.filter((node) => node.name.toLowerCase() === "charset");
  const rest = hoisted.filter((node) => node.name.toLowerCase() !== "charset");
  root.append(...charset, postcss.parse(LAYER_ORDER_RULE).first, ...rest);
  if (block.nodes.length) root.append(block);
  root.append(...kept);
  return root.toString();
}

/** A `<style>` block of a component, in the layer (Svelte scopes the rules inside). */
export function wrapStyleBlock(css, layer = LEGACY_LAYER) {
  return `${LAYER_ORDER_RULE}\n@layer ${layer} {\n${css}\n}\n`;
}
