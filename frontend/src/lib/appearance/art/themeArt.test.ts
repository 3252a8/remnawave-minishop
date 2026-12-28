import { describe, expect, it } from "vitest";
import { isMediaUrl } from "$lib/theme/background";
import { isThemeBuiltin } from "./themeArt";
import { themePictureUrl } from "./themeArtView";

const UPLOADED = `/api/checkout-layouts/assets/${"a".repeat(64)}.webp`;

const isThemePicture = (value: unknown) => isMediaUrl(value) || isThemeBuiltin(value);

describe("pictures a theme names", () => {
  it("takes the media library and the built-in pictures and figures, not the objects", () => {
    expect(isThemePicture(UPLOADED)).toBe(true);
    expect(isThemePicture("builtin:wave")).toBe(true);
    expect(isThemePicture("builtin:crystal")).toBe(true);
    expect(isThemePicture("builtin:ring")).toBe(false);
    expect(isThemePicture("builtin:nothing")).toBe(false);
    expect(isThemePicture("https://example.com/a.png")).toBe(false);
  });

  it("draws a built-in one in the tone of the scheme", () => {
    expect(themePictureUrl("builtin:wave", "light")).toMatch(/^\/checkout-art\/wave-light\.webp/);
    expect(themePictureUrl("builtin:wave", "dark")).toMatch(/^\/checkout-art\/wave-dark\.webp/);
    expect(themePictureUrl("builtin:crystal", "dark")).toMatch(
      /^\/checkout-art\/glass\/crystal-dark/
    );
    expect(themePictureUrl(UPLOADED, "light")).toBe(UPLOADED);
    expect(themePictureUrl("builtin:ring", "dark")).toBe("");
  });
});
