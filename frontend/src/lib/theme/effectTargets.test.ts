import { describe, expect, it } from "vitest";
import { effectParts, type ThemeEffectPart } from "./effectTargets";
import { THEME_PARTS, type ThemePartSpec } from "./parts";

describe("the parts a theme's JavaScript may lay a layer over", () => {
  it("opens the shell, the menu as a whole and the cards", () => {
    const open: ThemeEffectPart[] = ["shell", "nav", "home.subscription", "settings.group"];
    expect(effectParts()).toEqual(expect.arrayContaining(open));
  });

  it("keeps fields, windows, small parts and the purchase out", () => {
    for (const name of effectParts()) {
      const spec: ThemePartSpec = THEME_PARTS[name];
      expect(["primitive", "checkout"], name).not.toContain(spec.group);
    }
    expect(effectParts()).not.toContain("nav.item");
  });
});
