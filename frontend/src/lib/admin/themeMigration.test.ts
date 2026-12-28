import { describe, expect, it } from "vitest";
import {
  editedAssets,
  migrationItems,
  migrationName,
  migrationSection,
  rebasedSheet,
  revisionAssets,
  withBackdropPicture,
  withRoleFont,
  type MigrationItem,
} from "./themeMigration";

const item = (code: MigrationItem["code"], section = "general"): MigrationItem => ({
  code,
  section,
  count: 1,
  selectors: [],
  files: [],
  name: "",
  description: "",
  similar_effect: false,
});

describe("moving a theme of the older format into the editor", () => {
  it("names the new theme apart from the shop's themes", () => {
    const name = (n: number) => (n === 1 ? "Aurora (editor)" : `Aurora (editor ${n})`);
    expect(migrationName(name, ["Aurora"])).toBe("Aurora (editor)");
    expect(migrationName(name, ["Aurora", "aurora (Editor)"])).toBe("Aurora (editor 2)");
  });

  it("points the moved sheet's addresses into the package's revision", () => {
    const base = revisionAssets("aurora-builder", "abc");
    expect(base).toBe("/webapp-theme-assets/aurora-builder/revisions/abc/");
    expect(rebasedSheet('a{background:url("img/sky.webp")} b{background:url(data:x)}', base)).toBe(
      'a{background:url("/webapp-theme-assets/aurora-builder/revisions/abc/img/sky.webp")} b{background:url(data:x)}'
    );
    expect(rebasedSheet("a{mask:url(#m)} b{src:url(/fonts/x.woff2)}", base)).toBe(
      "a{mask:url(#m)} b{src:url(/fonts/x.woff2)}"
    );
  });

  it("finds the files of a sheet wherever the theme's package is", () => {
    const own =
      "@font-face{src:url( './fonts/a.woff2' )} a{background:image-set('i/a.webp' 1x, \"i/b.webp\" type('image/webp') 2x)}";
    const server = editedAssets({ key: "my", digest: "d1" });
    expect(rebasedSheet(own, server)).toBe(
      "@font-face{src:url('/webapp-theme-assets/my/revisions/d1/./fonts/a.woff2')} a{background:image-set('/webapp-theme-assets/my/revisions/d1/i/a.webp' 1x, \"/webapp-theme-assets/my/revisions/d1/i/b.webp\" type('image/webp') 2x)}"
    );
    const demo = editedAssets({
      key: "my",
      digest: "1",
      asset_urls: { "fonts/a.woff2": "data:f" },
    });
    expect(rebasedSheet("a{src:url('./fonts/a.woff2?x#iefix')} b{src:url(no.png)}", demo)).toBe(
      "a{src:url('data:f')} b{src:url(no.png)}"
    );
    // A built-in theme's draft has no package.
    expect(rebasedSheet("a{src:url(no.png)}", editedAssets({ key: "dark", digest: "" }))).toBe(
      "a{src:url(no.png)}"
    );
  });

  it("lists the owner's actions first and links the editor's sections", () => {
    const items = migrationItems({
      left: [item("rules", "home"), item("own_font", "type"), item("script", "backdrop")],
      moved: {},
      settings: 0,
      declarations: 3,
      taken: 0,
      replaced: 0,
      remaining: 3,
    });
    expect(items.map((entry) => entry.code)).toEqual(["script", "own_font", "rules"]);
    expect(migrationSection(item("rules", "home"))).toBe("home");
    expect(migrationSection(item("rules", "checkout"))).toBeNull();
  });

  it("sets the picture behind both schemes and the interface's font", () => {
    const url = "/api/checkout-layouts/assets/" + "a".repeat(64) + ".webp";
    const builder = withBackdropPicture({ schema_version: 1, theme_api: 2 }, url);
    expect(builder.style?.background).toEqual({ kind: "media", media: { dark: url, light: url } });
    expect(withRoleFont(builder, "/f.woff2").style?.type?.ui).toEqual({ file: "/f.woff2" });
  });
});
