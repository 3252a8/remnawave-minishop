import { describe, expect, it } from "vitest";

import { againstBase, withSchemes } from "./themeEditor";
import { sectionDiffers, sectionKeys } from "./themeSection";
import type { ThemeBuilder } from "$lib/theme/builder";
import { compiledBuilderFields, compiledLayout } from "$lib/theme/builderCompile";
import {
  commonBoundsOf,
  commonSpacingShown,
  innerSteps,
  ownSpacingOf,
  screenSpacingValue,
  spacingSteps,
  withCommonSpacing,
  withInner,
  withOwnSpacing,
} from "./themeSpacing";

const theme = (style: ThemeBuilder["style"]): ThemeBuilder => ({
  schema_version: 1,
  theme_api: 2,
  style,
});

describe("the sections of the theme editor", () => {
  it("say that haptics and rolling numbers differ, so they can be put back", () => {
    expect(sectionDiffers(theme({}), "motion")).toBe(false);
    expect(sectionDiffers(theme({ haptics: "heavy" }), "motion")).toBe(true);
    expect(sectionDiffers(theme({ animate_values: "off" }), "motion")).toBe(true);
  });

  it("write the core's own look over a base that draws another", () => {
    // «Plain» over Windows 95 is a choice of its own, not the base.
    expect(againstBase("plain", "win95")).toBe("plain");
    expect(againstBase("win95", "win95")).toBeUndefined();
    expect(againstBase("plain", "plain")).toBeUndefined();
  });
});

describe("the spacing of every screen and the step inside the blocks", () => {
  const base: ThemeBuilder = { schema_version: 1, theme_api: 2, based_on: "dark" };

  it.each([
    [3, "compact"],
    [5, "relaxed"],
  ] as const)("the step %i px is the shell's density «%s»; 4 is the core's", (inner, density) => {
    expect(compiledBuilderFields({ ...base, style: { spacing: { inner } } }).looks).toEqual({
      density,
    });
    expect(compiledBuilderFields({ ...base, style: { spacing: { inner: 4 } } }).looks).toEqual({
      density: "regular",
    });
  });

  it("a screen's spacing stays its own; the common one reaches the others", () => {
    const builder: ThemeBuilder = {
      ...base,
      style: { spacing: { gap: 20 } },
      screens: { cabinet: { devices: { spacing: { pad: 8 } } } },
    };
    expect(ownSpacingOf(builder, "devices")).toEqual({ pad: 8 });
    expect(ownSpacingOf(builder, "home")).toBeUndefined();
    expect(screenSpacingValue(builder, "home", "gap")).toBe(20);
    const layout = compiledLayout(builder) as Record<string, { spacing?: unknown }>;
    expect(layout.devices.spacing).toEqual({ gap: 20, pad: 8 });
    expect(layout.home.spacing).toEqual({ gap: 20 });
    // Own spacing on: the screen starts from what it draws; off: the common again.
    const own = withOwnSpacing(builder, "home", true);
    expect(ownSpacingOf(own, "home")).toEqual({ gap: 20, pad: 10, top: 0 });
    expect(ownSpacingOf(withOwnSpacing(own, "home", false), "home")).toBeUndefined();
  });
});

describe("one scheme for a while and back to both", () => {
  const base: ThemeBuilder = { schema_version: 1, theme_api: 2, based_on: "dark" };

  it("one scheme opens in it; back to both opens where the base does", () => {
    const light = withSchemes(base, "light");
    expect(light.style).toEqual({ schemes: ["light"], scheme: "light" });
    expect(withSchemes(light, "both", base).style).toBeUndefined();
    expect(withSchemes(withSchemes(base, "dark"), "both").style).toBeUndefined();
  });

  it("back to both opens where the saved theme of both schemes does", () => {
    const saved: ThemeBuilder = { ...base, style: { scheme: "light" } };
    expect(withSchemes(withSchemes(saved, "dark"), "both", saved).style).toEqual({
      scheme: "light",
    });
    // A saved theme of one scheme leaves no default behind.
    const one = withSchemes(base, "light");
    expect(withSchemes(one, "both", one).style).toBeUndefined();
  });
});

describe("the sliders of the spacing stand on the core's value", () => {
  const base: ThemeBuilder = { schema_version: 1, theme_api: 2, based_on: "dark" };
  const core = (text: string) => `${text} · core`;

  it("run from the least to the most, the core's point named and no step of its own", () => {
    // A value of a theme between the stops is one of them.
    expect(spacingSteps(commonBoundsOf("gap"), 13, core)).toContainEqual({
      value: "13",
      label: "13 px",
    });
    const stops = spacingSteps(commonBoundsOf("gap"), 12, core);
    expect(stops[0]).toEqual({ value: "0", label: "0 px" });
    expect(stops.at(-1)).toEqual({ value: "40", label: "40 px" });
    expect(stops.filter((stop) => stop.label).map((stop) => stop.label)).toEqual([
      "0 px",
      "12 px · core",
      "40 px",
    ]);
    expect(stops.some((stop) => stop.value === "")).toBe(false);
    expect(innerSteps(core).map((stop) => stop.label)).toEqual(["3 px", "4 px · core", "5 px"]);
  });

  it("unset, stand on the core's value; the core's point takes the field out", () => {
    expect(commonSpacingShown(base, "gap")).toBe(12);
    expect(commonSpacingShown(base, "pad")).toBe(10);
    expect(commonSpacingShown(base, "top")).toBe(0);
    const set = withCommonSpacing(base, "gap", 24);
    expect(set.style?.spacing).toEqual({ gap: 24 });
    expect(withCommonSpacing(set, "gap", 12).style).toBeUndefined();
    expect(withCommonSpacing(set, "gap", undefined).style).toBeUndefined();
    expect(withInner(withInner(base, 5), 4).style).toBeUndefined();
    // The home's own core is 10: chosen in common, every screen draws 10.
    expect(compiledLayout(withCommonSpacing(base, "gap", 10))).toMatchObject({
      home: { spacing: { gap: 10 } },
      devices: { spacing: { gap: 10 } },
    });
  });
});

describe("the tokens each section owns", () => {
  const draft = {
    schema_version: 1,
    theme_api: 2,
    style: {
      tokens: { accent: "#ff0000", font_sans: "Lobster", transparency: 40, home_logo_scale: "1.2" },
      schemes: ["light"],
      scheme: "light",
    },
  } as unknown as ThemeBuilder;

  it("marks and resets a font, the logo and the transparency where they are set", () => {
    expect(sectionKeys(draft, "type")).toContain("style.tokens.font_sans");
    expect(sectionKeys(draft, "home")).toContain("style.tokens.home_logo_scale");
    expect(sectionKeys(draft, "css")).toEqual(["style.tokens.transparency"]);
    expect(sectionDiffers(draft, "type")).toBe(true);
    expect(sectionDiffers(draft, "surface")).toBe(false);
    const colours = sectionKeys(draft, "colors");
    expect(colours).toContain("style.tokens.accent");
    expect(colours).not.toContain("style.tokens.font_sans");
    // One scheme chosen goes back whole: with the scheme the theme opens in.
    expect(colours).toEqual(expect.arrayContaining(["style.schemes", "style.scheme"]));
  });
});
