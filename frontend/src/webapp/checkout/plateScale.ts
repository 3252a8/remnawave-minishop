/**
 * The little bars on a plate: the tariffs beside each other by their traffic, or
 * the places for devices one has and gets. They are drawn only when they say
 * something true, so limits that cannot be compared have none.
 */
import type { CheckoutTariffOption } from "./checkoutTariffs.js";

export type PlateBar = {
  /** 0 to 1. */
  height: number;
  /** `on`: in the scale's colour, `had`: there before, `off`: an empty place. */
  state: "on" | "had" | "off";
};
export type PlateScale = {
  bars: readonly PlateBar[];
  /** #rrggbb of the bars that are on; empty: the window's own. */
  color: string;
};

const MAX_TARIFFS = 8;
const MAX_PLACES = 16;
/** The lowest bar is still a bar. */
const LEAST = 0.24;
/** Unlimited is the whole height, and the biggest of the others stays under it. */
const UNDER_UNLIMITED = 0.8;

/** From the weakest to the best. */
const LEVELS = ["#ff5460", "#ff923c", "#fad038", "#a6e048", "#2ed68c"];

const channels = (hex: string) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));

/** A colour of the way from red to green, 0 to 1. */
export function levelColor(level: number): string {
  const exact = Math.min(1, Math.max(0, level)) * (LEVELS.length - 1);
  const at = Math.min(LEVELS.length - 2, Math.floor(exact));
  const [from, to] = [channels(LEVELS[at]), channels(LEVELS[at + 1])];
  return `#${from
    .map((value, index) => Math.round(value + (to[index] - value) * (exact - at)))
    .map((value) => value.toString(16).padStart(2, "0"))
    .join("")}`;
}

/**
 * One bar for every tariff, lowest first, filled up to the chosen one. Nothing when
 * there is nothing to compare: one tariff, too many, all alike, or limits that start
 * over at different times.
 */
export function tariffScale(
  tariffs: readonly CheckoutTariffOption[],
  key: string
): PlateScale | null {
  if (tariffs.length < 2 || tariffs.length > MAX_TARIFFS) return null;
  const limits = tariffs.map((tariff) => {
    const fact = tariff.facts.find((item) => item.kind === "traffic");
    if (!fact || (!fact.unlimited && !(Number(fact.units) > 0))) return null;
    return {
      key: tariff.key,
      units: fact.unlimited ? Infinity : Number(fact.units),
      period: fact.unlimited ? null : fact.period || "",
    };
  });
  const known = limits.filter((limit) => limit !== null);
  if (known.length < tariffs.length) return null;
  const periods = new Set(known.map((limit) => limit.period).filter((period) => period !== null));
  if (periods.size > 1) return null;
  const sorted = [...known].sort((a, b) => (a.units === b.units ? 0 : a.units < b.units ? -1 : 1));
  const steps = [...new Set(sorted.map((limit) => limit.units))];
  const own = sorted.find((limit) => limit.key === key);
  if (steps.length < 2 || !own) return null;

  const finite = steps.filter(Number.isFinite);
  const top = finite.length < steps.length ? UNDER_UNLIMITED : 1;
  const most = Math.max(...finite);
  return {
    bars: sorted.map(({ units }) => ({
      height: Number.isFinite(units) ? LEAST + (top - LEAST) * Math.sqrt(units / most) : 1,
      state: units <= own.units ? "on" : "off",
    })),
    color: levelColor(steps.indexOf(own.units) / (steps.length - 1)),
  };
}

/** One bar for every place: the customer's own, and the new ones in colour. */
export function placesScale(had: number, total: number): PlateScale | null {
  if (!Number.isInteger(had) || !Number.isInteger(total)) return null;
  if (total <= had || had < 0 || total > MAX_PLACES) return null;
  return {
    bars: Array.from({ length: total }, (_, index) => ({
      height: 1,
      state: index < had ? "had" : "on",
    })),
    color: "",
  };
}
