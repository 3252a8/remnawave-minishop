import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { DEFAULT_DARK_THEME } from "$lib/webapp/previewMock/themes";
import { CHECKOUT_THEME_PALETTES, palettesOf } from "./themeEditor";

const surface = readFileSync(
  new URL("../../webapp/checkout/checkout-surface.css", import.meta.url),
  "utf8"
).replace(/\r\n/g, "\n");

/** The custom properties a rule of the windows' palette sets. */
function rule(selector: string): Record<string, string> {
  const start = surface.indexOf(`${selector} {`);
  expect(start, selector).toBeGreaterThanOrEqual(0);
  const body = surface.slice(start, surface.indexOf("}", start));
  return Object.fromEntries(
    [...body.matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value.trim()])
  );
}

const TOKEN_PROPERTY: Record<string, string> = {
  accent: "accent",
  bg: "bg",
  panel: "panel",
  panel_2: "panel-2",
  panel_3: "panel-3",
  text: "text",
  muted: "muted",
  dim: "dim",
  border: "border",
  border_strong: "border-strong",
  accent_contrast: "accent-contrast",
};

describe("the purchase windows' palettes as a theme's colours", () => {
  it("are offered after the core's own in both schemes", () => {
    for (const variant of ["dark", "light"] as const) {
      expect(
        palettesOf(variant)
          .slice(-2)
          .map((palette) => palette.id)
      ).toEqual(["paper", "studio"]);
    }
  });

  it("take the menu along, the core's own palette as the core draws it", () => {
    const css = readFileSync(new URL("../../styles/base.css", import.meta.url), "utf8");
    const emerald = palettesOf("dark").find(({ id }) => id === "emerald")!.tokens;
    expect(css).toContain(`--nav-bg: ${emerald.nav_bg};`);
    expect(css).toContain(`--rail-bg: ${emerald.rail_bg};`);
    const clean = palettesOf("light").find(({ id }) => id === "clean")!.tokens;
    expect([clean.nav_bg, clean.rail_bg]).toEqual([
      "rgba(255, 255, 255, 0.94)",
      "rgba(255, 255, 255, 0.9)",
    ]);
    const nights = palettesOf("dark").map(({ tokens }) => tokens.nav_bg);
    expect(new Set(nights).size).toBe(nights.length);
  });

  it("take the quiet surfaces along, those of the core's own theme", () => {
    for (const [variant, tokens] of [
      ["dark", DEFAULT_DARK_THEME.tokens],
      ["light", DEFAULT_DARK_THEME.variants!.light],
    ] as const)
      for (const palette of palettesOf(variant))
        for (const name of ["hover", "muted", "subtle", "subtle_border"])
          expect(palette.tokens[`surface_${name}`]).toBe(
            (tokens as Record<string, string>)[`surface_${name}`]
          );
  });

  it("are the colours the windows draw", () => {
    for (const variant of ["dark", "light"] as const) {
      for (const palette of CHECKOUT_THEME_PALETTES[variant]) {
        const selector = `${variant === "light" ? ".theme-light " : ""}.checkout.dialog-card[data-palette="${palette.id}"]`;
        const css = rule(selector);
        for (const [token, value] of Object.entries(palette.tokens)) {
          const drawn = css[TOKEN_PROPERTY[token]];
          expect(drawn === "#fff" ? "#ffffff" : drawn, `${selector} ${token}`).toBe(value);
        }
      }
    }
  });
});
