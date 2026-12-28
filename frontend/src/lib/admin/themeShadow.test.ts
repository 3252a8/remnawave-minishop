import { describe, expect, it } from "vitest";

import type { ThemeBuilder } from "$lib/theme/builder";
import { faintShadow } from "./themeShadow";

const base = {
  key: "dark",
  tokens: { bg: "#03070b", text: "#f2f7f4", accent: "#00fe7a", color_scheme: "dark" },
  variants: { light: { bg: "#f7f8fb", text: "#10151b", accent: "#047857", color_scheme: "light" } },
};
const theme = (style: ThemeBuilder["style"]): ThemeBuilder => ({
  schema_version: 1,
  theme_api: 2,
  based_on: "dark",
  style,
});
const cards = (
  shadow: Record<string, unknown>,
  variant: "dark" | "light",
  style: ThemeBuilder["style"] = {}
) =>
  faintShadow(
    theme({ ...style, shape: { shadow } } as ThemeBuilder["style"]),
    base,
    variant,
    "style.shape.shadow"
  );

describe("a shadow that hardly shows", () => {
  it("is a black one over a nearly black background, by default too", () => {
    expect(cards({ y: 8 }, "dark")).toBe("black");
    expect(cards({ y: 8, color: "#000000" }, "dark")).toBe("black");
    expect(cards({ y: 8 }, "light")).toBe("");
  });

  it("goes by the contrast, not by the name of the scheme", () => {
    const tokens = { variants: { dark: { tokens: { bg: "#3a6ea5" } } } };
    expect(cards({ y: 8 }, "dark", tokens)).toBe("");
    expect(cards({ y: 8, color: "#ffffff" }, "light")).toBe("own");
  });

  it("says nothing of another colour or of no shadow", () => {
    expect(cards({ y: 8, color: "accent" }, "dark")).toBe("");
    expect(cards({ y: 8, color: "text" }, "dark")).toBe("");
    expect(cards({}, "dark")).toBe("");
    const buttons = theme({ buttons: { shadow: "card" } });
    expect(faintShadow(buttons, base, "dark", "style.buttons.shadow")).toBe("");
  });
});
