import { describe, expect, it } from "vitest";
import ASCII from "../../../../backend/bot/app/web/themes/ascii/builder.json";
import WINDOWS_95 from "../../../../backend/bot/app/web/themes/windows95/builder.json";
import DARK from "../../../../backend/bot/app/web/themes/dark/theme.json";
import type { ThemeBuilder } from "$lib/theme/builder";
import { BUTTON_TEXT, OWN_ACCENT, builderThemeEntry } from "$lib/theme/builderCompile";
import type { ThemeEntry } from "./appearanceOptions";
import { COLOR_TOKENS } from "./themeEditor";
import { TAKEN_SECTIONS, resetSection, sectionDiffers, takeSection } from "./themeSection";

const dark = DARK as unknown as ThemeEntry;
const ascii = builderThemeEntry("ascii", ASCII as unknown as ThemeBuilder, {}) as ThemeEntry;
const windows95 = builderThemeEntry(
  "windows95",
  WINDOWS_95 as unknown as ThemeBuilder,
  {}
) as ThemeEntry;
const themes = [dark, ascii, windows95];
const theme = (value: Partial<ThemeBuilder>): ThemeBuilder => ({
  schema_version: 1,
  theme_api: 2,
  based_on: "dark",
  ...value,
});
const tokens = (builder: ThemeBuilder, key: string, scheme: "dark" | "light") => {
  const base = themes.find((entry) => entry.key === builder.based_on);
  const entry = builderThemeEntry(key, builder, base) as Record<string, unknown>;
  return {
    ...(entry.tokens as object),
    ...(entry.variants as Record<string, object>)[scheme],
  } as Record<string, string>;
};

describe("a section of the theme editor", () => {
  const mixed = theme({
    style: {
      tokens: { accent: "#ff0000", font_logo: "Lobster", home_logo_scale_mobile: 150 },
      variants: { dark: { tokens: { bg: "#111111", shadow_strong: "none" } } },
    },
  });

  it("owns its tokens: the logo's size and a font are not colours", () => {
    expect(sectionDiffers(mixed, "home")).toBe(true);
    expect(sectionDiffers(mixed, "type")).toBe(true);
    expect(sectionDiffers(mixed, "shape")).toBe(true);
    expect(sectionDiffers(mixed, "nav")).toBe(false);
    const plain = resetSection(mixed, "colors");
    expect(plain.style).toEqual({
      tokens: { font_logo: "Lobster", home_logo_scale_mobile: 150 },
      variants: { dark: { tokens: { shadow_strong: "none" } } },
    });
    expect(sectionDiffers(plain, "colors")).toBe(false);
  });

  it("takes the colours as the other theme draws them, whatever its base", () => {
    for (const source of [
      { key: "ascii", builder: theme({ based_on: "ascii" }) },
      { key: "own", builder: theme({ style: { tokens: { panel: "#222222" } } }) },
    ]) {
      const taken = takeSection(mixed, source, "colors", themes);
      for (const scheme of ["dark", "light"] as const) {
        const want = tokens(source.builder, source.key, scheme);
        const got = tokens(taken, "mine", scheme);
        for (const name of COLOR_TOKENS)
          if (want[name] !== undefined) expect(got[name], `${scheme} ${name}`).toBe(want[name]);
      }
      // The rest of the draft is where it was.
      expect(taken.style?.tokens).toEqual({ font_logo: "Lobster", home_logo_scale_mobile: 150 });
      expect(taken.style?.variants?.dark?.tokens).toMatchObject({ shadow_strong: "none" });
    }
    // Back to a theme without the admin's own colours: the admin follows the cabinet again.
    const draft = theme({ based_on: "ascii" });
    const taken = takeSection(draft, { key: "dark", builder: theme({}) }, "colors", themes);
    const drawn = tokens(taken, "mine", "dark");
    expect(drawn.admin_bg).toBe(drawn.bg);
  });

  it("takes the text over the accent the other theme names, also where it is the base's own", () => {
    const colours = { accent: "#4a8cf0", accent_contrast: "#ffffff" };
    const source = theme({
      style: { variants: { dark: { tokens: colours }, light: { tokens: colours } } },
    });
    for (const based_on of ["dark", "windows95", "ascii"] as const) {
      const taken = takeSection(
        theme({ based_on }),
        { key: "own", builder: source },
        "colors",
        themes
      );
      for (const scheme of ["dark", "light"] as const)
        expect(tokens(taken, "mine", scheme), `${based_on} ${scheme}`).toMatchObject(colours);
    }
  });

  it("takes the tone of a scheme along: a moved theme may have a dark one in the light", () => {
    const light = { color_scheme: "dark", bg: "#6d827f" };
    const dusky = theme({ migrated_css: true, style: { variants: { light: { tokens: light } } } });
    const taken = takeSection(theme({}), { key: "dusky", builder: dusky }, "colors", themes);
    expect(tokens(taken, "mine", "light")).toMatchObject(light);
    const back = takeSection(dusky, { key: "own", builder: theme({}) }, "colors", themes);
    expect(tokens(back, "mine", "light").color_scheme).toBe("light");
  });

  it("takes from a theme of one scheme the colours of that scheme", () => {
    const only = theme({
      style: { schemes: ["dark"], variants: { dark: { tokens: { bg: "#333333" } } } },
    });
    const draft = theme({ style: { variants: { light: { tokens: { bg: "#eeeeee" } } } } });
    const taken = takeSection(draft, { key: "only", builder: only }, "colors", themes);
    expect(taken.style).toEqual({
      variants: { light: { tokens: { bg: "#eeeeee" } }, dark: { tokens: { bg: "#333333" } } },
    });
  });

  it("leaves the scheme the other theme does not have as it was drawn", () => {
    const only = theme({
      style: { schemes: ["dark"], variants: { dark: { tokens: { accent: "#22cc88" } } } },
    });
    // The colours a theme has in both schemes stand in the common bag.
    const draft = theme({
      style: {
        tokens: { accent: "#ff00aa", text: "#123456" },
        variants: { light: { tokens: { text: "#654321" } } },
      },
    });
    const taken = takeSection(draft, { key: "only", builder: only }, "colors", themes);
    expect(tokens(taken, "mine", "light")).toEqual(tokens(draft, "mine", "light"));
    expect(tokens(taken, "mine", "dark").accent).toBe("#22cc88");
  });

  it("takes one section and leaves the others", () => {
    const source = theme({
      style: { motion: "none", background: { kind: "gradient" } as never },
      effects: [{ kind: "snow" } as never],
      screens: {
        cabinet: {
          nav: { phone: { format: "fab" } },
          devices: { blocks: [] },
          plugins: { home: { hidden: ["x"] } } as never,
        },
      },
    });
    const draft = theme({
      style: { motion: "subtle" },
      screens: { cabinet: { nav: { phone: { format: "seg" } }, home: { align: "center" } } },
    });
    const take = (section: (typeof TAKEN_SECTIONS)[number]) =>
      takeSection(draft, { key: "own", builder: source }, section, themes);
    expect(take("nav").screens?.cabinet).toEqual({
      nav: { phone: { format: "fab" } },
      home: { align: "center" },
    });
    expect(take("backdrop")).toMatchObject({
      effects: [{ kind: "snow" }],
      style: { motion: "subtle", background: { kind: "gradient" } },
    });
    // What the other theme leaves to the core is the core's again.
    expect(take("home").screens?.cabinet).toEqual({
      nav: { phone: { format: "seg" } },
      plugins: { home: { hidden: ["x"] } },
    });
  });
});

describe("colours taken over those of a shop moved from the older core", () => {
  it("are drawn as in any theme of the editor", () => {
    // settings_move.py: the accent and the text over it stay as the shop had them.
    const kept = { [OWN_ACCENT]: "initial", [BUTTON_TEXT]: "initial" };
    const colours = { accent: "#0000aa", accent_contrast: "#ffffff", ...kept };
    const moved = theme({
      based_on: "windows95",
      style: { variants: { dark: { tokens: colours }, light: { tokens: colours } } },
    });
    const drawn = (builder: ThemeBuilder) => tokens(builder, "mine", "dark");
    expect(drawn(moved)).toMatchObject(colours);
    const ocean = theme({ style: { variants: { dark: { tokens: { accent: "#7fd7ff" } } } } });
    const taken = takeSection(moved, { key: "ocean", builder: ocean }, "colors", themes);
    expect(drawn(taken)[OWN_ACCENT]).toBe("#7fd7ff");
    expect(drawn(taken)[BUTTON_TEXT]).not.toBe("initial");
  });
});
