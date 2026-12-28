import { describe, expect, it } from "vitest";
import type { ThemeEntry } from "./appearanceOptions";
import {
  lookBase,
  lookCatalog,
  lookDraft,
  lookOwnColors,
  lookValues,
  ownCount,
  type ThemeLook,
} from "./themeLook";

const look = (own: Partial<ThemeLook["own"]> = {}, author: Partial<ThemeLook["author"]> = {}) =>
  ({
    generation: 3,
    schemes: ["light", "dark"],
    author: {
      tokens: { radius: "12px", text: "#111111" },
      variants: {
        light: { bg: "#ffffff", font_sans: "Inter, sans-serif" },
        dark: { bg: "#101010" },
      },
      ...author,
    },
    own: { tokens: {}, variants: {}, ...own },
  }) as ThemeLook;
const entry = {
  key: "ocean",
  css_file: "revisions/1/ocean.css",
  tokens: { color_scheme: "light", radius: "4px" },
  variants: { light: { color_scheme: "light", bg: "#eee" }, dark: { bg: "#101010" } },
  css_variables_by_variant: { dark: { "--success": "#00ff00", "--lw-window": "#222222" } },
} as unknown as ThemeEntry;

describe("the owner's values over a theme of somebody else's", () => {
  it("reads and writes back what the owner changed", () => {
    const own = {
      tokens: { radius: "4px", transparency: 80 },
      variants: { dark: { accent: "#ff0000", "--lw-window": "#333333" } },
    };
    const { builder, others } = lookDraft(look(own));
    expect(builder.style).toEqual({
      tokens: { radius: "4px", transparency: 80 },
      variants: { dark: { tokens: { accent: "#ff0000", "--lw-window": "#333333" } } },
    });
    expect(others).toEqual([]);
    expect(lookValues(look(own), builder, others)).toEqual(own);
  });

  it("puts a whole-theme value over the one the author gives a scheme", () => {
    const { builder } = lookDraft(look());
    const next = { ...builder, style: { tokens: { font_sans: "Lobster" } } };
    const own = lookValues(look(), next, []);
    expect(own).toEqual({
      tokens: { font_sans: "Lobster" },
      variants: { light: { font_sans: "Lobster" } },
    });
    expect(lookDraft(look(own)).builder.style?.tokens).toEqual({ font_sans: "Lobster" });
  });

  it("shows the edits the older core kept by scheme, and those without a control", () => {
    // It wrote the logo's size and the parts of the subscription into the edited scheme.
    const own = {
      tokens: { text: "#222222" },
      variants: { dark: { home_logo_scale_mobile: 150, home_balance_visibility: "hidden" } },
    };
    const { builder, others } = lookDraft(look(own));
    expect(builder.style?.tokens).toEqual({ home_logo_scale_mobile: 150 });
    // A colour of the whole theme is one of each scheme.
    expect(builder.style?.variants).toEqual({
      light: { tokens: { text: "#222222" } },
      dark: { tokens: { text: "#222222" } },
    });
    expect(others).toEqual([{ name: "home_balance_visibility", scheme: "dark", value: "hidden" }]);
    expect(ownCount(builder, others)).toBe(4);
    expect(ownCount(builder, others, "logo")).toBe(1);
    const kept = lookValues(look(own), builder, others);
    expect(kept.variants.dark).toMatchObject({ home_balance_visibility: "hidden" });
    // Reset: nothing is the owner's.
    expect(lookValues(look(own), { schema_version: 1, theme_api: 2 }, [])).toEqual({
      tokens: {},
      variants: {},
    });
  });

  it("draws the author's colours, his sheet's and the core's under them", () => {
    const core = {
      key: "dark",
      variants: { dark: { success: "#0a0", danger: "#a00", bg: "#000" } },
    } as unknown as ThemeEntry;
    const base = lookBase(look(), entry, core);
    const dark = (base.variants as Record<string, Record<string, string>>).dark;
    expect(dark).toMatchObject({
      bg: "#101010",
      text: "#111111",
      success: "#00ff00",
      danger: "#a00",
      "--lw-window": "#222222",
    });
    expect(base.tokens).toMatchObject({ radius: "12px", font_sans: "Inter, sans-serif" });
    expect(lookOwnColors(entry, "dark")).toEqual(["--lw-window"]);
  });

  it("keeps the colours of a theme without schemes for the whole theme", () => {
    const plain = { ...look({}, { variants: {} }), schemes: ["dark"] } as ThemeLook;
    const builder = {
      schema_version: 1,
      theme_api: 2,
      style: { variants: { dark: { tokens: { accent: "#ff0000" } } } },
    } as const;
    const own = lookValues(plain, builder, []);
    expect(own).toEqual({ tokens: { accent: "#ff0000" }, variants: {} });
  });

  it("previews the theme with its own sheet and the values being changed", () => {
    const own = { tokens: { radius: "0px" }, variants: { dark: { bg: "#ff0000" } } };
    const { default_theme, themes } = lookCatalog([entry], "ocean", look(), own);
    expect(default_theme).toBe("ocean");
    expect(themes[0]).toMatchObject({
      css_file: "revisions/1/ocean.css",
      tokens: { color_scheme: "light", radius: "0px", text: "#111111" },
      variants: { light: { color_scheme: "light", bg: "#ffffff" }, dark: { bg: "#ff0000" } },
    });
  });
});
