import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "./builder";
import { builderThemeEntry } from "./builderCompile";
import { forkThemeCss, packageThemeEntry, shortThemeDescriptor } from "./builderPackage";

// In step with tests/unit/test_theme_author_package.py.
const base = {
  key: "dark",
  tokens: { bg: "#000", danger: "#f00" },
  variants: { dark: { bg: "#000", accent: "#0f0" }, light: { bg: "#fff" } },
  looks: { surface: "win95" },
};
const builder: ThemeBuilder = {
  schema_version: 1,
  theme_api: 2,
  based_on: "dark",
  name: "Night",
  custom_css: true,
  style: { variants: { dark: { tokens: { accent: "#123456" } } } },
  screens: { cabinet: { nav: { phone: { format: "seg" } } } },
};

describe("theme.json of a package with settings", () => {
  it("is short, and gives the entry the editor showed", () => {
    const entry = builderThemeEntry("night", builder, base);
    const short = shortThemeDescriptor(entry, builder, base);
    expect(short).toEqual({
      key: "night",
      names: { ru: "Night", en: "Night" },
      css_file: "style.css",
    });
    expect(packageThemeEntry(short, builder, base)).toEqual(entry);
  });

  it("lets an edit of builder.json show and keeps what theme.json sets", () => {
    const edited = structuredClone(builder);
    edited.style!.variants!.dark!.tokens = { accent: "#ff00aa", bg: "#010203" };
    const entry = packageThemeEntry({ key: "night", tokens: { danger: "#900" } }, edited, base);
    expect(entry).toMatchObject({
      tokens: { danger: "#900", bg: "#000" },
      variants: { dark: { accent: "#ff00aa", bg: "#010203" }, light: { bg: "#fff" } },
      looks: { surface: "win95", nav: "seg" },
    });
    expect(shortThemeDescriptor(entry, edited, base)).toMatchObject({ tokens: { danger: "#900" } });
  });

  it("keeps a colour of the whole theme that puts the schemes of the base out", () => {
    const plain = { ...builder, style: {} };
    for (const written of [
      { tokens: { bg: "#000" } },
      { tokens: { bg: "#111" }, variants: { dark: {}, light: { bg: "#fff" } } },
    ]) {
      const entry = packageThemeEntry({ key: "night", ...written }, plain, base);
      const short = shortThemeDescriptor(entry, plain, base);
      expect(packageThemeEntry(short, plain, base)).toEqual(entry);
    }
  });

  it("does not add a scheme to a theme.json that names its own", () => {
    const entry = packageThemeEntry(
      { key: "night", variants: { dark: { bg: "#111" } } },
      { ...builder, style: {} },
      base
    );
    expect(Object.keys(entry.variants as object)).toEqual(["dark"]);
  });

  it("renames the key in the sheet and moves its addresses to the root", () => {
    const css =
      'html.theme-key-night a { src: url("../img/a.svg") } .theme-key-nightly b { fill: url(#x) }';
    expect(forkThemeCss(css, "night", "mine", "css/theme.css")).toBe(
      'html.theme-key-mine a { src: url("img/a.svg") } .theme-key-nightly b { fill: url(#x) }'
    );
  });
});
