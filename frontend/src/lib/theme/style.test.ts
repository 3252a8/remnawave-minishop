import { describe, expect, it, vi } from "vitest";
import { compiledBuilderFields } from "./builderCompile";
import { themeShellAttributes } from "./looks";
import { themeFontFaces, themeIconStyle } from "./style";
import type { ThemeBuilder } from "./builder";

// The same settings as tests/contracts/test_theme_builder_schema.py
// test_the_style_by_parameters_compiles_into_attributes_and_tokens.
const settings: ThemeBuilder = {
  schema_version: 1,
  theme_api: 2,
  style: {
    shape: {
      radius: { card: 14, button: 8, pill: 999 },
      border: { width: 2, color: "accent" },
      shadow: { x: 4, y: 4, blur: 0, alpha: 100 },
    },
    material: { kind: "glass", blur: 8 },
    buttons: { fill: "soft", height: 52, caps: true },
    progress: { kind: "segments", height: 10, thresholds: { low: 90, expiring: 72 } },
    icons: { stroke: 1.4, size: 20 },
    type: { ui: "manrope", display: "plex", buttons: "mono", caps: true },
  },
};

const wrap = (style: ThemeBuilder["style"]): ThemeBuilder => ({
  schema_version: 1,
  theme_api: 2,
  style,
});

describe("the style by parameters compiles as the server compiles it", () => {
  it("gives the corners, the shadow and the numbers as tokens, the rest as attributes", () => {
    const fields = compiledBuilderFields(settings);
    expect(fields.tokens).toEqual({
      "--radius-card": "14px",
      "--radius-dialog": "14px",
      "--theme-radius-card": "14px",
      "--radius-button": "8px",
      "--radius-pill": "999px",
      "--theme-shadow":
        "4px 4px 0px color-mix(in srgb, #000000 calc(100% * var(--theme-shadow-strength, 1)), transparent)",
      "--theme-shadow-x": "4px",
      "--theme-shadow-y": "4px",
      "--theme-border-width": "2px",
      "--material-blur": "8px",
      "--theme-button-height": "52px",
      "--theme-progress-height": "10px",
      "--theme-icon-stroke": "1.4",
      "--theme-icon-size": "20px",
    });
    expect(themeShellAttributes({ looks: fields.looks })).toEqual({
      "data-font-ui": "manrope",
      "data-font-display": "plex",
      "data-radius": "roles",
      "data-material": "glass",
      "data-look-background": "shapes", // glass brings them
      "data-border-width": "own",
      "data-border-color": "accent",
      "data-shadow": "own",
      "data-button-fill": "soft",
      "data-button-height": "own",
      "data-button-caps": "caps",
      "data-button-shape": "rounded",
      "data-progress": "segments",
      "data-progress-height": "own",
      "data-traffic-low": "90",
      "data-sub-expiring": "72",
      "data-icon-stroke": "own",
      "data-icon-size": "own",
      "data-heading-caps": "caps",
      "data-font-button": "mono",
    });
  });

  it("keeps one number for every corner as the radius token", () => {
    const fields = compiledBuilderFields(wrap({ shape: { radius: 6 } }));
    expect(fields.tokens).toEqual({ radius: "6px" });
    expect(fields.looks).toEqual({});
  });
});

describe("the theme's own files", () => {
  const font = `/api/checkout-layouts/assets/${"a".repeat(64)}.woff2`;
  const icon = `/api/checkout-layouts/assets/${"b".repeat(64)}.svg`;
  it("names a font file and the own icons as the server does", () => {
    const fields = compiledBuilderFields(
      wrap({ type: { ui: { file: font }, menu: "plex" }, icons: { set: { home: icon } } })
    );
    expect(fields.font_files).toEqual({ ui: font });
    expect(fields.icon_files).toEqual({ home: icon });
    expect(fields.looks).toMatchObject({ font_ui: "file", font_menu: "plex", icon_set: "own" });
    expect(themeFontFaces(fields)).toBe(
      `@font-face{font-family:"Minishop Theme UI";src:url("${font}") format("woff2");font-display:swap}`
    );
    expect(themeIconStyle(fields)).toBe(`--icon-home:url("${icon}");--icon-home-on:1`);
  });
  it("draws a glass figure as an icon in its own colours once its file is known", async () => {
    const fields = compiledBuilderFields(
      wrap({ icons: { set: { home: icon, invite: "builtin:gift" }, color: "own" } })
    );
    expect(fields.icon_files).toEqual({ home: icon, invite: "builtin:gift" });
    expect(fields.looks).toMatchObject({ icon_set: "own", icon_color: "own" });
    // The core's icon is not shown meanwhile.
    const style = () => themeIconStyle({ icon_files: { invite: "builtin:gift" } });
    expect(style()).toBe("--icon-invite-glyph:0");
    await vi.waitFor(() =>
      expect(style()).toMatch(
        /^--icon-invite-art:url\("\/checkout-art\/glass\/gift-small\.webp\?v=[0-9a-f]{8}"\);--icon-invite-glyph:0$/
      )
    );
    expect(themeIconStyle(fields)).toContain(`--icon-home:url("${icon}");--icon-home-on:1;`);
  });
  it("leaves the core's icon for a drawing, a name it does not know and an item it has not", () => {
    for (const icon_files of [
      { home: "builtin:wave" },
      { home: "builtin:unicorn" },
      { wallet: "builtin:gift" },
    ])
      expect(themeIconStyle({ icon_files })).toBe("");
  });
  it("draws no address that is not a file of the media library", () => {
    expect(themeFontFaces({ font_files: { ui: "https://evil.example/a.woff2" } })).toBe("");
  });
});
