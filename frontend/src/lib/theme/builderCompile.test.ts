import { describe, expect, it } from "vitest";
import builtinThemes from "$lib/webapp/previewMock/builtinThemes.generated.json";
import { builderThemeEntry, compiledBuilderFields } from "./builderCompile";
import { previewCatalog } from "$lib/admin/themeEditor";
import { computeThemeView } from "$lib/webapp/themeView";
import { DEFAULT_DARK_THEME } from "$lib/webapp/previewMock/themes";
import { themeShellAttributes } from "./looks";
import type { ThemeBuilder } from "./builder";

const settings: ThemeBuilder = {
  schema_version: 1,
  theme_api: 2,
  name: "Mine",
  style: {
    type: { ui: "serif", display: "grotesque" },
    shape: { radius: 6 },
    spacing: { inner: 3 },
  },
  screens: {
    cabinet: {
      home: { subscription: { show: { balance: "hidden" } } },
      nav: { phone: { format: "bar" } },
    },
  },
};

describe("settings compile as the server compiles them", () => {
  it("gives tokens and the attributes of the shell", () => {
    const fields = compiledBuilderFields(settings);
    // backend: tests/contracts/test_theme_builder_schema.py, the same settings.
    expect(fields.tokens).toEqual({ radius: "6px", home_balance_visibility: "hidden" });
    expect(themeShellAttributes({ looks: fields.looks })).toEqual({
      "data-density": "compact",
      "data-font-ui": "serif",
      "data-font-display": "grotesque",
      "data-nav": "bar",
    });
  });

  it("lays the settings over the built-in base", () => {
    const base = { ...builtinThemes.windows95, key: "windows95", css_file: "x.css" };
    const entry = builderThemeEntry(
      "mine",
      { ...settings, based_on: "windows95", style: { tokens: { bg: "#123456" } } },
      base
    );
    expect(entry).toMatchObject({ key: "mine", default: false, names: { ru: "Mine", en: "Mine" } });
    expect((entry.tokens as Record<string, string>).bg).toBe("#123456");
    expect((entry.looks as Record<string, string>).surface).toBe("win95");
    expect(entry.css_file).toBeUndefined();
    const own = builderThemeEntry(
      "mine",
      { ...settings, style: { tokens: { accent: "#ffb020" } } },
      { key: "dark", use_primary_accent: true }
    );
    expect(own.use_primary_accent).toBe(false);
  });

  it("lets the theme's own tokens beat the base's schemes, and its schemes beat them", () => {
    const base = {
      key: "dark",
      tokens: { bg: "#000000", radius: "8px" },
      variants: { dark: { bg: "#111111", text: "#eeeeee" }, light: { bg: "#ffffff" } },
    };
    const entry = builderThemeEntry(
      "mine",
      {
        ...settings,
        style: {
          tokens: { bg: "#123456" },
          shape: { radius: 20 },
          variants: { light: { tokens: { bg: "#fafafa" } } },
        },
      },
      base
    );
    expect(entry.tokens).toMatchObject({ bg: "#123456", radius: "20px" });
    // The base's dark scheme keeps what the theme did not set and says the theme's colour the
    // light one changes; the theme's light one wins.
    expect(entry.variants).toEqual({
      dark: { bg: "#123456", text: "#eeeeee" },
      light: { bg: "#fafafa" },
    });
  });

  it("gives the layout of the home screen as the server does", () => {
    const fields = compiledBuilderFields({
      schema_version: 1,
      theme_api: 2,
      screens: {
        cabinet: {
          home: {
            subscription: { view: "plate", term: true },
            blocks: [{ type: "actions" }, { type: "offers", hidden: true }],
            desktop: { blocks: [{ type: "subscription" }], columns: 2 },
          },
        },
      },
    });
    expect(fields.looks).toEqual({ home_view: "plate" });
    // test_theme_builder_schema.py expects the same.
    expect(fields.layout).toEqual({
      home: {
        order: ["actions", "offers"],
        hidden: ["offers"],
        term: true,
        desktop: { order: ["subscription"], hidden: [], columns: 2 },
      },
    });
    expect(compiledBuilderFields({ schema_version: 1, theme_api: 2 }).layout).toBeUndefined();
  });

  it("gives the order of «Bonuses» and «Settings» as the server does", () => {
    const fields = compiledBuilderFields({
      schema_version: 1,
      theme_api: 2,
      screens: {
        cabinet: {
          bonuses: { blocks: [{ type: "referrals" }, { type: "gifts" }], bonus_list: "expanded" },
          settings: { blocks: [{ type: "general" }, { type: "codes", hidden: true }] },
        },
      },
    });
    // test_theme_builder_schema.py expects the same.
    expect(fields.tokens).toEqual({ referral_bonus_list: "expanded" });
    expect(fields.layout).toEqual({
      bonuses: { order: ["referrals", "gifts"], hidden: [] },
      settings: { order: ["general", "codes"], hidden: ["codes"] },
    });
  });
});

describe("a theme of one scheme", () => {
  it("keeps only its scheme, so the cabinet offers no choice of mode", () => {
    // Windows 95 has both schemes, as the default base does.
    const base = { ...builtinThemes.windows95, key: "windows95" };
    const one = builderThemeEntry(
      "night",
      { schema_version: 1, theme_api: 2, style: { schemes: ["dark"] } },
      base
    );
    expect(Object.keys(one.variants as object)).toEqual(["dark"]);
    expect(one.active_variant).toBe("dark");
    const both = builderThemeEntry("night", { schema_version: 1, theme_api: 2 }, base);
    expect(Object.keys(both.variants as object).sort()).toEqual(["dark", "light"]);
  });
});

describe("the text over the accent in the light scheme", () => {
  const fields = (style: object, rest: object = {}) =>
    compiledBuilderFields({
      schema_version: 1,
      theme_api: 2,
      based_on: "dark",
      style,
      ...rest,
    });
  const variants = { light: { tokens: { accent_contrast: "#101010" } } };

  it("is written on the button as it is: no fill is chosen for the theme", () => {
    // test_theme_builder_schema.py expects the same.
    const inked = { accent_contrast: "#101010", "--theme-button-text": "#101010" };
    expect(fields({ variants })).toMatchObject({ tokens: {}, variants: { light: inked } });
    expect(fields({ tokens: { accent_contrast: "#101010" } }).tokens).toEqual(inked);
    expect(fields({ variants }).looks).toEqual({});
    expect(fields({ variants, buttons: { fill: "flat" } }).looks).toEqual({ button_fill: "flat" });
    expect(fields({ variants: { light: { tokens: { accent: "#101010" } } } }).variants).toEqual({
      light: { accent: "#101010" },
    });
    // Windows 95 keeps its own button.
    const base = { ...builtinThemes.windows95, key: "windows95" };
    const entry = builderThemeEntry(
      "mine",
      { schema_version: 1, theme_api: 2, based_on: "windows95", style: { variants } },
      base
    );
    expect(entry.looks).toEqual(builtinThemes.windows95.looks);
  });

  it("leaves the button of a theme moved from the older format alone", () => {
    // A theme that is a base itself has the button of its own sheet.
    const base = fields({ variants }, { based_on: undefined });
    expect(base.variants).toEqual({ light: { accent_contrast: "#101010" } });
    const moved = fields({ variants }, { migrated_css: true });
    expect(moved.looks).toEqual({});
    expect(moved.variants).toEqual({ light: { accent_contrast: "#101010" } });
  });
});

describe("the preview of the editor and the scheme a theme opens in", () => {
  const whole = Object.entries(builtinThemes).map(([key, entry]) => ({ ...entry, key }));
  // The core's own has no accent: the demo gives its light scheme one.
  const { dark, light } = DEFAULT_DARK_THEME.variants as Record<string, Record<string, string>>;
  const core = { ...DEFAULT_DARK_THEME, variants: { dark, light: { ...light, accent: "" } } };
  const themes = [core, ...whole];
  const shown = (builder: Partial<ThemeBuilder>, variant: string, card = "") => {
    const mine = card ? [{ key: "mine", active_variant: card }] : [];
    const catalog = previewCatalog([...themes, ...mine] as never, "mine", {
      ...settings,
      ...builder,
    } as ThemeBuilder);
    return computeThemeView({
      themePreviewDraft: { catalog },
      themePreviewKey: "mine",
      themePreviewVariant: variant,
      data: { user: {} },
      user: { is_admin: true },
      screen: "home",
      cfgThemesCatalog: null,
      primaryColor: "#ffe45c",
    }).effectiveThemeEntry?.tokens as Record<string, unknown>;
  };

  it("draws the other scheme of Windows 95 and ASCII in its own colours", () => {
    expect(shown({ based_on: "windows95", style: { scheme: "dark" } }, "light").panel).toBe(
      "#c0c0c0"
    );
    expect(shown({ based_on: "ascii", style: { scheme: "light" } }, "dark").bg).toBe("#000000");
  });

  it("keeps an accent of one scheme as «Open in …» of the library changes", () => {
    const style = { variants: { dark: { tokens: { accent: "#1b2a6b" } } } };
    for (const card of ["", "dark", "light"]) {
      expect(shown({ based_on: "dark", style }, "light", card).accent).toBe("#1b2a6b");
      const own = shown({ based_on: "windows95", style }, "light", card);
      expect([own.accent ?? "", own["--theme-accent"] ?? ""]).toEqual(["", "initial"]);
    }
  });

  it("keeps the text over the accent of one scheme out of the other's main button", () => {
    const style = { variants: { dark: { tokens: { accent_contrast: "#0a0a0a" } } } };
    // Nothing but colours: a look of any kind tells a theme of the editor by itself.
    const bare = { based_on: "dark", style, screens: undefined } as const;
    for (const card of ["", "dark", "light"]) {
      expect(shown(bare, "dark", card)["--theme-button-text"]).toBe("#0a0a0a");
      expect(shown(bare, "light", card)["--theme-button-text"]).toBeFalsy();
    }
  });

  it("builds on a built-in theme as the core has it, whichever scheme it is opened in", () => {
    const style = { variants: { dark: { tokens: { accent: "#1b2a6b" } } } };
    const base = { ...core, active_variant: "light" };
    const entry = builderThemeEntry("mine", { ...settings, based_on: "dark", style }, base);
    expect(entry.active_variant).toBe("dark");
    expect((entry.variants as Record<string, Record<string, string>>).light.accent).toBe("#1b2a6b");
  });
});

describe("the text over an accent of the theme's own", () => {
  const bases = { dark: DEFAULT_DARK_THEME, windows95: builtinThemes.windows95 };
  const ink = (style: ThemeBuilder["style"], base: "dark" | "windows95", scheme: string) => {
    const builder: ThemeBuilder = { schema_version: 1, theme_api: 2, based_on: base, style };
    const entry = builderThemeEntry("mine", builder, { ...bases[base], key: base });
    const variants = entry.variants as Record<string, Record<string, string>>;
    return (
      variants[scheme].accent_contrast ?? (entry.tokens as Record<string, string>).accent_contrast
    );
  };

  it("reads on it, unless the owner chose another", () => {
    // tests/unit/test_webapp_theme_ink.py expects the same of the server.
    const ocean = { variants: { dark: { tokens: { accent: "#7fd7ff" } } } };
    expect(ink(ocean, "windows95", "dark")).toBe("#03100a");
    expect(ink({ ...ocean, scheme: "dark" }, "windows95", "light")).toBe("#03100a");
    const navy = { tokens: { accent: "#1d3a8a" } };
    expect(ink(navy, "dark", "dark")).toBe("#ffffff");
    expect(ink(navy, "dark", "light")).toBe("#ffffff");
    // The light scheme of this base has an accent of its own, a dark green: it stays.
    const pale = { variants: { dark: { tokens: { accent: "#e5e7eb" } } } };
    expect(ink(pale, "dark", "light")).toBe("#ffffff");
    const chosen = { tokens: { accent: "#7fd7ff", accent_contrast: "#ffffff" } };
    expect(ink(chosen, "windows95", "dark")).toBe("#ffffff");
  });

  it("paints the main button of Windows 95 and ASCII", () => {
    // Their sheets take the accent from --theme-accent; the other bases need no such token.
    const style = { variants: { dark: { tokens: { accent: "#7fd7ff" } } } };
    for (const [key, base] of Object.entries(bases)) {
      const builder: ThemeBuilder = { ...settings, based_on: key as "dark", style };
      const entry = builderThemeEntry("mine", builder, { ...base, key });
      const { dark } = entry.variants as Record<string, Record<string, string>>;
      expect(dark["--theme-accent"]).toBe(key === "dark" ? undefined : "#7fd7ff");
      expect(dark["--theme-button-text"]).toBe(key === "dark" ? undefined : "#03100a");
    }
  });
});
