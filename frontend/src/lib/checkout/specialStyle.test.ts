import { describe, expect, it } from "vitest";
import builtins from "./builtinLayouts.generated.json";
import cases from "./windowStyleCases.json";
import motionCases from "./windowMotionCases.json";
import { builtinCheckoutLayout } from "./builtins";
import {
  CHECKOUT_SCENARIOS,
  type CheckoutHaptics,
  type CheckoutLayout,
  type CheckoutMotion,
} from "./layout";
import { normalizeCheckoutLayout, resolveCheckoutScenario } from "./resolve";
import {
  resolveWindowHaptics,
  resolveWindowMotion,
  resolveWindowStyle,
  resolveWindowValueAnimation,
  specialStyleOf,
  type CheckoutScreenStyle,
  type CheckoutSpecialStyle,
  type CheckoutThemeStyle,
} from "./specialStyle";
import { checkoutCardAttributes } from "../../webapp/checkout/checkoutCard";

const layouts = Object.values(builtins as Record<string, unknown>).map(
  (raw) => normalizeCheckoutLayout(raw) as CheckoutLayout
);
const byKey = (key: string) => layouts.find((layout) => layout.key === key) as CheckoutLayout;

/** How a window of schema 1 drew a screen: every look from the template, nothing from the theme. */
function schemaOneAttributes(
  layout: CheckoutLayout,
  scenario: (typeof CHECKOUT_SCENARIOS)[number]
) {
  const override = layout.scenarios[scenario] || {};
  const resolved = resolveCheckoutScenario(layout, scenario, null);
  return checkoutCardAttributes(
    {
      ...resolved,
      surface: { ...layout.surface, ...override.surface },
      typography: { ...layout.typography, ...override.typography },
      density: override.density || layout.density,
      motion: override.motion || layout.motion,
    },
    "phone"
  );
}

describe("where the purchase window takes its look from", () => {
  it("answers the table of cases", () => {
    for (const item of cases.cases)
      expect(
        resolveWindowStyle({
          special: item.special as CheckoutSpecialStyle,
          screen: item.screen as CheckoutScreenStyle | null,
          theme: item.theme as CheckoutThemeStyle | null,
        }),
        item.name
      ).toEqual(item.expect);
  });

  it("gives the built-ins their style: the poster and the prism a special one", () => {
    for (const key of ["classic", "steps", "compact", "showcase"])
      expect(byKey(key).special_style, key).toEqual({ enabled: false });
    expect(byKey("poster").special_style).toMatchObject({
      enabled: true,
      palette: "paper",
      radius: 0,
    });
    expect(byKey("prism").special_style).toMatchObject({
      enabled: true,
      palette: "studio",
      tiles: "glass",
    });
    // What the server sends is what its fields say.
    for (const layout of layouts)
      expect(specialStyleOf(layout), layout.key).toEqual(layout.special_style);
  });

  it("draws every built-in and every copy of schema 1 as before, on all six screens", () => {
    const poster = byKey("poster");
    const copies: CheckoutLayout[] = [
      ...layouts,
      // A copy of the poster that took the theme's palette back.
      { ...poster, key: "poster-own", surface: { ...poster.surface, palette: "theme" } },
      // A copy of classic with lines and a compact window, and without its own look.
      {
        ...byKey("classic"),
        key: "lined",
        surface: { ...byKey("classic").surface, edges: "lines" },
        density: "compact",
      },
      { ...byKey("steps"), key: "plain" },
      // A screen with its own look, as schema 1 allowed.
      {
        ...byKey("showcase"),
        key: "own-screen",
        scenarios: {
          renewal: {
            surface: { palette: "paper", corners: "square" },
            typography: { title_font: "serif" },
            density: "relaxed",
          },
        },
      },
    ];
    for (const layout of copies) {
      // Read as a copy of schema 1 comes: without the block.
      const read = normalizeCheckoutLayout({
        ...layout,
        special_style: undefined,
        schema_version: 1,
      });
      for (const scenario of CHECKOUT_SCENARIOS)
        expect(
          checkoutCardAttributes(
            resolveCheckoutScenario(read as CheckoutLayout, scenario, null),
            "phone"
          ),
          `${layout.key} ${scenario}`
        ).toEqual(schemaOneAttributes(layout, scenario));
    }
  });

  it("keeps the template's haptics and its smoothness until the theme has its own", () => {
    const classic = resolveCheckoutScenario(byKey("classic"), "first_purchase", null);
    expect(classic.haptics).toBe("off");
    const themed = resolveCheckoutScenario(byKey("classic"), "first_purchase", { motion: "none" });
    expect(themed.haptics).toBe("off");
    expect(themed.motion).toBe("none");
    expect(resolveWindowMotion("subtle", {})).toBe("subtle");
    // The theme's look reaches a template without a style of its own, not the poster's.
    const lined = { surface: "lines", tiles: "glass" };
    expect(resolveCheckoutScenario(byKey("classic"), "renewal", lined).surface.edges).toBe("lines");
    expect(resolveCheckoutScenario(byKey("poster"), "renewal", lined).surface).toMatchObject({
      edges: "lines",
      palette: "paper",
      tiles: "glass",
    });
    expect(
      resolveCheckoutScenario(byKey("prism"), "renewal", { surface: "plain" }).surface.edges
    ).toBe("lines");
  });
});

describe("how the window moves and answers", () => {
  type MotionCase = {
    name: string;
    template: { motion: CheckoutMotion; haptics: CheckoutHaptics; animate_values: boolean };
    theme: CheckoutThemeStyle | null;
    expect: { motion: string; haptics: string; animate_values: boolean };
  };
  it.each(motionCases.cases as MotionCase[])("$name", ({ template, theme, expect: want }) => {
    expect({
      motion: resolveWindowMotion(template.motion, theme),
      haptics: resolveWindowHaptics(template.haptics, theme),
      animate_values: resolveWindowValueAnimation(template.animate_values, theme),
    }).toEqual(want);
  });

  it("leaves the classic template without vibration when no theme sets it", () => {
    const classic = builtinCheckoutLayout("classic")!;
    expect(resolveCheckoutScenario(classic, "first_purchase", null).haptics).toBe("off");
    expect(resolveCheckoutScenario(classic, "first_purchase", { haptics: "medium" }).haptics).toBe(
      "medium"
    );
  });
});
