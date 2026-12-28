import { describe, expect, it } from "vitest";
import {
  ASCII_THEME,
  DEFAULT_DARK_THEME,
  LEGACY_LIGHT_THEME,
  WINDOWS_95_THEME,
} from "../webapp/previewMock/themes";
import {
  materializeThemeEntry,
  themeEntryToInlineStyle,
  type ThemeEntry,
} from "../webapp/themeStyle";
import { readsOnMainButton, shopAccentInk } from "./ink";

// tests/unit/test_webapp_theme_ink.py expects the same of the server.
describe("the text over the shop's main colour", () => {
  it("is the theme's own while it reads, else the better of dark and white", () => {
    // The light scheme's white was made for the base's dark green.
    expect(shopAccentInk("#047857", "#ffffff")).toBe("");
    expect(shopAccentInk("#00fe7a", "#ffffff")).toBe("#03100a");
    // The dark scheme's near black over a dark blue of the shop.
    expect(shopAccentInk("#1d4ed8", "#03100a")).toBe("#ffffff");
    expect(shopAccentInk("var(--x)", "#ffffff")).toBe("");
  });

  it("is given to a theme built from settings alone", () => {
    const entry = { tokens: { accent_contrast: "#ffffff" }, looks: { button_fill: "flat" } };
    const style = (theme: ThemeEntry) => themeEntryToInlineStyle(theme, "#00fe7a");
    expect(style(entry)).toContain("--accent-contrast:#03100a");
    // The default theme, with the shop's «Compact home» too, is the core's own.
    for (const looks of [undefined, {}, { home_view: "compact" }])
      expect(style({ ...entry, looks })).not.toContain("#03100a");
    // An accent of the theme's own, or a text over it the owner chose.
    expect(style({ ...entry, use_primary_accent: false })).not.toContain("#03100a");
    const chosen = { ...entry.tokens, "--theme-button-text": "#ffffff" };
    expect(style({ ...entry, tokens: chosen })).not.toContain("#03100a");
  });
});

describe("a shop without a theme of the editor", () => {
  const themes = [DEFAULT_DARK_THEME, LEGACY_LIGHT_THEME, WINDOWS_95_THEME, ASCII_THEME];
  it.each(["#00fe7a", "#1d4ed8", "#ffd400", "#111111"])(
    "keeps the text over the accent of its theme under the shop's %s",
    (primary) => {
      const own = { ...DEFAULT_DARK_THEME, key: "shop-own", names: {} };
      for (const theme of [...themes, own])
        for (const active_variant of ["dark", "light"])
          for (const change of [
            {},
            { use_primary_accent: true },
            { looks: { ...theme.looks, home_view: "compact" } },
          ]) {
            const entry = { ...theme, ...change, active_variant };
            const given = materializeThemeEntry(entry)?.tokens?.accent_contrast;
            const written = themeEntryToInlineStyle(entry, primary).match(
              /--accent-contrast:[^;]+/g
            );
            expect(written).toEqual(given ? [`--accent-contrast:${given}`] : null);
          }
    }
  );
});

describe("the text over the accent on the main button", () => {
  it("reads on what the button is painted with", () => {
    // Windows 95 paints it in its caption's blue, whatever the accent.
    expect(readsOnMainButton("#04080c", "#eaf6ff", "windows95")).toBe(false);
    expect(readsOnMainButton("#ffffff", "#2f49b8", "windows95")).toBe(true);
    // The light scheme of the core — half the accent, half black.
    expect(readsOnMainButton("#101010", "#00fe7a", "dark")).toBe(false);
    expect(readsOnMainButton("#101010", "#ffffff", "dark")).toBe(true);
    // A colour not known here: the owner's choice.
    expect(readsOnMainButton("#101010", undefined, "dark")).toBe(true);
  });
});
