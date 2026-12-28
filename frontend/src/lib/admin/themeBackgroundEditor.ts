/**
 * The section «Background and effects» of the theme editor: which numbers and places
 * each kind of background has, the stops of their sliders, the default each kind
 * draws without one (`styles/theme-background.css`), the effects over the background
 * and the events plugins offer for them. The section writes `style.background` and
 * `effects` of `builder.json` (lib/theme/background.ts, lib/theme/effects.ts).
 */
import { BACKGROUND_FIGURES, isThemeBuiltin, themeGlass } from "$lib/appearance/art/themeArt";
import { CHECKOUT_PICTURES } from "$lib/checkout/layout";
import {
  BACKGROUND_ALPHA,
  BACKGROUND_DESIGNS,
  BACKGROUND_DIM,
  BACKGROUND_SCALE,
  BACKGROUND_SIZE,
  BACKGROUND_SPEED,
  BACKGROUND_STEP,
  BACKGROUND_TILE,
  ownBackground,
  type BuilderBackground,
  type BuilderBackgroundParams,
} from "$lib/theme/background";
import { sameValue } from "$lib/builder/draft";
import { keyValue, setKey } from "$lib/builder/edits";
import { withStop } from "$lib/builder/stops";
import type { ThemeBuilder } from "$lib/theme/builder";
import { EFFECTS_DRAWN, type BuilderEffect } from "$lib/theme/effects";
import { THEME_LOOKS, type BgDesign, type BgMotion, type LookBackground } from "$lib/theme/looks";

export const BACKGROUND_KINDS = Object.keys(THEME_LOOKS.background.values) as LookBackground[];

export type BackgroundNumber = "size" | "step" | "alpha" | "dim" | "tile" | "speed" | "scale";
export type BackgroundPlaceParam = "place" | "fit" | "position" | "motion";

/** The numbers each kind reads, with what it draws without them. */
export const KIND_NUMBERS: Record<LookBackground, Partial<Record<BackgroundNumber, number>>> = {
  plain: {},
  dots: { size: 1, step: 14, alpha: 18 },
  grid: { size: 1, step: 24, alpha: 16 },
  light: { alpha: 34, speed: 3 },
  scene: { alpha: 32, speed: 3 },
  tariff: { alpha: 38, speed: 3 },
  media: { dim: 0, tile: 96 },
  shapes: { alpha: 60, speed: 3, scale: 100 },
};

/** The places each kind reads. */
export const KIND_PLACES: Record<LookBackground, readonly BackgroundPlaceParam[]> = {
  plain: [],
  dots: [],
  grid: [],
  light: ["place", "motion"],
  scene: ["motion"],
  tariff: ["motion"],
  media: ["fit", "position"],
  shapes: ["motion"],
};

/** The motions each kind draws; a solid form neither shimmers nor turns round. */
const LIGHT_MOTIONS = ["none", "shimmer", "drift", "spin", "breathe"] as const;
export const KIND_MOTIONS: Partial<Record<LookBackground, readonly BgMotion[]>> = {
  light: LIGHT_MOTIONS,
  scene: LIGHT_MOTIONS,
  tariff: LIGHT_MOTIONS,
  shapes: ["none", "drift", "breathe"],
};

/** A stored motion as the kind draws it: one it does not have stands still. */
export function kindMotion(kind: LookBackground, motion: BgMotion | undefined): BgMotion {
  return motion && KIND_MOTIONS[kind]?.includes(motion) ? motion : "none";
}

/**
 * The bounds of each number of each kind and the step of its slider: where the kind reads
 * well under the cards, in both schemes (styles/theme-background.css clamps a stored value
 * to the same bounds). The file takes wider ones (BACKGROUND_*), so older themes open.
 */
const SPEED = [BACKGROUND_SPEED[0], BACKGROUND_SPEED[1], 1] as const;
export const KIND_RANGES: Record<
  LookBackground,
  Partial<Record<BackgroundNumber, readonly [number, number, number]>>
> = {
  plain: {},
  dots: { size: [1, 3, 1], step: [10, 32, 2], alpha: [6, 30, 2] },
  grid: { size: [1, 2, 1], step: [16, 48, 4], alpha: [6, 20, 2] },
  light: { alpha: [12, 60, 2], speed: SPEED },
  scene: { alpha: [20, 60, 4], speed: SPEED },
  tariff: { alpha: [12, 60, 2], speed: SPEED },
  media: { dim: [BACKGROUND_DIM[0], BACKGROUND_DIM[1], 5], tile: [16, 320, 8] },
  shapes: {
    alpha: [20, 60, 4],
    speed: SPEED,
    scale: [BACKGROUND_SCALE[0], BACKGROUND_SCALE[1], 10],
  },
};
/** Every bound within the file's own. */
for (const ranges of Object.values(KIND_RANGES))
  for (const [name, [from, to]] of Object.entries(ranges)) {
    const outer =
      {
        size: BACKGROUND_SIZE,
        step: BACKGROUND_STEP,
        alpha: BACKGROUND_ALPHA,
        speed: BACKGROUND_SPEED,
        tile: BACKGROUND_TILE,
        scale: BACKGROUND_SCALE,
      }[name as Exclude<BackgroundNumber, "dim">] ?? BACKGROUND_DIM;
    if (from < outer[0] || to > outer[1]) throw new Error(`background ${name}: ${from}-${to}`);
  }

/** A stored number within its kind's bounds, as the kind draws it. */
export function kindNumber(kind: LookBackground, name: BackgroundNumber, value: number): number {
  const range = KIND_RANGES[kind][name];
  return range ? Math.min(range[1], Math.max(range[0], value)) : value;
}

/**
 * Whether «Crisp pixels» is offered for these pictures: the built-in ones are smooth
 * renders, so only a picture of the shop's own needs it. A stored one can be turned off.
 */
export function offersPixels(
  pixelated: boolean | undefined,
  chosen: readonly (string | null | undefined)[]
): boolean {
  const named = chosen.filter(Boolean);
  return pixelated === true || !named.length || named.some((picture) => !isThemeBuiltin(picture));
}

const SCENES: ReadonlySet<string> = new Set(CHECKOUT_PICTURES.map((name) => `builtin:${name}`));

/**
 * Whether «Tiled» is offered for these pictures: an own one and a glass figure repeat as a
 * pattern, a built-in picture is a scene whose edges would show. A stored one stays offered.
 */
export function offersTiles(
  fit: string | undefined,
  chosen: readonly (string | null | undefined)[]
): boolean {
  return fit === "tile" || !chosen.some((picture) => picture && SCENES.has(picture));
}

/** More stops than this name only the ends and the chosen one: the others would overlap. */
const NAMED_STOPS = 7;

/**
 * The stops of a number's slider, labelled with its unit. A step that misses the lower
 * bound starts from the next even number (alpha: 5, 6, 8, …), so every default is a stop.
 */
export function numberStops(
  kind: LookBackground,
  name: BackgroundNumber,
  chosen = ""
): { value: string; label: string }[] {
  const [from, to, step] = KIND_RANGES[kind][name] ?? [0, 0, 1];
  const unit =
    name === "alpha" || name === "dim" || name === "scale" ? "%" : name === "speed" ? "" : " px";
  const stops = [from];
  for (let value = Math.ceil((from + 1) / step) * step; value <= to; value += step)
    stops.push(value);
  const values = withStop(stops, chosen === "" ? undefined : Number(chosen));
  return values.map((value, index) => {
    const named =
      values.length <= NAMED_STOPS ||
      index === 0 ||
      index === values.length - 1 ||
      String(value) === chosen;
    return { value: String(value), label: named ? `${value}${unit}` : "" };
  });
}

const BACKGROUND = "style.background";
/** What only the figures of the media library read. */
const FIGURE_PARAMS = ["tint", "scale"] as const;
/** The figures the drawing starts with: the owner sees at once what it is. */
const FIRST_FIGURES = ["shield", "globe", "spark"].map((name) => `builtin:${name}`);

/** The background a draft draws: its own, the one its glass brings, or the base's. */
export function draftBackground(builder: ThemeBuilder, baseKind: string): BuilderBackground {
  const own = keyValue(builder, BACKGROUND) as BuilderBackground | undefined;
  if (own?.kind) return own;
  const brought = ownBackground(builder.style?.material?.kind);
  return { ...own, kind: brought || (baseKind as LookBackground) || "plain" };
}

/**
 * A new kind: the numbers and places it does not read are dropped, the pictures are kept
 * for «Picture» only.
 */
export function withKind(builder: ThemeBuilder, kind: LookBackground): ThemeBuilder {
  const current = (keyValue(builder, BACKGROUND) as BuilderBackground | undefined) || {};
  const keep = new Set<string>([
    ...Object.keys(KIND_NUMBERS[kind]),
    ...KIND_PLACES[kind],
    ...(kind === "shapes" ? ["color_from", "color_to", "grain", "tint"] : []),
    ...(kind === "media" ? ["pixelated"] : []),
  ]);
  const params = Object.fromEntries(
    Object.entries(current.params || {}).filter(([name]) => keep.has(name))
  ) as BuilderBackgroundParams;
  // A drawing goes with its kind: another light has drawings of its own.
  const design = current.params?.design;
  if (design && BACKGROUND_DESIGNS[kind]?.includes(design)) params.design = design;
  if (params.design !== "figures") for (const name of FIGURE_PARAMS) delete params[name];
  // So does a motion: the shapes have fewer than the lights.
  if (kindMotion(kind, params.motion) === "none") delete params.motion;
  const next: BuilderBackground = { kind };
  if (Object.keys(params).length) next.params = params;
  const { figures, ...pictures } = current.media || {};
  if (kind === "media" && Object.keys(pictures).length) next.media = pictures;
  if (params.design === "figures" && figures?.length) next.media = { figures };
  return setKey(builder, BACKGROUND, next);
}

/**
 * A kind chosen by the owner: as it was before they looked at another one (`before`), and
 * nothing at all where the base draws the same, so the section differs in nothing again.
 */
export function chosenBackground(
  builder: ThemeBuilder,
  kind: LookBackground,
  before: BuilderBackground | undefined,
  baseKind: string
): ThemeBuilder {
  const next = before ? setKey(builder, BACKGROUND, before) : withKind(builder, kind);
  const plain = setKey(builder, BACKGROUND, undefined);
  return sameValue(keyValue(next, BACKGROUND), draftBackground(plain, baseKind)) ? plain : next;
}

/** A number or a place of the background; its default drops it. */
export function withParam(
  builder: ThemeBuilder,
  name:
    | BackgroundNumber
    | BackgroundPlaceParam
    | "design"
    | "color_from"
    | "color_to"
    | "grain"
    | "pixelated"
    | "tint",
  value: string | number | boolean | undefined
): ThemeBuilder {
  const kind = draftBackground(builder, "").kind || "plain";
  const fallback = KIND_NUMBERS[kind][name as BackgroundNumber];
  const own = value === fallback ? undefined : value;
  let next = builder;
  // Without a kind of its own the draft takes the one it draws first.
  if (!keyValue(builder, `${BACKGROUND}.kind`)) next = withKind(builder, kind);
  return setKey(next, `${BACKGROUND}.params.${name}`, own);
}

/** The figures behind the screens of a draft, the nearest first. */
export function draftFigures(builder: ThemeBuilder): string[] {
  return themeGlass(keyValue(builder, `${BACKGROUND}.media.figures`));
}

/** One of the figures changed, added after the last or, with "", taken away. */
export function withFigure(builder: ThemeBuilder, index: number, name: string): ThemeBuilder {
  const figures = draftFigures(builder);
  figures.splice(index, 1, ...(name ? [name] : []));
  return setKey(
    builder,
    `${BACKGROUND}.media.figures`,
    figures.length ? figures.slice(0, BACKGROUND_FIGURES) : undefined
  );
}

/** The glass in its own colours or in the theme's: its own needs no other two. */
export function withTint(builder: ThemeBuilder, own: boolean): ThemeBuilder {
  const next = withParam(builder, "tint", own ? "own" : undefined);
  return own ? withParam(withParam(next, "color_from", undefined), "color_to", undefined) : next;
}

/**
 * The drawing of a kind; its first, the core's own, drops it. Only the soft light of the
 * accent comes from a place of its choice: another drawing drops the place. So it does the
 * figures of the media library; theirs starts with a set (`figures`: the ones it had).
 */
export function withDesign(
  builder: ThemeBuilder,
  design: BgDesign,
  figures: readonly string[] = FIRST_FIGURES
): ThemeBuilder {
  const kind = draftBackground(builder, "").kind || "plain";
  const own = BACKGROUND_DESIGNS[kind]?.[0] === design;
  let next = withParam(builder, "design", own ? undefined : design);
  if (design === "figures")
    return setKey(next, `${BACKGROUND}.media.figures`, [
      ...(figures.length ? figures : FIRST_FIGURES),
    ]);
  if (kind === "shapes") {
    next = setKey(next, `${BACKGROUND}.media`, undefined);
    for (const name of FIGURE_PARAMS)
      next = setKey(next, `${BACKGROUND}.params.${name}`, undefined);
  }
  return own ? next : setKey(next, `${BACKGROUND}.params.place`, undefined);
}

/** The events of plugins a theme's effect may wait for (`appearance_events` of the admin list). */
export type AppearanceEvent = { id: string; label: string; plugin: string };

export function appearanceEvents(inventory: unknown): AppearanceEvent[] {
  const installations =
    inventory && typeof inventory === "object"
      ? (inventory as { installations?: unknown }).installations
      : null;
  if (!installations || typeof installations !== "object") return [];
  const out: AppearanceEvent[] = [];
  for (const [id, raw] of Object.entries(installations as Record<string, unknown>)) {
    const item = (raw || {}) as { enabled?: unknown; name?: unknown; appearance_events?: unknown };
    if (item.enabled === false || !Array.isArray(item.appearance_events)) continue;
    const plugin = typeof item.name === "string" && item.name ? item.name : id;
    for (const event of item.appearance_events as { id?: unknown; label?: unknown }[])
      if (typeof event?.id === "string" && typeof event.label === "string")
        out.push({ id: event.id, label: event.label, plugin });
  }
  return out;
}

const EFFECTS = "effects";

export function draftEffects(builder: ThemeBuilder): BuilderEffect[] {
  const effects = keyValue(builder, EFFECTS);
  return Array.isArray(effects) ? (effects as BuilderEffect[]) : [];
}

/** The effects of a draft, none written as none. */
export function withEffects(builder: ThemeBuilder, effects: BuilderEffect[]): ThemeBuilder {
  return setKey(builder, EFFECTS, effects.length ? effects : undefined);
}

/** A new effect: snow, always, under the content. */
export function addedEffect(builder: ThemeBuilder): ThemeBuilder {
  const effects = draftEffects(builder);
  if (effects.length >= EFFECTS_DRAWN) return builder;
  return withEffects(builder, [...effects, { id: "fall", params: { shape: "snow" } }]);
}

/** An effect changed in place: its time decides whether it keeps its days. */
export function changedEffect(
  builder: ThemeBuilder,
  index: number,
  change: Partial<BuilderEffect>
): ThemeBuilder {
  const effects = draftEffects(builder).map((effect, at) => {
    if (at !== index) return effect;
    const next: BuilderEffect = { ...effect, ...change };
    if (next.when === "always") delete next.when;
    if (next.when !== "dates") delete next.dates;
    else if (!next.dates) next.dates = defaultDates();
    if (next.params?.shape === "event" && !next.when?.startsWith("event:"))
      next.params = { ...next.params, shape: "snow" };
    return next;
  });
  return withEffects(builder, effects);
}

export function removedEffect(builder: ThemeBuilder, index: number): ThemeBuilder {
  return withEffects(
    builder,
    draftEffects(builder).filter((_, at) => at !== index)
  );
}

/** Days of the new year: a week before it to a week after. */
function defaultDates(): { from: string; to: string } {
  return { from: "12-24", to: "01-08" };
}

/** `MM-DD` of a date field's value (`YYYY-MM-DD`), "" for anything else. */
export function dayOfDate(value: string): string {
  const match = /^\d{4}-(\d{2}-\d{2})/.exec(value);
  return match ? match[1] : "";
}

/** A date field's value for `MM-DD`, in the current year. */
export function dateOfDay(day: string, year = new Date().getUTCFullYear()): string {
  return /^\d{2}-\d{2}$/.test(day) ? `${year}-${day}` : "";
}
