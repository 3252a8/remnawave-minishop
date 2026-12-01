import {
  filterDailyByIsoRange,
  filterRevenueByPreset,
  inclusiveDaySpan,
  isRevenueGranularity,
  isRevenuePreset,
  type RevenueGranularity,
  type RevenuePoint,
  type RevenuePreset,
} from "./revenueSeriesAgg";
import type { CustomRangeApply } from "./statsDerivations";

export type ChartRangeBounds = { min: string; max: string };

/** First and last day of an ascending daily series, or null when it is empty. */
export function chartRangeBounds(points: RevenuePoint[]): ChartRangeBounds | null {
  return points.length ? { min: points[0].date, max: points[points.length - 1].date } : null;
}

/**
 * Period, custom date range and step of a dashboard chart. Every chart with the
 * dashboard period controls keeps its choice in one of these, so the presets,
 * the custom range and the hints behave the same everywhere.
 */
export class ChartRange {
  mode = $state<"preset" | "custom">("preset");
  preset = $state<RevenuePreset>(14);
  custom = $state<{ from: string; to: string } | null>(null);
  granularity = $state<RevenueGranularity>("day");
  popoverOpen = $state(false);

  constructor(preset: RevenuePreset = 14) {
    this.preset = preset;
  }

  setPreset = (value: unknown): void => {
    const next = value === "all" ? "all" : Number(value);
    if (!isRevenuePreset(next)) return;
    this.mode = "preset";
    this.preset = next;
    this.popoverOpen = false;
  };

  applyCustom = ({ fromIso, toIso }: CustomRangeApply): void => {
    this.mode = "custom";
    this.custom = { from: fromIso, to: toIso };
  };

  setGranularity = (value: unknown): void => {
    if (isRevenueGranularity(value)) this.granularity = value;
  };

  /** Daily points inside the chosen period; presets end on the last recorded day. */
  select(points: RevenuePoint[], bounds: ChartRangeBounds | null): RevenuePoint[] {
    if (!points.length) return [];
    if (this.mode === "custom" && this.custom) {
      return filterDailyByIsoRange(points, this.custom.from, this.custom.to);
    }
    return filterRevenueByPreset(points, this.preset, bounds?.max);
  }

  /** A preset longer than the recorded history. */
  shortfall(daysAvailable: number): boolean {
    return this.mode === "preset" && this.preset !== "all" && daysAvailable < this.preset;
  }

  get customDaySpan(): number {
    return this.mode === "custom" && this.custom
      ? inclusiveDaySpan(this.custom.from, this.custom.to)
      : 0;
  }

  get hintKey(): string {
    if (this.granularity === "week") return "stats_revenue_chart_hint_week";
    if (this.granularity === "month") return "stats_revenue_chart_hint_month";
    if (this.granularity === "year") return "stats_revenue_chart_hint_year";
    return "stats_revenue_chart_hint";
  }
}
