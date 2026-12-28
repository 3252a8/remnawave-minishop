import { builtLookSheetNames, lookSheetCss } from "./look-sheets.mjs";
import path from "node:path";
import { LEGACY_LAYER, wrapInLayer, wrapStyleBlock } from "./css-layers.mjs";

/**
 * The core's styles in the cascade layer `core.base` (src/lib/theme/layers.ts).
 *
 * - The bundle's style sheet (every global sheet and every component that does
 *   not inject its styles) is wrapped as a whole when the bundle is written, so
 *   its rules keep their order and Tailwind's layers become sub-layers of
 *   `core.base`, below the core's own rules as before.
 * - Style sheets imported as text (`?inline`) are wrapped one by one.
 * - Components that inject their styles (`ownStylesDirs` in vite.config.mjs) are wrapped by
 *   `injectedStylesPreprocess`.
 *
 * Builds only; the project has no development server.
 */
export function coreCssLayers() {
  return {
    name: "minishop-core-css-layers",
    apply: "build",
    enforce: "post",
    transform(code, id) {
      if (!/\.css\?inline$/.test(id)) return;
      const match = /^export default ("(?:[^"\\]|\\.)*")/.exec(code);
      if (!match) throw new Error(`core-css-layers: unexpected ?inline module ${id}`);
      const css = wrapInLayer(JSON.parse(match[1]), LEGACY_LAYER);
      return { code: code.replace(match[1], () => JSON.stringify(css)), map: null };
    },
    generateBundle(_options, bundle) {
      for (const asset of Object.values(bundle)) {
        if (asset.type !== "asset" || !asset.fileName.endsWith(".css")) continue;
        // Look sheets are served by the server in their own layer, core.looks.
        if (asset.fileName.startsWith(`${LOOKS_OUTPUT_DIR}/`)) continue;
        asset.source = wrapInLayer(String(asset.source), LEGACY_LAYER, {
          keepContractLayers: true,
        });
      }
    },
  };
}

/** Svelte preprocessor: the `<style>` of components under the `dirs` in `core.base`. */
export function injectedStylesPreprocess(dirs) {
  const roots = dirs.map((dir) => path.resolve(dir) + path.sep);
  return {
    name: "minishop-injected-styles-layer",
    style({ content, filename }) {
      if (!filename || !content.trim()) return;
      const file = path.resolve(filename);
      if (!roots.some((root) => file.startsWith(root))) return;
      return { code: wrapStyleBlock(content, LEGACY_LAYER) };
    },
  };
}

/** Where the build puts the look sheets; the server serves them (`assets_looks.py`). */
export const LOOKS_OUTPUT_DIR = "looks";

/**
 * The style sheets of the looks the core draws (look-sheets.mjs) next to the
 * bundle: `looks/<name>.css`. They are not part of the bundle, so only the shops
 * whose theme uses a look load it; the server wraps each in its cascade layer
 * when it serves it.
 */
export function lookStyleSheets() {
  return {
    name: "minishop-look-style-sheets",
    apply: "build",
    async generateBundle() {
      for (const name of await builtLookSheetNames()) {
        this.emitFile({
          type: "asset",
          fileName: `${LOOKS_OUTPUT_DIR}/${name}.css`,
          source: await lookSheetCss(name),
        });
      }
    },
  };
}
