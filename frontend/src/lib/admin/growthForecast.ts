import type { RevenuePoint } from "./revenueSeriesAgg";

/** A day ahead: the expected value and its likely range. */
export type ForecastPoint = RevenuePoint & { low: number; high: number };

export type GrowthForecast = {
  days: ForecastPoint[];
  now: number;
  /** The value one horizon ago, from which the growth is taken. */
  before: number;
  /** Median error of the same calculation on past days, as a share of the forecast. */
  typicalError: number;
  /** The error that nine past checks out of ten stayed within. */
  wideError: number;
};

export const FORECAST_DAYS = 30;
const DAY_MS = 86_400_000;
const CHECK_STEP = 7;
const CHECK_DAYS = 180;
const MIN_CHECKS = 8;
const MIN_VALUE = 10;

const noon = (iso: string) => Date.parse(`${iso}T12:00:00Z`);

/**
 * Continues the growth of the last 30 days for another 30. The range comes from the errors
 * the same calculation would have made on this history. Null when there is too little of it.
 */
export function growthForecast(points: RevenuePoint[]): GrowthForecast | null {
  const latest = points.at(-1);
  if (!latest || latest.amount < MIN_VALUE) return null;
  const today = noon(latest.date);
  const now = latest.amount;
  const values = new Map(points.map(({ date, amount }) => [noon(date), amount]));
  const daysAgo = (days: number) => values.get(today - days * DAY_MS);
  const before = daysAgo(FORECAST_DAYS);
  if (before === undefined) return null;

  // Only test against recorded counts. Carrying a snapshot across gaps produces
  // artificial stretches of perfect predictions even with very little history.
  const errors: number[] = [];
  for (let day = 0; day <= CHECK_DAYS; day += CHECK_STEP) {
    const actual = daysAgo(day);
    const base = daysAgo(day + FORECAST_DAYS);
    const prior = daysAgo(day + 2 * FORECAST_DAYS);
    if (actual === undefined || base === undefined || prior === undefined || base < MIN_VALUE)
      continue;
    const guess = 2 * base - prior;
    if (guess > 0) errors.push(Math.abs(actual - guess) / guess);
  }
  if (errors.length < MIN_CHECKS) return null;
  errors.sort((a, b) => a - b);
  const middle = Math.floor(errors.length / 2);
  const typicalError = (errors[middle] + errors[errors.length - 1 - middle]) / 2;
  // The upper bound must cover at least nine out of ten observed errors.
  const wideError = errors[Math.ceil(0.9 * errors.length) - 1];
  const days: ForecastPoint[] = [];
  for (let ahead = 1; ahead <= FORECAST_DAYS; ahead++) {
    const amount = Math.max(0, now + ((now - before) * ahead) / FORECAST_DAYS);
    // Errors of a trend grow with the square root of the distance.
    const spread = wideError * Math.sqrt(ahead / FORECAST_DAYS);
    days.push({
      date: new Date(today + ahead * DAY_MS).toISOString().slice(0, 10),
      amount,
      low: amount * (1 - Math.min(1, spread)),
      high: amount * (1 + spread),
    });
  }
  return { days, now, before, typicalError, wideError };
}
