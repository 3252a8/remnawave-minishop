import { describe, expect, it } from "vitest";

import { builtinCheckoutLayout } from "$lib/checkout/builtins.js";
import type { CheckoutLayout } from "$lib/checkout/layout.js";
import { pictureAccent } from "$lib/appearance/art/pictures.js";
import { resolveCheckoutScenario } from "$lib/checkout/resolve.js";
import { colouredTariffs, paletteAccent } from "./checkoutAccent.js";

const tariff = (accent = "", image = "") => ({ key: "plus", accent, image });
const look = (key: string, change: Partial<CheckoutLayout> = {}) =>
  resolveCheckoutScenario({ ...builtinCheckoutLayout(key)!, ...change }, "first_purchase");
const colour = (one: ReturnType<typeof tariff>, window: ReturnType<typeof look>) =>
  colouredTariffs([one], window, "dark")[0].accent;

describe("the colour of a tariff in a window", () => {
  const prism = look("prism");
  const crystal = "builtin:crystal";

  it("is its own, then its picture's, then the one of the print", () => {
    expect(colour(tariff("#ff8800", crystal), prism)).toBe("#ff8800");
    expect(colour(tariff("", crystal), prism)).toBe(pictureAccent(crystal, "dark"));
    expect(colour(tariff("", "/files/logo.webp"), prism)).toBe(paletteAccent(prism));
    expect(paletteAccent(prism)).toBe("#8d7bff");
    expect(paletteAccent(look("poster"))).toBe("#7fb2ff");
  });

  it("is not of a picture nobody sees", () => {
    // The window's style is its block: the surface goes with Prism's special style.
    const tabs = look("compact", {
      surface: prism.surface,
      special_style: builtinCheckoutLayout("prism")!.special_style,
    });
    expect(colour(tariff("", crystal), tabs)).toBe("#8d7bff");
  });

  it("is of the picture that stands for the whole screen", () => {
    const gift = look("prism", { picture: "builtin:gift", blocks: look("compact").blocks });
    expect(colour(tariff(), gift)).toBe(pictureAccent("builtin:gift", "dark"));
  });

  it("is left to the theme where nothing says another", () => {
    expect(paletteAccent(look("showcase"))).toBe("");
    expect(colour(tariff(), look("showcase"))).toBe("");
  });
});
