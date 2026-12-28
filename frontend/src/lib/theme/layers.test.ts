import {
  THEME_INHERITED_LOOKS,
  THEME_INHERITED_LOOKS_LAYER,
  THEME_LOOK_STYLE_SHEETS,
} from "./looks";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import * as buildLayers from "../../../scripts/css-layers.mjs";
import { themeCssHref } from "../webapp/themeStyle";
import {
  LAYER_ORDER_RULE,
  LEGACY_LAYER,
  THEME_CASCADE_LAYERS,
  THEME_CSS_LAYERS_QUERY,
  layerInjectedStyle,
  layeredCss,
} from "./layers";

const ORDER = "@layer core.reset, core.base, core.looks, plugins, theme.style, theme.custom;";
const source = (relative: string) =>
  readFileSync(new URL(`../../../../${relative}`, import.meta.url), "utf8").replaceAll(
    "\r\n",
    "\n"
  );

describe("cascade layers", () => {
  it("has one order everywhere: the registry, the build and the server", () => {
    expect(LAYER_ORDER_RULE).toBe(ORDER);
    expect(buildLayers.CASCADE_LAYERS).toEqual([...THEME_CASCADE_LAYERS]);
    expect(buildLayers.LAYER_ORDER_RULE).toBe(ORDER);
    expect(buildLayers.LEGACY_LAYER).toBe(LEGACY_LAYER);
    const server = source("backend/config/theme_packages/css.py");
    for (const layer of THEME_CASCADE_LAYERS) expect(server).toContain(`"${layer}",`);
    expect(server).toContain(`THEME_CSS_LAYERS_QUERY = "${THEME_CSS_LAYERS_QUERY}"`);
  });

  it("wraps a sheet of the build the way the server wraps a theme", () => {
    // The same rules in the same order; whitespace may differ.
    const tight = (text: string) => text.replace(/\s+/g, "");
    const css = '@import url("fonts.css");\n.a { color: red; }\n';
    expect(tight(buildLayers.wrapInLayer(css))).toBe(
      tight(
        `${ORDER}@import url("fonts.css") layer(core.base);@layer core.base {.a { color: red; }}`
      )
    );
    expect(tight(buildLayers.wrapInLayer(".b{}", "theme.custom"))).toContain("@layertheme.custom{");
    expect(layeredCss(".c{}")).toBe(`${ORDER}\n@layer core.base {\n.c{}\n}\n`);
  });

  it("keeps the core's looks above its base in the bundle", () => {
    const tight = (text: string) => text.replace(/\s+/g, "");
    const css =
      ".a{}\n@layer core.looks { [data-motion=none] * { animation: none } }\n@layer x { .b{} }";
    // The bundle: a block named after a contract layer stays that layer.
    expect(tight(buildLayers.wrapInLayer(css, LEGACY_LAYER, { keepContractLayers: true }))).toBe(
      tight(
        `${ORDER}@layer core.base {.a{}@layer x { .b{} }}@layer core.looks { [data-motion=none] * { animation: none } }`
      )
    );
    // A theme's sheet: its blocks are sub-layers of its layer, as the server serves them.
    expect(tight(buildLayers.wrapInLayer(css))).toContain("@layercore.base{.a{}@layercore.looks{");
    expect(buildLayers.LOOK_SHEETS_LAYER).toBe(LEGACY_LAYER);
    // Inherited looks lie below core.looks: a newer look wins where they meet.
    expect(THEME_INHERITED_LOOKS_LAYER).toBe(buildLayers.LOOK_SHEETS_LAYER);
    const order: readonly string[] = THEME_CASCADE_LAYERS;
    expect(order.indexOf(THEME_INHERITED_LOOKS_LAYER)).toBeLessThan(order.indexOf("core.looks"));
    expect([...THEME_INHERITED_LOOKS].sort()).toEqual(
      THEME_LOOK_STYLE_SHEETS.filter(
        (name) => !name.startsWith("home-") && !name.startsWith("effect-")
      ).sort()
    );
    const looksServer = source("backend/bot/app/web/webapp/assets_looks.py");
    expect(looksServer).toContain(`LOOKS_LAYER = "${buildLayers.LOOK_SHEETS_LAYER}"`);
    for (const name of THEME_LOOK_STYLE_SHEETS) expect(looksServer).toContain(`"${name}"`);
  });

  it("puts a style a library injected into the core's layer once", () => {
    const style = { tagName: "STYLE", textContent: ".ProseMirror{position:relative}", dataset: {} };
    layerInjectedStyle(style);
    layerInjectedStyle(style);
    expect(style.textContent).toBe(
      `${ORDER}\n@layer core.base {\n.ProseMirror{position:relative}\n}\n`
    );
    expect(style.dataset).toEqual({ cascadeLayer: "core.base" });
    const other = { tagName: "LINK", textContent: "", dataset: {} };
    layerInjectedStyle(other);
    layerInjectedStyle(null);
    expect(other.dataset).toEqual({});
  });

  it("asks for a theme's sheet at an address the cache of the unlayered one does not hold", () => {
    expect(themeCssHref({ key: "ocean", css_file: "theme.css", assets_version: 7 })).toBe(
      `/webapp-theme-css/ocean/theme.css?v=7&${THEME_CSS_LAYERS_QUERY}`
    );
    expect(themeCssHref({ key: "ocean", css_file: "theme.css" })).toBe(
      `/webapp-theme-css/ocean/theme.css?${THEME_CSS_LAYERS_QUERY}`
    );
  });
});
