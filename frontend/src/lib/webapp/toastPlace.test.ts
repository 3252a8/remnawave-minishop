import { describe, expect, it } from "vitest";
import { THEME_SHELL_SETTINGS } from "$lib/theme/looks";
import { toastPositionOf } from "./toastPlace";

describe("the place of the notices", () => {
  it("is the core's own without a theme's word or with one this core does not know", () => {
    expect(toastPositionOf({})).toBe("bottom-right");
    expect(toastPositionOf({ "data-toast-place": "corner" })).toBe("bottom-right");
    expect(toastPositionOf({ "data-toast-place": "constructor" })).toBe("bottom-right");
  });

  it("is what the theme says", () => {
    for (const place of Object.keys(THEME_SHELL_SETTINGS.toast_place.values))
      expect(toastPositionOf({ "data-toast-place": place })).toBe(place);
  });
});
