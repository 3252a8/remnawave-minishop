/**
 * Effects of the core over the background (`effects[]` of `builder.json`): today
 * `fall`, shapes falling over the screens. Each has a time: always, between two
 * days of the year (UTC, `MM-DD`, across the new year too) or while an event of a
 * plugin runs (`event:<plugin>.<event>`). The core draws them with CSS only
 * (`styles/effects/fall.css`, `/webapp-looks/effect-fall.css`): every effect due now
 * on a layer of its own, up to EFFECTS_DRAWN at once. Mirrors
 * `backend/config/theme_packages/builder_effects.py`.
 */
export const EFFECT_IDS = ["fall"] as const;
export const FALL_SHAPES = ["snow", "heart", "star", "gift", "bolt", "garland", "event"] as const;
export const FALL_AMOUNTS = ["few", "many"] as const;
export const FALL_LAYERS = ["behind", "over"] as const;
export const EFFECTS_LIMIT = 4;
/** The effects drawn at once, and so the editor's limit: each is a layer of the shell. */
export const EFFECTS_DRAWN = 3;
export type FallShape = (typeof FALL_SHAPES)[number];
export type FallAmount = (typeof FALL_AMOUNTS)[number];
export type FallLayer = (typeof FALL_LAYERS)[number];

const DAY = /^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/;
const WHEN = /^(always|dates|event:[a-z0-9][a-z0-9_.-]{0,63}\.[a-z][a-z0-9_-]{0,31})$/;

export type BuilderEffect = {
  id: (typeof EFFECT_IDS)[number];
  params?: { shape?: FallShape; amount?: FallAmount; layer?: FallLayer };
  /** `always`, `dates` or `event:<plugin>.<event>`. */
  when?: string;
  dates?: { from: string; to: string };
};

/** An effect of a theme entry (`effects`): what it draws and when. */
export type ThemeEffect = {
  id: "fall";
  when: string;
  shape?: FallShape;
  amount?: FallAmount;
  layer?: FallLayer;
  from?: string;
  to?: string;
};

/** `effects` of the theme entry, as `effects_entries()`. */
export function effectsEntries(effects: readonly BuilderEffect[] | undefined): ThemeEffect[] {
  return (effects || []).map((effect) => ({
    id: effect.id,
    when: effect.when || "always",
    ...Object.fromEntries(Object.entries(effect.params || {}).filter(([, value]) => value)),
    ...(effect.dates ? { from: effect.dates.from, to: effect.dates.to } : {}),
  }));
}

/** A real day of the year (29 February too). */
export function dayOfYear(value: unknown): value is string {
  if (typeof value !== "string" || !DAY.test(value)) return false;
  const [month, day] = value.split("-").map(Number);
  return new Date(Date.UTC(2024, month - 1, day)).getUTCDate() === day;
}

/** Whether `MM-DD` lies between two days of the year, both included, across the new year too. */
export function dayIn(today: string, from: string, to: string): boolean {
  return from <= to ? from <= today && today <= to : today >= from || today <= to;
}

/** Today in UTC, as `MM-DD`. */
export function todayUtc(now = new Date()): string {
  return now.toISOString().slice(5, 10);
}

/** The effects of a theme entry, read leniently like the server (`ThemeEffect`). */
export function themeEffects(entry: unknown): ThemeEffect[] {
  const raw =
    entry && typeof entry === "object" ? (entry as { effects?: unknown }).effects : undefined;
  const out: ThemeEffect[] = [];
  for (const item of Array.isArray(raw) ? raw : []) {
    if (!item || typeof item !== "object") continue;
    const effect = item as Record<string, unknown>;
    if (effect.id !== "fall" || typeof effect.when !== "string" || !WHEN.test(effect.when))
      continue;
    const pick = <T extends string>(name: string, values: readonly T[]) =>
      (values as readonly unknown[]).includes(effect[name]) ? (effect[name] as T) : undefined;
    out.push({
      id: "fall",
      when: effect.when,
      shape: pick("shape", FALL_SHAPES),
      amount: pick("amount", FALL_AMOUNTS),
      layer: pick("layer", FALL_LAYERS),
      from: dayOfYear(effect.from) ? effect.from : undefined,
      to: dayOfYear(effect.to) ? effect.to : undefined,
    });
  }
  return out.slice(0, EFFECTS_LIMIT);
}

/** The effect drawn now: its shape, amount and layer. */
export type ActiveFall = {
  shape: Exclude<FallShape, "event">;
  amount: FallAmount;
  layer: FallLayer;
};

/**
 * The effects of a theme whose time holds, in their order, up to EFFECTS_DRAWN: always,
 * today between their days, or while the plugin's event they name goes on (with the
 * event's shape, if it says one). The same effect twice is drawn once.
 */
export function activeFalls(
  effects: readonly ThemeEffect[],
  today: string,
  signals: Readonly<Record<string, { shape?: FallShape }>>
): ActiveFall[] {
  const out: ActiveFall[] = [];
  for (const effect of effects) {
    let shape: FallShape = effect.shape || "snow";
    if (effect.when === "dates") {
      if (!effect.from || !effect.to || !dayIn(today, effect.from, effect.to)) continue;
    } else if (effect.when.startsWith("event:")) {
      const signal = signals[effect.when.slice("event:".length)];
      if (!signal) continue;
      if (shape === "event") shape = signal.shape || "snow";
    }
    const fall: ActiveFall = {
      shape: shape === "event" ? "snow" : shape,
      amount: effect.amount || "few",
      // The garland has the top edge to itself: there is nothing for it to lie over.
      layer: shape === "garland" ? "behind" : effect.layer || "behind",
    };
    if (out.some((other) => JSON.stringify(other) === JSON.stringify(fall))) continue;
    out.push(fall);
    if (out.length === EFFECTS_DRAWN) break;
  }
  return out;
}

/** The first effect due now: the one the shell's attributes name (`effectAttributes`). */
export function activeFall(
  effects: readonly ThemeEffect[],
  today: string,
  signals: Readonly<Record<string, { shape?: FallShape }>>
): ActiveFall | null {
  return activeFalls(effects, today, signals)[0] ?? null;
}

/** The shell attributes of the first effect drawn now (none without one): a theme's hook. */
export function effectAttributes(active: ActiveFall | null): Record<string, string> {
  return active
    ? {
        "data-effect-fall": active.shape,
        "data-effect-fall-amount": active.amount,
        "data-effect-fall-layer": active.layer,
      }
    : {};
}

/** The style sheet of the falling shapes, loaded only while an effect is drawn. */
export const FALL_STYLE_SHEET = "effect-fall";
