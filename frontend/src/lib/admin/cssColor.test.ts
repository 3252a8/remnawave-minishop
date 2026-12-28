import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import DARK from "../../../../backend/bot/app/web/themes/dark/theme.json";
import { DEFAULT_THEME_VARIANTS } from "../webapp/previewMock/themes";
import { computedColorHex, LOOK_ACCENTS } from "./cssColor";
import { COLOR_TOKENS } from "./themeEditor";

describe("a theme's colour for the picker", () => {
  it("is HEX whatever way the browser writes it", () => {
    expect(computedColorHex("rgba(255, 255, 255, 0.11)")).toBe("#ffffff1c");
    expect(computedColorHex("rgb(3 16 10 / 50%)")).toBe("#03100a80");
    expect(computedColorHex("rgb(3, 16, 10)")).toBe("#03100a");
    expect(computedColorHex("color(srgb 1 0.5 0 / 0.5)")).toBe("#ff800080");
  });
  it("is nothing for what is no colour", () => {
    for (const text of [
      "",
      "none",
      "color-mix(in srgb, red, blue)",
      "rgb(1)",
      "color(display-p3 1 0 0)",
    ])
      expect(computedColorHex(text), text).toBeNull();
  });
});

describe("where the samples come from", () => {
  const sheet = (key: string) =>
    readFileSync(
      new URL(`../../../../backend/bot/app/web/themes/${key}/style.css`, import.meta.url),
      "utf8"
    );
  /** The variables of the first rule with exactly this selector. */
  const rule = (css: string, selector: string) => css.split(`\n${selector} {`)[1].split("\n}")[0];
  const value = (body: string, name: string) => body.match(new RegExp(`${name}:\\s*([^;]+);`))?.[1];

  it("the accents of the looks are those of their sheets", () => {
    const win95 = sheet("windows95");
    expect(value(rule(win95, ".theme-key-windows95"), "--accent")).toBe(LOOK_ACCENTS.win95.light);
    expect(value(rule(win95, ".theme-key-windows95.theme-variant-dark"), "--accent")).toBe(
      LOOK_ACCENTS.win95.dark
    );
    const ascii = sheet("ascii");
    expect(value(rule(ascii, ".theme-key-ascii"), "--accent")).toBe("var(--ascii-fg)");
  });

  it("the demo's default theme has every colour the server's has", () => {
    for (const scheme of ["dark", "light"] as const) {
      const server = { ...DARK.tokens, ...DARK.variants[scheme] } as Record<string, unknown>;
      const demo = DEFAULT_THEME_VARIANTS[scheme] as Record<string, unknown>;
      expect(COLOR_TOKENS.filter((name) => server[name] && !demo[name])).toEqual([]);
    }
  });
});
