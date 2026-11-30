const DAY_SECONDS = 86_400;
/** uPlot's own month and year tick increments, in seconds. */
const MONTH_SECONDS = 30 * DAY_SECONDS;
const YEAR_SECONDS = 365 * DAY_SECONDS;
/**
 * Calendar months are 28–31 days long while uPlot's month increment is a fixed
 * 30 days, so a gap a little under the increment still counts as one step.
 */
const GAP_TOLERANCE = 0.9;

function utcMonthKey(x: number): number {
  const date = new Date(x * 1000);
  return date.getUTCFullYear() * 12 + date.getUTCMonth();
}

function utcYearKey(x: number): number {
  return new Date(x * 1000).getUTCFullYear();
}

function startsPeriod(x: number, byYear: boolean): boolean {
  const date = new Date(x * 1000);
  return date.getUTCDate() === 1 && (!byYear || date.getUTCMonth() === 0);
}

/**
 * Picks x-axis splits (unix seconds) from the chart's own data points, so every
 * label sits under a point instead of on a local-midnight tick between two.
 *
 * `foundIncr` is the increment uPlot chose for the plot width; consecutive
 * splits stay at least that far apart, which keeps uPlot's label density. Once
 * the increment reaches a month (or a year), labels go to the first point of
 * each calendar month (or year), the way uPlot aligns its own ticks.
 */
export function dataAlignedTimeSplits(xs: ArrayLike<number>, foundIncr: number): number[] {
  const values = Array.from(xs, Number).filter((x) => Number.isFinite(x));
  if (values.length <= 1) return values;

  let candidates = values;
  if (foundIncr >= MONTH_SECONDS) {
    const byYear = foundIncr >= YEAR_SECONDS;
    const periodKey = byYear ? utcYearKey : utcMonthKey;
    const periodStarts = values.filter((x, index) =>
      index === 0 ? startsPeriod(x, byYear) : periodKey(x) !== periodKey(values[index - 1])
    );
    if (periodStarts.length) candidates = periodStarts;
  }

  const minGap = Math.max(0, foundIncr) * GAP_TOLERANCE;
  const splits: number[] = [];
  for (const x of candidates) {
    const previous = splits[splits.length - 1];
    if (previous === undefined || x - previous >= minGap) splits.push(x);
  }
  return splits;
}
