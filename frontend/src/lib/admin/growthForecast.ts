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
const quantile = (sorted: number[], share: number) =>
  sorted[Math.floor(share * (sorted.length - 1))] ?? 0;

/** One value per calendar day; a day without a snapshot keeps the previous value. */
function dailyValues(points: RevenuePoint[]): number[] {
  const values: number[] = [];
  const start = points.length ? noon(points[0].date) : 0;
  for (const point of points) {
    const index = Math.round((noon(point.date) - start) / DAY_MS);
    while (values.length < index) values.push(values[values.length - 1]);
    values[index] = point.amount;
  }
  return values;
}

/**
 * Continues the growth of the last 30 days for another 30. The range comes from the errors
 * the same calculation would have made on this history. Null when there is too little of it.
 */
export function growthForecast(points: RevenuePoint[]): GrowthForecast | null {
  const values = dailyValues(points);
  const last = values.length - 1;
  const errors: number[] = [];
  const first = Math.max(FORECAST_DAYS, last - FORECAST_DAYS - CHECK_DAYS);
  for (let day = first; day + FORECAST_DAYS <= last; day += CHECK_STEP) {
    const guess = 2 * values[day] - values[day - FORECAST_DAYS];
    if (values[day] >= MIN_VALUE && guess > 0)
      errors.push(Math.abs(values[day + FORECAST_DAYS] - guess) / guess);
  }
  errors.sort((a, b) => a - b);
  const now = values[last] ?? 0;
  if (errors.length < MIN_CHECKS || now < MIN_VALUE) return null;

  const before = values[last - FORECAST_DAYS];
  const wideError = quantile(errors, 0.9);
  const today = noon(points[points.length - 1].date);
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
  return { days, now, before, typicalError: quantile(errors, 0.5), wideError };
}
