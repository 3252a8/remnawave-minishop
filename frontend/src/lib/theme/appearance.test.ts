import { describe, expect, it } from "vitest";
import { backgroundFields, backgroundMediaStyle } from "./background";
import { compiledBuilderFields } from "./builderCompile";
import {
  activeFall,
  activeFalls,
  dayIn,
  dayOfYear,
  effectAttributes,
  themeEffects,
  todayUtc,
} from "./effects";
import { themeHero } from "./hero";
import { themeShellAttributes } from "./looks";

const PICTURE = `/api/checkout-layouts/assets/${"a".repeat(64)}.webp`;

describe("the background, the hero and the effects of a theme", () => {
  it("compile as the server compiles them", () => {
    // backend: tests/contracts/test_theme_appearance_schema.py, the same settings.
    const fields = compiledBuilderFields({
      schema_version: 1,
      theme_api: 2,
      style: {
        background: {
          kind: "media",
          params: { dim: 40, fit: "contain", position: "top" },
          media: { dark: PICTURE, phone: PICTURE },
        },
      },
      screens: {
        cabinet: {
          home: {
            blocks: [
              {
                type: "hero",
                variant: "own",
                params: { size: "l", picture: PICTURE, frames: { inactive: PICTURE } },
              },
            ],
          },
        },
      },
      effects: [
        { id: "fall", params: { shape: "snow", layer: "over" } },
        {
          id: "fall",
          when: "dates",
          dates: { from: "12-20", to: "01-10" },
          params: { shape: "star", amount: "many" },
        },
        { id: "fall", when: "event:bonus-wheel.holiday", params: { shape: "event" } },
      ],
    });
    expect(fields.tokens).toEqual({ "--bg-dim": "40%" });
    expect(themeShellAttributes({ looks: fields.looks })).toEqual({
      "data-look-background": "media",
      "data-bg-fit": "contain",
      "data-bg-position": "top",
    });
    expect(fields.background_media).toEqual({ dark: PICTURE, phone: PICTURE });
    expect((fields.layout?.home as { hero: unknown }).hero).toEqual({
      view: "own",
      size: "l",
      picture: PICTURE,
      frames: { inactive: PICTURE },
    });
    expect(fields.effects?.[1]).toEqual({
      id: "fall",
      when: "dates",
      shape: "star",
      amount: "many",
      from: "12-20",
      to: "01-10",
    });
    expect(backgroundMediaStyle(fields)).toBe(
      `--bg-media-dark:url("${PICTURE}");--bg-media-phone:url("${PICTURE}")`
    );
  });

  it("compile a light's drawing and motion", () => {
    expect(backgroundFields({ kind: "light", params: { design: "rays" } }).looks).toEqual({
      background: "light",
      bg_design: "rays",
    });
    // A light's motion is an attribute of the shell, its pace a token without a unit.
    expect(backgroundFields({ kind: "light", params: { motion: "drift", speed: 5 } })).toEqual({
      looks: { background: "light", bg_motion: "drift" },
      tokens: { "--bg-speed": "5" },
    });
  });

  it("read the entry leniently and count days across the new year", () => {
    expect(
      themeEffects({
        effects: [
          { id: "rain", when: "always" },
          { id: "fall", when: "always" },
        ],
      })
    ).toEqual([
      { id: "fall", when: "always", shape: undefined, amount: undefined, layer: undefined },
    ]);
    expect(themeHero({ view: "own", size: "xl", picture: "x" })).toEqual({
      view: "own",
      size: "",
      picture: "",
      frames: {},
      pixelated: false,
    });
    expect(dayOfYear("02-29")).toBe(true);
    expect(dayOfYear("02-30")).toBe(false);
    expect(dayIn("12-25", "12-20", "01-10")).toBe(true);
    expect(dayIn("01-05", "12-20", "01-10")).toBe(true);
    expect(dayIn("06-01", "12-20", "01-10")).toBe(false);
    expect(todayUtc(new Date(Date.UTC(2026, 11, 31, 23, 59)))).toBe("12-31");
  });
});

describe("the effect drawn now", () => {
  const effects = themeEffects({
    effects: [
      { id: "fall", when: "event:bonus-wheel.holiday", shape: "event", layer: "over" },
      { id: "fall", when: "dates", from: "12-20", to: "01-10", shape: "star", amount: "many" },
      { id: "fall", when: "always", shape: "event" },
    ],
  });

  it("takes the first effect whose time holds", () => {
    expect(activeFall(effects, "06-01", {})).toEqual({
      shape: "snow",
      amount: "few",
      layer: "behind",
    });
    expect(activeFall(effects, "12-31", {})).toEqual({
      shape: "star",
      amount: "many",
      layer: "behind",
    });
    expect(activeFall(effects, "06-01", { "bonus-wheel.holiday": { shape: "heart" } })).toEqual({
      shape: "heart",
      amount: "few",
      layer: "over",
    });
    expect(activeFall([], "06-01", {})).toBeNull();
  });

  it("draws every effect whose time holds, up to three, each once", () => {
    const all = activeFalls(effects, "12-31", { "bonus-wheel.holiday": { shape: "heart" } });
    expect(all.map((fall) => fall.shape)).toEqual(["heart", "star", "snow"]);
    const many = themeEffects({
      effects: [
        { id: "fall", when: "always", shape: "snow" },
        { id: "fall", when: "always", shape: "snow" },
        { id: "fall", when: "always", shape: "star" },
        { id: "fall", when: "always", shape: "gift" },
        { id: "fall", when: "always", shape: "bolt" },
      ],
    });
    expect(activeFalls(many, "06-01", {}).map((fall) => fall.shape)).toEqual([
      "snow",
      "star",
      "gift",
    ]);
  });

  it("puts its shape, amount and layer on the shell", () => {
    expect(effectAttributes({ shape: "bolt", amount: "few", layer: "over" })).toEqual({
      "data-effect-fall": "bolt",
      "data-effect-fall-amount": "few",
      "data-effect-fall-layer": "over",
    });
    expect(effectAttributes(null)).toEqual({});
  });
});
