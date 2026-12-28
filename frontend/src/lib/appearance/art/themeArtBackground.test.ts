import { describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { withKind } from "$lib/admin/themeBackgroundEditor";
import { backgroundMediaStyle } from "$lib/theme/background";
import type { ThemeBuilder } from "$lib/theme/builder";
import { CHECKOUT_PICTURES } from "$lib/checkout/artNames";
import { themeScreenUrl } from "./themeArtView";

const UPLOADED = `/api/checkout-layouts/assets/${"a".repeat(64)}.webp`;
const PUBLIC = new URL("../../../../public/", import.meta.url);
const themed = (media: Record<string, string>): ThemeBuilder => ({
  schema_version: 1,
  theme_api: 2,
  style: { background: { kind: "media", media } },
});

describe("a built-in picture of the background", () => {
  it("stays with «Picture» and goes with another kind, as an uploaded one", () => {
    for (const dark of ["builtin:wave", UPLOADED]) {
      const builder = themed({ dark });
      expect(withKind(builder, "media").style?.background?.media).toEqual({ dark });
      expect(withKind(builder, "dots").style?.background?.media).toBeUndefined();
    }
  });

  it("is drawn in the tone of each scheme once its catalogue has come", async () => {
    const entry = { tokens: { color_scheme: "light" }, background_media: { dark: "builtin:wave" } };
    const style = () => backgroundMediaStyle(entry);
    await vi.waitFor(() => expect(style()).toContain("/screen/wave-dark.webp"));
    // The light scheme without its own picture shows the dark one's in its light tone.
    expect(style()).toMatch(
      /--bg-media-light:url\("\/checkout-art\/screen\/wave-light\.webp\?v=[0-9a-f]{8}/
    );
    const phone = { ...entry, background_media: { phone: "builtin:crystal" } };
    expect(backgroundMediaStyle(phone)).toMatch(
      /--bg-media-phone:url\("\/checkout-art\/glass\/crystal-light/
    );
    expect(backgroundMediaStyle({ background_media: { dark: UPLOADED } })).toBe(
      `--bg-media-dark:url("${UPLOADED}")`
    );
    expect(backgroundMediaStyle({ background_media: { dark: "builtin:ring" } })).toBe("");
  });

  it("has a file for the whole screen of every flat picture, in both tones", () => {
    for (const name of CHECKOUT_PICTURES)
      for (const tone of ["dark", "light"] as const) {
        const url = themeScreenUrl(`builtin:${name}`, tone);
        expect(url).toMatch(
          new RegExp(`^/checkout-art/screen/${name}-${tone}\\.webp\\?v=[0-9a-f]{8}$`)
        );
        const file = new URL(url.slice(1).split("?")[0], PUBLIC);
        expect(readFileSync(file, "latin1").slice(0, 4), url).toBe("RIFF");
      }
  });

  it("covers the screen with the drawing made for it, and only then", async () => {
    const style = (media: Record<string, string>, bg_fit?: string, color_scheme = "dark") =>
      backgroundMediaStyle({
        tokens: { color_scheme },
        looks: { background: "media", ...(bg_fit ? { bg_fit } : {}) },
        background_media: media,
      });
    const dark = { dark: "builtin:fold" };
    await vi.waitFor(() => expect(style(dark)).toContain("fold-dark"));
    for (const fit of [undefined, "cover"]) {
      expect(style(dark, fit)).toMatch(/dark:url\("\/checkout-art\/screen\/fold-dark/);
      expect(style(dark, fit)).toMatch(/light:url\("\/checkout-art\/screen\/fold-light/);
    }
    // An opaque square would show its edges here: the transparent picture stays.
    for (const fit of ["contain", "tile"]) {
      expect(style(dark, fit)).toMatch(/dark:url\("\/checkout-art\/fold-dark/);
      expect(style(dark, fit)).toMatch(/light:url\("\/checkout-art\/fold-light/);
    }
    const phone = { dark: UPLOADED, phone: "builtin:sun" };
    expect(style(phone)).toMatch(/phone:url\("\/checkout-art\/screen\/sun-dark/);
    expect(style(phone, "cover", "light")).toMatch(/phone:url\("\/checkout-art\/screen\/sun-light/);
    expect(style(phone, "contain")).toMatch(/phone:url\("\/checkout-art\/sun-dark/);
  });

  it("shows a glass figure whole where a picture would be cut", async () => {
    const style = (media: Record<string, string>, looks = {}) =>
      backgroundMediaStyle({ looks, background_media: media });
    const sizes = (value: string) => [...value.matchAll(/--bg-media-(\w+)-size:contain/g)];
    const named = (value: string) => sizes(value).map((match) => match[1]);
    const glass = { dark: "builtin:cube" };
    await vi.waitFor(() => expect(style(glass)).toContain("glass/cube-dark"));
    // A phone without its own picture shows the scheme's figure, whole too.
    expect(named(style(glass))).toEqual(["dark", "light", "phone"]);
    expect(named(style({ ...glass, light: UPLOADED, phone: UPLOADED }))).toEqual(["dark"]);
    expect(named(style({ dark: "builtin:wave", phone: "builtin:cube" }))).toEqual(["phone"]);
    expect(named(style(glass, { bg_fit: "tile" }))).toEqual([]);
  });
});
