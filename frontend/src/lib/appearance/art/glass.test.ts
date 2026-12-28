import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { pictureGroups } from "./groups.js";
import { builtinCheckoutLayout } from "$lib/checkout/builtins.js";
import {
  GLASS_GROUPS,
  glassAbout,
  glassAccent,
  glassStill,
  glassTint,
  glassView,
  isGlassName,
} from "./glass.js";
import catalog from "./glass.generated.json";
import {
  CHECKOUT_FIGURES,
  CHECKOUT_OBJECTS,
  CHECKOUT_PICTURES,
  CHECKOUT_SCENARIOS,
} from "$lib/checkout/layout.js";
import {
  automaticPicture,
  builtinGlassName,
  builtinPictureName,
  isBuiltinPicture,
  pictureAccent,
  pictureDot,
  pictureUrl,
} from "./pictures.js";
import { normalizeCheckoutLayout, resolveCheckoutScenario } from "$lib/checkout/resolve.js";

const NAMES = [...CHECKOUT_FIGURES, ...CHECKOUT_OBJECTS];

describe("glass objects", () => {
  it("are all in the catalogue, and in one group of the editor each", () => {
    expect(new Set(Object.keys(catalog))).toEqual(new Set(NAMES));
    const grouped = Object.values(GLASS_GROUPS).flat();
    expect(grouped).toHaveLength(48);
    expect(new Set(grouped)).toEqual(new Set(CHECKOUT_FIGURES));
    // A name means one thing, whatever set it is from.
    expect(new Set([...NAMES, ...CHECKOUT_PICTURES]).size).toBe(NAMES.length + 12);
  });

  it("have a still, a small picture and a clip, all of one version", () => {
    const view = glassView("crystal", { tone: "dark" });
    expect(view.still(view.rest)).toMatch(
      /^\/checkout-art\/glass\/crystal-dark\.webp\?v=[0-9a-f]{8}$/
    );
    expect(view.small).toContain("/crystal-small.webp?v=");
    expect(view.clip).toContain("/crystal-dark.mp4?v=");
    const [left, top, side] = view.square;
    expect(Math.min(left, top)).toBeGreaterThanOrEqual(-0.02);
    expect(Math.max(left, top) + side).toBeLessThanOrEqual(1.02);
  });

  it("have a large still, for a place wider than the usual one", () => {
    for (const name of NAMES)
      for (const tone of ["dark", "light"] as const) {
        const { large } = glassView(name, { tone });
        expect(large).toMatch(/^\/checkout-art\/glass\/[\w-]+-large\.webp\?v=[0-9a-f]{8}$/);
        const file = new URL(`../../../../public${large.split("?")[0]}`, import.meta.url);
        expect(() => readFileSync(file, "utf8"), large).not.toThrow();
      }
    const view = glassView("crystal", { tone: "dark" });
    expect([0, 720, 721].map((points) => glassStill(view, points))).toEqual([
      view.still(view.rest),
      view.still(view.rest),
      view.large,
    ]);
  });

  it("know the nearest still of a place in the clip", () => {
    const ring = glassView("ring", { tone: "light" });
    const file = (place: number) => /ring-light[^.]*/.exec(ring.still(place))![0];
    expect([0, 0.6, 0.64, 0.7, 0.8, 0.9, 1].map(file)).toEqual([
      "ring-light-0",
      "ring-light",
      "ring-light",
      "ring-light-75",
      "ring-light-75",
      "ring-light-87",
      "ring-light-100",
    ]);
    const phones = glassView("phones", { tone: "dark", lang: "en" });
    expect(phones.still(0)).toContain("phones-en-dark-0.webp");
    expect(phones.still(1)).toContain("phones-en-dark.webp");
  });

  it("speak the customer's language and show their currency", () => {
    const phones = (lang: string) => glassView("phones", { tone: "dark", lang }).clip;
    expect(phones("ru-RU")).toContain("phones-ru-");
    expect(phones("de")).toContain("phones-en-");
    const coin = (currency: string) => glassView("coin", { tone: "dark", currency }).clip;
    expect(coin("RUB")).toContain("coin-rub-");
    expect(coin("eur")).toContain("coin-eur-");
    expect(coin("KZT")).toContain("coin-other-");
    expect(coin("")).toContain("coin-other-");
  });

  it("stand for what is sold: phones say nothing about gigabytes", () => {
    expect(glassAbout("phones", "devices")).toBe("phones");
    expect(glassAbout("phones", "traffic")).toBe("arrows");
    expect(glassAbout("cloud", "traffic")).toBe("cloud");
  });

  it("turn to the colour of a tariff, but not to a grey or the same one", () => {
    expect(glassTint("cube", "#35d3a6")).toMatch(/^hue-rotate\(-?\d+deg\)$/);
    expect(glassTint("cube", glassAccent("cube", "dark"))).toBe("");
    expect(glassTint("cube", "#808080")).toBe("");
    expect(glassTint("cube", "")).toBe("");
    // A turn takes the short way round.
    const turn = Number(/-?\d+/.exec(glassTint("cube", "#ff54c0"))![0]);
    expect(Math.abs(turn)).toBeLessThan(90);
  });
});

describe("glass among the pictures of a template", () => {
  it("is known by its name everywhere a picture is", () => {
    expect(builtinGlassName("builtin:ring")).toBe("ring");
    expect(builtinPictureName("builtin:ring")).toBeNull();
    expect(builtinGlassName("builtin:wave")).toBeNull();
    expect(isGlassName("toString")).toBe(false);
    for (const value of ["builtin:wave", "builtin:cube"]) {
      expect(isBuiltinPicture(value)).toBe(true);
    }
    expect(isBuiltinPicture("builtin:future")).toBe(false);
    expect(pictureUrl("builtin:cube", "light")).toContain("/glass/cube-light.webp");
    expect(pictureDot("builtin:cube")).toBe(pictureAccent("builtin:cube", "dark"));
  });

  it("is given to the tariffs of a stage, neighbours differing", () => {
    const given = Array.from({ length: 60 }, (_, index) => automaticPicture(index, true));
    given.forEach((picture, index) => {
      expect(builtinGlassName(picture)).not.toBeNull();
      expect(picture).not.toBe(given[index + 1]);
    });
    expect(automaticPicture(0)).toBe("builtin:horizon");
  });

  it("is kept by a template, and an unknown one is dropped", () => {
    const layout = normalizeCheckoutLayout({
      key: "mine",
      backdrop: "object",
      surface: { palette: "studio", lead: "plate", tiles: "glass", object_motion: "float" },
      typography: { title_font: "grotesque" },
      picture: "builtin:shield",
      tariffs: { a: { image: "builtin:key" }, b: { image: "builtin:keys" } },
      blocks: [{ type: "tariffs", view: "poster", switcher: "names", scale: true }],
      scenarios: { addon: { blocks: [{ type: "addons", view: "strip", scale: true }] } },
    })!;
    expect(layout.backdrop).toBe("object");
    expect(layout.surface).toMatchObject({ palette: "studio", lead: "plate", tiles: "glass" });
    expect(layout.surface.object_motion).toBe("float");
    expect(layout.tariffs).toEqual({ a: { image: "builtin:key" }, b: {} });
    expect(layout.blocks[0]).toMatchObject({ switcher: "names", scale: true });
    const later = normalizeCheckoutLayout({
      ...layout,
      surface: { object_motion: "jump" },
      blocks: [{ type: "tariffs", view: "poster", switcher: "wheel" }],
    })!;
    expect(later.surface.object_motion).toBe("still");
    expect(later.blocks[0].switcher).toBeUndefined();
    expect(layout.scenarios.addon?.blocks?.[0]).toMatchObject({ scale: true });
  });

  it("gives each screen of the prism its object", () => {
    const prism = builtinCheckoutLayout("prism")!;
    const screens = CHECKOUT_SCENARIOS.map((scenario) => resolveCheckoutScenario(prism, scenario));
    expect(screens.map((screen) => screen.picture)).toEqual([
      "tariff",
      "builtin:ring",
      "tariff",
      "builtin:phones",
      "builtin:coin",
      "builtin:gift",
    ]);
    for (const screen of screens) {
      expect(screen.backdrop).toBe("object");
      expect(screen.window).toEqual({ phone: "page", desktop: "split" });
      expect(screen.surface).toMatchObject({ lead: "plate", tiles: "glass" });
    }
  });

  it("is offered in groups: figures first on a stage, objects for whole screens", () => {
    expect(pictureGroups(true, true).map((item) => item.group)).toEqual([
      "plan",
      "protection",
      "network",
      "objects",
      "pictures",
    ]);
    expect(pictureGroups(false, false).map((item) => item.group)).toEqual([
      "pictures",
      "plan",
      "protection",
      "network",
    ]);
  });
});
