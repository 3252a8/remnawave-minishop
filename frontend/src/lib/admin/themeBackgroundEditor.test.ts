import { THEME_SHELL_SETTINGS, type LookBackground } from "$lib/theme/looks";
import { describe, expect, it } from "vitest";
import {
  addedEffect,
  appearanceEvents,
  changedEffect,
  chosenBackground,
  dateOfDay,
  dayOfDate,
  draftBackground,
  draftEffects,
  draftFigures,
  numberStops,
  offersPixels,
  offersTiles,
  kindMotion,
  kindNumber,
  KIND_MOTIONS,
  KIND_NUMBERS,
  type BackgroundNumber,
  removedEffect,
  withDesign,
  withFigure,
  withKind,
  withParam,
  withTint,
} from "./themeBackgroundEditor";
import { draftHero, withHeroOn, withHeroValue, withHeroView } from "./themeHeroEditor.svelte";
import { backgroundFigures } from "$lib/theme/background";
import type { ThemeBuilder } from "$lib/theme/builder";
import { compiledBuilderFields } from "$lib/theme/builderCompile";

const empty: ThemeBuilder = { schema_version: 1, theme_api: 2 };

describe("what a picture is offered", () => {
  const own = "/webapp-media/a.png";
  it("offers crisp pixels while an own picture may be drawn", () => {
    expect(offersPixels(undefined, [])).toBe(true);
    expect(offersPixels(undefined, [own, "builtin:smoke"])).toBe(true);
    expect(offersPixels(undefined, ["builtin:smoke", "", "builtin:heart"])).toBe(false);
    expect(offersPixels(true, ["builtin:smoke"])).toBe(true);
  });
  it("offers tiles to own pictures and glass figures, not to the built-in scenes", () => {
    expect(offersTiles(undefined, [])).toBe(true);
    expect(offersTiles("cover", [own, "builtin:heart"])).toBe(true);
    expect(offersTiles("contain", [own, "builtin:smoke"])).toBe(false);
    expect(offersTiles("tile", ["builtin:smoke"])).toBe(true);
  });
});

describe("the background of the theme editor", () => {
  it("is as it was after a look at another kind, and no difference where the base has it", () => {
    const own = { kind: "media", media: { dark: "p" }, params: { dim: 40 } } as const;
    const pictured: ThemeBuilder = { ...empty, style: { background: own } };
    const dots = chosenBackground(pictured, "dots", undefined, "");
    expect(draftBackground(dots, "").kind).toBe("dots");
    expect(chosenBackground(dots, "media", own, "").style?.background).toEqual(own);
    expect(chosenBackground(dots, "plain", undefined, "")).toEqual(empty);
    // Glass brings the shapes: a plain background is a choice of the owner's there.
    const glass: ThemeBuilder = { ...empty, style: { material: { kind: "glass" } } };
    const bare = chosenBackground(glass, "plain", undefined, "");
    expect(bare.style?.background).toEqual({ kind: "plain" });
  });
  it("keeps only what a kind reads, and the pictures for a picture", () => {
    let next = withKind(empty, "dots");
    next = withParam(next, "step", 30);
    next = withParam(next, "size", 1); // the default of dots: left out
    expect(next.style?.background).toEqual({ kind: "dots", params: { step: 30 } });
    expect(withKind(next, "light").style?.background).toEqual({ kind: "light" });
    const media = { ...empty, style: { background: { kind: "media", media: { dark: "x" } } } };
    expect(withKind(media as ThemeBuilder, "media").style?.background?.media).toEqual({
      dark: "x",
    });
    expect(withKind(media as ThemeBuilder, "grid").style?.background?.media).toBeUndefined();
  });

  it("draws a light by a drawing of its kind, the place only with the soft one", () => {
    let next = withParam(withKind(empty, "light"), "place", "corners");
    next = withDesign(next, "rays");
    expect(next.style?.background).toEqual({ kind: "light", params: { design: "rays" } });
    // Another kind drops a drawing it has not; the stage has one only.
    expect(withKind(next, "scene").style?.background).toEqual({ kind: "scene" });
    const rings = withDesign(withKind(empty, "shapes"), "rings");
    expect(rings.style?.background).toEqual({ kind: "shapes", params: { design: "rings" } });
    expect(withDesign(rings, "spheres").style?.background).toEqual({ kind: "shapes" });
    // The soft one is the core's own: it leaves nothing.
    expect(withDesign(next, "soft").style?.background).toEqual({ kind: "light" });
  });

  it("moves the shapes by a drift or a breath only", () => {
    const own = (builder: ThemeBuilder) => builder.style?.background;
    expect(KIND_MOTIONS.shapes).toEqual(["none", "drift", "breathe"]);
    expect(KIND_MOTIONS.light).toEqual(Object.keys(THEME_SHELL_SETTINGS.bg_motion.values));
    const spinning = withParam(withParam(withKind(empty, "light"), "motion", "spin"), "speed", 5);
    // A motion the shapes have not is dropped with the light, as a drawing is.
    expect(own(withKind(spinning, "shapes"))).toEqual({ kind: "shapes", params: { speed: 5 } });
    expect(own(withKind(spinning, "scene"))?.params).toEqual({ motion: "spin", speed: 5 });
    const params = { motion: "drift", speed: 5 };
    const drifting = withParam(spinning, "motion", "drift");
    expect(own(withKind(drifting, "shapes"))).toEqual({ kind: "shapes", params });
    // And back; a pattern has none, a picture neither.
    expect(own(withKind(withKind(drifting, "shapes"), "tariff"))?.params).toEqual(params);
    expect(own(withKind(drifting, "dots"))).toEqual({ kind: "dots" });
    expect(own(withKind(drifting, "media"))).toEqual({ kind: "media" });
    // One stored by hand shows as it draws: standing still.
    expect(kindMotion("shapes", "spin")).toBe("none");
    expect(kindMotion("shapes", "breathe")).toBe("breathe");
    expect(kindMotion("light", "spin")).toBe("spin");
    expect(kindMotion("light", undefined)).toBe("none");
    // The default pace leaves nothing.
    expect(own(withParam(withKind(drifting, "shapes"), "speed", 3))?.params).toEqual({
      motion: "drift",
    });
  });

  it("puts up to three figures of the media library behind the screens", () => {
    let next = withDesign(withKind(empty, "shapes"), "figures");
    // A set to start with, so the owner sees at once what it is.
    expect(draftFigures(next)).toHaveLength(3);
    next = withFigure(withFigure(next, 1, ""), 0, "builtin:ring");
    expect(draftFigures(next)).toEqual(["builtin:ring", "builtin:spark"]);
    next = withFigure(next, 2, "builtin:cube");
    next = withParam(withTint(withParam(next, "color_from", "#ff5a1f"), true), "scale", 120);
    expect(next.style?.background).toEqual({
      kind: "shapes",
      params: { design: "figures", tint: "own", scale: 120 },
      media: { figures: ["builtin:ring", "builtin:spark", "builtin:cube"] },
    });
    const fields = compiledBuilderFields(next);
    expect(fields.looks).toMatchObject({ bg_design: "figures", bg_tint: "own" });
    expect(fields.tokens).toEqual({ "--bg-scale": "120" });
    expect(backgroundFigures(fields)).toEqual(draftFigures(next));
    // Another drawing or kind takes them away; the ones it had come back with it.
    expect(withDesign(next, "rings").style?.background).toEqual({
      kind: "shapes",
      params: { design: "rings" },
    });
    expect(withKind(next, "media").style?.background).toEqual({ kind: "media" });
    expect(draftFigures(withDesign(empty, "figures", ["builtin:cup"]))).toEqual(["builtin:cup"]);
  });

  it("leaves out a figure this version does not have", () => {
    const entry = (figures: unknown, bg_design = "figures") => ({
      looks: { background: "shapes", bg_design },
      background_media: { figures },
    });
    expect(
      backgroundFigures(entry(["builtin:nothing", "builtin:cube", "builtin:wave", 1]))
    ).toEqual(["builtin:cube"]);
    expect(backgroundFigures(entry(["builtin:cube"], "rings"))).toEqual([]);
    expect(backgroundFigures(entry("builtin:cube"))).toEqual([]);
    expect(backgroundFigures(null)).toEqual([]);
  });

  it("shows the shapes glass brings, and writes a background only when it is changed", () => {
    const glass = { ...empty, style: { material: { kind: "glass" } } } as ThemeBuilder;
    expect(draftBackground(glass, "").kind).toBe("shapes");
    expect(draftBackground({ ...empty }, "").kind).toBe("plain");
    expect(compiledBuilderFields(glass).looks.background).toBe("shapes");
    // The owner's choice, the plain one too, stays whatever the material is.
    const plain = withKind(glass, "plain");
    expect(draftBackground(plain, "").kind).toBe("plain");
    expect(compiledBuilderFields(plain).looks.background).toBe("plain");
    // A change of the shapes makes them the owner's.
    const own = withParam(glass, "color_from", "#ff5a1f");
    expect(own.style?.background).toEqual({ kind: "shapes", params: { color_from: "#ff5a1f" } });
    expect(withParam(own, "color_from", undefined).style?.background).toEqual({ kind: "shapes" });
  });

  it("keeps the tiles and the crisp pixels of a picture, and drops them with it", () => {
    let next = withParam(withKind(empty, "media"), "fit", "tile");
    next = withParam(withParam(next, "tile", 48), "pixelated", true);
    const params = { fit: "tile", tile: 48, pixelated: true };
    expect(next.style?.background).toEqual({ kind: "media", params });
    expect(compiledBuilderFields(next).tokens["--bg-tile"]).toBe("48px");
    expect(withKind(next, "media").style?.background?.params).toEqual(params);
    expect(withKind(next, "shapes").style?.background).toEqual({ kind: "shapes" });
  });

  it("offers each kind's numbers within the bounds where it reads well", () => {
    expect(numberStops("dots", "size").map((stop) => stop.value)).toEqual(["1", "2", "3"]);
    expect(numberStops("grid", "size").map((stop) => stop.value)).toEqual(["1", "2"]);
    expect(numberStops("media", "dim").at(-1)?.label).toBe("80%");
    expect(numberStops("grid", "step")[0].label).toBe("16 px");
    // Every default of a kind is a stop; a long slider names the ends and the chosen one.
    for (const [kind, numbers] of Object.entries(KIND_NUMBERS))
      for (const [name, value] of Object.entries(numbers)) {
        const stops = numberStops(kind as LookBackground, name as BackgroundNumber);
        expect(
          stops.some((stop) => stop.value === String(value)),
          `${kind} ${name}`
        ).toBe(true);
      }
    const alpha = numberStops("dots", "alpha", "18");
    expect(alpha.filter((stop) => stop.label).map((stop) => stop.label)).toEqual([
      "6%",
      "18%",
      "30%",
    ]);
    // A value of a theme between the stops is one of them: the slider stands on it.
    const between = numberStops("light", "alpha", "33").map((stop) => stop.value);
    expect(between.slice(between.indexOf("32"), between.indexOf("34") + 1)).toEqual([
      "32",
      "33",
      "34",
    ]);
    // A value stored outside the bounds draws as the nearest bound.
    expect(kindNumber("grid", "size", 6)).toBe(2);
    expect(kindNumber("dots", "alpha", 5)).toBe(6);
    // The pace of a light's motion: five steps without a unit.
    expect(numberStops("scene", "speed").map((stop) => stop.label)).toEqual([
      "1",
      "2",
      "3",
      "4",
      "5",
    ]);
  });
});

describe("the effects of the theme editor", () => {
  it("adds up to three (drawn at once), changes their time and removes them", () => {
    let next = empty;
    for (let index = 0; index < 6; index += 1) next = addedEffect(next);
    expect(draftEffects(next)).toHaveLength(3);
    next = changedEffect(next, 0, { when: "dates" });
    expect(draftEffects(next)[0].dates).toEqual({ from: "12-24", to: "01-08" });
    next = changedEffect(next, 0, { when: "always" });
    expect(draftEffects(next)[0]).toEqual({ id: "fall", params: { shape: "snow" } });
    next = changedEffect(next, 1, { when: "event:wheel.newyear", params: { shape: "event" } });
    // The plugin's shape needs the plugin's event.
    const before = JSON.stringify(next);
    const kept = next;
    next = changedEffect(next, 1, { when: "always" });
    expect(draftEffects(next)[1].params?.shape).toBe("snow");
    // The theme as it was (the saved one, a step back) keeps the plugin's shape.
    expect(JSON.stringify(kept)).toBe(before);
    for (let index = 0; index < 3; index += 1) next = removedEffect(next, 0);
    expect(next.effects).toBeUndefined();
  });

  it("reads the events plugins offer and the days of a date field", () => {
    const inventory = {
      installations: {
        wheel: { name: "Wheel", appearance_events: [{ id: "wheel.newyear", label: "New year" }] },
        off: { enabled: false, appearance_events: [{ id: "off.x", label: "X" }] },
      },
    };
    expect(appearanceEvents(inventory)).toEqual([
      { id: "wheel.newyear", label: "New year", plugin: "Wheel" },
    ]);
    expect(appearanceEvents(null)).toEqual([]);
    expect(dayOfDate("2026-12-24")).toBe("12-24");
    expect(dateOfDay("01-08", 2027)).toBe("2027-01-08");
    expect(dateOfDay("x")).toBe("");
  });
});

describe("the hero of the theme editor", () => {
  it("keeps the own pictures only with its own view", () => {
    let next = withHeroOn(empty, true);
    expect(draftHero(next)).toEqual({ view: "glass" });
    next = withHeroView(next, "own");
    next = withHeroValue(next, "size", "l");
    next = withHeroValue(next, "picture", "p");
    expect(draftHero(next)).toEqual({ view: "own", size: "l", picture: "p" });
    const looked = withHeroView(next, "picture");
    expect(draftHero(looked)).toEqual({ view: "picture", size: "l" });
    // Back to the own view with what it had: the pictures are where they were.
    expect(draftHero(withHeroView(looked, "own", draftHero(next)))).toEqual(draftHero(next));
    // Off: the block is hidden, its settings wait for its return.
    const off = withHeroOn(next, false);
    expect(draftHero(off)).toBeNull();
    expect(draftHero(withHeroOn(off, true))).toEqual({ view: "own", size: "l", picture: "p" });
  });
});
