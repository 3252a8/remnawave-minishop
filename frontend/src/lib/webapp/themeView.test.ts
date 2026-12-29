import { describe, expect, it } from "vitest";

import { computeThemeView } from "./themeView.js";

const CATALOG = {
  default_theme: "ocean",
  themes: [
    { key: "ocean", tokens: { color_scheme: "light" }, use_in_admin: false },
    {
      key: "dark",
      active_variant: "light",
      tokens: { color_scheme: "light", bg: "#fff" },
      variants: {
        dark: { color_scheme: "dark", bg: "#03070b" },
        light: { color_scheme: "light", bg: "#fff" },
      },
    },
  ],
};

const BASE = {
  themePreviewDraft: null,
  themePreviewKey: null,
  data: null,
  user: {},
  screen: "app",
  cfgThemesCatalog: CATALOG,
  primaryColor: undefined,
};

describe("computeThemeView", () => {
  it("keeps a file theme's own accent unless a token or the shop colour is requested", () => {
    const theme = { key: "windows95", css_file: "style.css", use_primary_accent: false };
    const style = (overrides = {}) =>
      computeThemeView({
        ...BASE,
        primaryColor: "#00fe7a",
        cfgThemesCatalog: { default_theme: theme.key, themes: [{ ...theme, ...overrides }] },
      }).shellStyle;
    expect(style()).not.toContain("--accent:");
    expect(style({ tokens: { accent: "#345678" } })).toContain("--accent:#345678");
    expect(style({ use_primary_accent: true })).toContain("--accent:#00fe7a");
    // The looks of Windows 95 and ASCII bring the accent as a stylesheet does.
    const look = { css_file: undefined, looks: { surface: "win95" } };
    expect(style(look)).not.toContain("--accent:");
    expect(style({ ...look, use_primary_accent: true })).toContain("--accent:#00fe7a");
    expect(style({ css_file: undefined })).toContain("--accent:#00fe7a");
  });

  it("gives the other scheme no admin colour of one scheme", () => {
    const dark = {
      color_scheme: "dark",
      panel: "#111820",
      admin_surface: "#3a1050",
      admin_chart_fill: "#ff9d00",
    };
    const theme = {
      key: "own",
      active_variant: "dark",
      // The server sends the tokens with the values of the scheme the theme opens in.
      tokens: dark,
      variants: { dark, light: { color_scheme: "light", panel: "#ffffff" } },
    };
    const style = (themePreference: string) =>
      computeThemeView({
        ...BASE,
        screen: "admin",
        themePreference,
        cfgThemesCatalog: { default_theme: "own", themes: [theme] },
      } as Parameters<typeof computeThemeView>[0]).shellStyle;
    expect(style("dark")).toContain("--admin-surface:#3a1050");
    expect(style("light")).toContain("--admin-surface:#ffffff");
    // The first frame came with the dark one's: the chart is told to forget it.
    expect(style("dark")).toContain("--admin-chart-fill:#ff9d00");
    expect(style("light")).toContain("--admin-chart-fill:initial");
  });

  it("uses the catalog default theme on app screens", () => {
    const view = computeThemeView(BASE);
    expect(view.resolvedThemeKey).toBe("ocean");
    expect(view.effectiveThemeEntry?.key).toBe("ocean");
    expect(view.shellToneClass).toBe("theme-light");
    expect(view.toastTheme).toBe("light");
  });

  it("starts in the scheme the administrator opens the theme in", () => {
    for (const [opens, system] of [
      ["dark", "light"],
      ["light", "dark"],
    ]) {
      const view = (themePreference?: string) =>
        computeThemeView({
          ...BASE,
          cfgThemesCatalog: {
            default_theme: "dark",
            themes: [{ ...CATALOG.themes[1], active_variant: opens }],
          },
          systemColorScheme: system,
          themePreference,
        });
      expect(view().effectiveThemeEntry?.active_variant).toBe(opens);
      expect(view().shellToneClass).toBe(`theme-${opens}`);
      // The customer's own choice is over it.
      expect(view(system).shellToneClass).toBe(`theme-${system}`);
      expect(view("auto").shellToneClass).toBe(`theme-${system}`);
    }
  });

  it("uses the dark system variant of the default theme in admin when the active theme opts out", () => {
    const view = computeThemeView({
      ...BASE,
      screen: "admin",
      themePreference: "auto",
      systemColorScheme: "dark",
    });
    expect(view.effectiveThemeEntry?.key).toBe("dark");
    expect(view.effectiveThemeEntry?.active_variant).toBe("dark");
    expect(view.effectiveThemeEntry?.tokens?.bg).toBe("#03070b");
    expect(view.shellToneClass).toBe("theme-dark");
    expect(view.shellThemeClass).toContain("theme-variant-dark");
    expect(view.toastTheme).toBe("dark");
  });

  it("uses the light system variant of the default theme in admin when the active theme opts out", () => {
    const view = computeThemeView({
      ...BASE,
      screen: "admin",
      themePreference: "auto",
      systemColorScheme: "light",
    });
    expect(view.effectiveThemeEntry?.key).toBe("dark");
    expect(view.effectiveThemeEntry?.active_variant).toBe("light");
    expect(view.effectiveThemeEntry?.tokens?.bg).toBe("#fff");
    expect(view.shellToneClass).toBe("theme-light");
    expect(view.shellThemeClass).toContain("theme-variant-light");
    expect(view.toastTheme).toBe("light");
  });

  it("shows the admin in the theme the shop's colours of the default one became", () => {
    const own = { ...CATALOG.themes[1], key: "dark-own", tokens: { bg: "#101820" }, variants: {} };
    const catalog = { ...CATALOG, themes: [...CATALOG.themes, own], admin_theme: "dark-own" };
    const admin = { ...BASE, screen: "admin", cfgThemesCatalog: catalog };
    expect(computeThemeView(admin).effectiveThemeEntry?.key).toBe("dark-own");
    // Deleted since: the core's.
    const gone = { ...CATALOG, admin_theme: "dark-own" };
    expect(computeThemeView({ ...admin, cfgThemesCatalog: gone }).effectiveThemeEntry?.key).toBe(
      "dark"
    );
  });

  it("keeps the active custom theme outside admin", () => {
    const view = computeThemeView({
      ...BASE,
      themePreference: "auto",
      systemColorScheme: "dark",
    });
    expect(view.resolvedThemeKey).toBe("ocean");
    expect(view.effectiveThemeEntry?.key).toBe("ocean");
    expect(view.shellToneClass).toBe("theme-light");
  });

  it("keeps an admin-enabled active custom theme in admin", () => {
    const catalog = {
      ...CATALOG,
      themes: CATALOG.themes.map((theme) =>
        theme.key === "ocean" ? { ...theme, use_in_admin: true } : theme
      ),
    };
    const view = computeThemeView({
      ...BASE,
      cfgThemesCatalog: catalog,
      screen: "admin",
      themePreference: "auto",
      systemColorScheme: "dark",
    });
    expect(view.resolvedThemeKey).toBe("ocean");
    expect(view.effectiveThemeEntry?.key).toBe("ocean");
    expect(view.shellToneClass).toBe("theme-light");
  });

  it("keeps a fallback accent and serializes transparency for CSS-backed themes", () => {
    const view = computeThemeView({
      ...BASE,
      primaryColor: "#39bce0",
      cfgThemesCatalog: {
        default_theme: "liquid-glass",
        themes: [
          {
            key: "liquid-glass",
            css_file: "theme.css",
            tokens: { color_scheme: "dark", transparency: 46 },
          },
        ],
      },
    });

    expect(view.shellStyle).toContain("--accent:#39bce0");
    expect(view.shellStyle).toContain("--theme-transparency:0.46");
  });

  it("honours an allowed preview theme key", () => {
    const view = computeThemeView({
      ...BASE,
      themePreviewKey: "dark",
      data: { user: { is_admin: true } },
      user: { is_admin: true },
    });
    expect(view.resolvedThemeKey).toBe("dark");
    expect(view.effectiveThemeEntry?.key).toBe("dark");
  });

  it.each([null, { user: { is_admin: false } }])(
    "ignores both preview keys and drafts before administrator authentication (%j)",
    (data) => {
      const view = computeThemeView({
        ...BASE,
        data,
        themePreviewKey: "dark",
        themePreviewDraft: { catalog: { default_theme: "dark", themes: [CATALOG.themes[1]] } },
      });
      expect(view).toEqual(computeThemeView({ ...BASE, data }));
    }
  );

  it("draws the theme of the editor's preview in the scheme being edited", () => {
    const view = computeThemeView({
      ...BASE,
      themePreviewKey: "dark",
      themePreviewVariant: "light",
      data: { user: { is_admin: true } },
      user: { is_admin: true },
    });
    expect(view.effectiveThemeEntry?.key).toBe("dark");
    expect(view.effectiveThemeEntry?.active_variant).toBe("light");
    expect(view.shellToneClass).toBe("theme-light");
  });

  it("keeps the legacy light preview link for authenticated administrators", () => {
    const view = computeThemeView({
      ...BASE,
      themePreviewKey: "light",
      data: { user: { is_admin: true } },
      user: { is_admin: true },
    });
    expect(view.resolvedThemeKey).toBe("dark");
    expect(view.effectiveThemeEntry?.active_variant).toBe("light");
    expect(view.shellToneClass).toBe("theme-light");
  });

  it("exposes the referral bonus list mode of the effective theme", () => {
    const view = computeThemeView({
      ...BASE,
      cfgThemesCatalog: {
        default_theme: "ocean",
        themes: [
          {
            key: "ocean",
            tokens: { color_scheme: "dark", referral_bonus_list: "expanded" },
          },
        ],
      },
    });

    expect(view.referralBonusListMode).toBe("expanded");
    expect(computeThemeView(BASE).referralBonusListMode).toBe("plain");
  });

  it("exposes the effective theme Home element visibility map", () => {
    const view = computeThemeView({
      ...BASE,
      cfgThemesCatalog: {
        default_theme: "ocean",
        themes: [
          {
            key: "ocean",
            tokens: {
              color_scheme: "dark",
              home_balance_visibility: "hidden",
              home_tariff_name_visibility: "visible",
            },
          },
        ],
      },
    });

    expect(view.homeElementVisibility.balance).toBe("hidden");
    expect(view.homeElementVisibility.tariffName).toBe("visible");
    expect(view.homeElementVisibility.autoRenew).toBe("auto");
  });

  it("ignores a preview key for non-admin users with a server account", () => {
    const view = computeThemeView({
      ...BASE,
      themePreviewKey: "dark",
      data: { user: { is_admin: false } },
      user: { is_admin: false },
    });
    expect(view.resolvedThemeKey).toBe("ocean");
  });

  it("materializes the explicit mode inside the administrator-selected theme family", () => {
    const catalog = {
      default_theme: "dark",
      themes: [
        {
          key: "dark",
          active_variant: "dark",
          tokens: { color_scheme: "dark", bg: "#03070b" },
          variants: {
            dark: { color_scheme: "dark", bg: "#03070b" },
            light: { color_scheme: "light", bg: "#f7f8fb" },
          },
        },
        { key: "ascii", tokens: { color_scheme: "dark", style_preset: "ascii" } },
      ],
    };
    const view = computeThemeView({
      ...BASE,
      cfgThemesCatalog: catalog,
      themePreference: "light",
      systemColorScheme: "dark",
    });
    expect(view.resolvedThemeKey).toBe("dark");
    expect(view.effectiveThemeEntry?.active_variant).toBe("light");
    expect(view.effectiveThemeEntry?.tokens?.bg).toBe("#f7f8fb");
    expect(view.shellToneClass).toBe("theme-light");
  });

  it("never changes the current theme family when the user changes mode", () => {
    const catalog = {
      default_theme: "ascii",
      themes: [
        {
          key: "dark",
          tokens: { color_scheme: "dark" },
          variants: {
            dark: { color_scheme: "dark" },
            light: { color_scheme: "light" },
          },
        },
        {
          key: "ascii",
          tokens: { color_scheme: "dark", style_preset: "ascii" },
          variants: {
            dark: { color_scheme: "dark" },
            light: { color_scheme: "light" },
          },
        },
      ],
    };
    const view = computeThemeView({
      ...BASE,
      cfgThemesCatalog: catalog,
      themePreference: "light",
      systemColorScheme: "dark",
    });
    expect(view.resolvedThemeKey).toBe("ascii");
    expect(view.effectiveThemeEntry?.active_variant).toBe("light");
    expect(view.shellToneClass).toBe("theme-light");
  });

  it("ignores the stored user mode when selection is disabled by the administrator", () => {
    const catalog = {
      default_theme: "dark",
      themes: [
        {
          key: "dark",
          active_variant: "dark",
          tokens: { color_scheme: "dark", bg: "#03070b" },
          variants: {
            dark: { color_scheme: "dark", bg: "#03070b" },
            light: { color_scheme: "light", bg: "#f7f8fb" },
          },
        },
      ],
    };
    const view = computeThemeView({
      ...BASE,
      cfgThemesCatalog: catalog,
      themePreference: "light",
      systemColorScheme: "light",
      userThemeModeEnabled: false,
    });

    expect(view.userThemeModeEnabled).toBe(false);
    expect(view.effectiveThemeEntry?.active_variant).toBe("dark");
    expect(view.shellToneClass).toBe("theme-dark");
  });
});
