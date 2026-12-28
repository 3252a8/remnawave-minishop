import { describe, expect, it } from "vitest";
import { builtinCheckoutLayout } from "$lib/checkout/builtins.js";
import { CHECKOUT_PICTURES, CHECKOUT_SCENARIOS } from "$lib/checkout/layout.js";
import catalog from "./pictures.generated.json";
import {
  automaticPicture,
  builtinPicture,
  builtinPictureName,
  pictureDot,
  pictureUrl,
  pictureView,
} from "./pictures.js";
import { normalizeCheckoutLayout, resolveCheckoutScenario } from "$lib/checkout/resolve.js";

const channel = (value: number) =>
  value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => channel(parseInt(hex.slice(at, at + 2), 16) / 255));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

const THEME_SURFACE = {
  corners: "theme",
  edges: "cards",
  palette: "theme",
  lead: "print",
  tiles: "plain",
  object_motion: "still",
};

describe("the set of pictures", () => {
  it("has every picture in both tones, in the catalogue", () => {
    expect(Object.keys(catalog.pictures)).toEqual([...CHECKOUT_PICTURES]);
    for (const name of CHECKOUT_PICTURES) {
      for (const tone of ["light", "dark"] as const) {
        const view = pictureView(builtinPicture(name), tone)!;
        expect(view.url).toMatch(
          new RegExp(`^/checkout-art/${name}-${tone}\\.webp\\?v=[0-9a-f]{8}$`)
        );
        expect(view.tiny.startsWith("data:image/webp;base64,")).toBe(true);
      }
      expect(pictureDot(builtinPicture(name))).toMatch(/^#[0-9a-f]{6}$/);
    }
  });

  it("gives each picture a colour that is read on its paper", () => {
    for (const name of CHECKOUT_PICTURES) {
      const { light, dark } = catalog.pictures[name];
      expect(contrast(light.accent, "#ece8de"), name).toBeGreaterThanOrEqual(4.5);
      expect(contrast(dark.accent, "#040606"), name).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("knows its names and nothing else", () => {
    expect(builtinPictureName("builtin:wave")).toBe("wave");
    for (const value of ["builtin:from-the-future", "wave", "/wave.webp", "", null, undefined]) {
      expect(builtinPictureName(value)).toBeNull();
    }
    expect(pictureUrl("/own.webp", "light")).toBe("/own.webp");
    expect(pictureUrl("builtin:wave", "light")).toContain("/checkout-art/wave-light.webp?v=");
  });

  it("gives neighbouring tariffs different pictures, however many there are", () => {
    for (let index = 0; index < 30; index += 1) {
      expect(automaticPicture(index)).not.toBe(automaticPicture(index + 1));
    }
  });
});

describe("pictures in a template", () => {
  it("keeps names of the set and addresses, and drops the rest", () => {
    const layout = normalizeCheckoutLayout({
      key: "mine",
      picture: "builtin:nothing",
      tariffs: {
        a: { image: "builtin:wave" },
        b: { image: "builtin:nothing", accent: "#123456" },
        c: { image: "javascript:alert(1)" },
      },
      scenarios: { addon: { picture: "builtin:sun" }, gift: { picture: 'x"y' } },
    })!;
    expect(layout.tariffs).toEqual({
      a: { image: "builtin:wave" },
      b: { accent: "#123456" },
      c: {},
    });
    expect(layout.picture).toBe("tariff");
    expect(resolveCheckoutScenario(layout, "addon").picture).toBe("builtin:sun");
    expect(resolveCheckoutScenario(layout, "gift").picture).toBe("tariff");
  });

  it("falls back to how templates always looked for an unknown look", () => {
    const layout = normalizeCheckoutLayout({
      key: "mine",
      backdrop: "hologram",
      surface: { corners: "hexagon", edges: "lines" },
      typography: { title_font: "comic" },
    })!;
    expect(layout.backdrop).toBe("none");
    expect(layout.surface).toEqual({ ...THEME_SURFACE, edges: "lines" });
    expect(layout.typography.title_font).toBe("theme");
  });

  it("gives each screen of the poster its picture", () => {
    const poster = builtinCheckoutLayout("poster")!;
    const pictures = CHECKOUT_SCENARIOS.map((scenario) => {
      const screen = resolveCheckoutScenario(poster, scenario);
      expect(screen.backdrop).toBe("picture");
      expect(screen.window).toEqual({ phone: "page", desktop: "split" });
      return screen.picture;
    });
    expect(pictures).toEqual([
      "tariff",
      "builtin:blocks",
      "tariff",
      "builtin:orbits",
      "builtin:sun",
      "tariff",
    ]);
  });

  it("changes nothing in the other built-in templates", () => {
    for (const key of ["classic", "steps", "compact", "showcase"]) {
      const layout = builtinCheckoutLayout(key)!;
      for (const scenario of CHECKOUT_SCENARIOS) {
        const screen = resolveCheckoutScenario(layout, scenario);
        expect(screen.backdrop).not.toBe("picture");
        expect(screen.backdrop).not.toBe("object");
        expect(screen.surface).toEqual(THEME_SURFACE);
        expect(screen.typography.title_font).toBe("theme");
      }
    }
  });
});
