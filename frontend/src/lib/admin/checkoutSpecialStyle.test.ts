import { describe, expect, it } from "vitest";
import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import { resolveCheckoutScenario } from "$lib/checkout/resolve";
import { dropScreenStyle, editSpecialStyle, openTemplate } from "./checkoutEdits";
import { hasLegacyScreenStyle } from "./checkoutScreens";

describe("the special style in the template editor", () => {
  it("writes the block and the fields of schema 1 follow it", () => {
    const classic = openTemplate(builtinCheckoutLayout("classic")!);
    const special = editSpecialStyle(classic, { enabled: true, palette: "paper", radius: 0 });
    expect(special.layout.special_style).toEqual({ enabled: true, palette: "paper", radius: 0 });
    expect(special.layout.surface).toMatchObject({ palette: "paper", corners: "square" });
    expect(
      resolveCheckoutScenario(special.layout, "renewal", { surface: "lines" }).surface
    ).toMatchObject({
      palette: "paper",
      corners: "square",
      edges: "lines",
    });
    // Off, the window is the theme's; the differences wait for it to be on again.
    const off = editSpecialStyle(special, { ...special.layout.special_style, enabled: false });
    expect(off.layout.surface).toMatchObject({ palette: "theme", corners: "theme" });
    expect(off.layout.special_style).toEqual({ enabled: false, palette: "paper", radius: 0 });
  });

  it("drops a screen's own look of schema 1", () => {
    const poster = builtinCheckoutLayout("poster")!;
    const old = openTemplate({
      ...poster,
      scenarios: { ...poster.scenarios, gift: { ...poster.scenarios.gift, density: "relaxed" } },
    });
    expect(hasLegacyScreenStyle(old.layout, "gift")).toBe(true);
    const dropped = dropScreenStyle(old, "gift");
    expect(hasLegacyScreenStyle(dropped.layout, "gift")).toBe(false);
    expect(hasLegacyScreenStyle(dropped.layout, "first_purchase")).toBe(false);
    expect(resolveCheckoutScenario(dropped.layout, "gift", null).density).toBe("regular");
  });
});
