import { describe, expect, it } from "vitest";
import { lookSheetCss, THEME_SHEETS } from "../../../scripts/look-sheets.mjs";
import {
  lookStyleSheetHref,
  THEME_INHERITED_LOOKS,
  THEME_LOOKS,
  THEME_SHELL_ATTRIBUTES,
  THEME_SHELL_SETTINGS,
  themeLookStyleSheets,
  themeShellAttributes,
  themeStyleChoice,
} from "./looks";

describe("theme looks", () => {
  it("draws the default of every setting with the core's own styles", () => {
    for (const spec of [...Object.values(THEME_LOOKS), ...Object.values(THEME_SHELL_SETTINGS)]) {
      expect(Object.keys(spec.values)).toContain(spec.default);
      expect(spec.attribute).toMatch(/^data-[a-z-]+$/);
    }
    expect(new Set(THEME_SHELL_ATTRIBUTES).size).toBe(THEME_SHELL_ATTRIBUTES.length);
  });

  it("puts nothing on the shell of a theme without settings", () => {
    expect(themeShellAttributes({ key: "dark", tokens: {} })).toEqual({});
    expect(themeShellAttributes(null)).toEqual({});
    expect(themeLookStyleSheets({ key: "ocean", css_file: "style.css" })).toEqual([]);
  });

  it("turns a theme's choice into attributes and keeps only known values", () => {
    const entry = {
      looks: {
        surface: "win95",
        background: "dots",
        density: "compact",
        motion: "warp",
        glow: "on",
      },
    };
    expect(themeStyleChoice(entry)).toEqual({
      surface: "win95",
      background: "dots",
      density: "compact",
    });
    expect(themeShellAttributes(entry)).toEqual({
      "data-look-surface": "win95",
      "data-look-background": "dots",
      "data-density": "compact",
    });
    expect(themeLookStyleSheets(entry)).toEqual(["win95"]);
    expect(lookStyleSheetHref("win95", "abc123")).toBe("/webapp-looks/win95.css?v=abc123");
    expect(lookStyleSheetHref("ascii")).toBe("/webapp-looks/ascii.css");
  });

  it("has a style sheet for every look that needs one, and each is gated by its attribute", async () => {
    expect(Object.keys(THEME_SHEETS).sort()).toEqual([...THEME_INHERITED_LOOKS].sort());
    for (const name of THEME_INHERITED_LOOKS) {
      expect(Object.keys(THEME_LOOKS.surface.values)).toContain(name);
      const css = (await lookSheetCss(name))!
        .replace(/\/\*[\s\S]*?\*\//g, "")
        .replace(/@import[^;]+;/g, "");
      // Every selector of the sheet names the look's attribute (inside @media too):
      // on the shell, or `body:has(...)` for windows portalled out of it.
      const selectors = [...css.matchAll(/(?:^|[{}])\s*([^{}@]+?)\s*\{/g)]
        .map((match) => match[1])
        .filter((prelude) => !/^(from|to|\d+%)/.test(prelude.trim()));
      expect(selectors.length).toBeGreaterThan(100);
      const ungated = selectors
        .flatMap((prelude) => prelude.split(/,(?![^(]*\))/))
        .map((selector) => selector.trim())
        .filter((selector) => !selector.includes(`[data-look-surface="${name}"]`));
      expect(ungated).toEqual([]);
    }
  });
});
