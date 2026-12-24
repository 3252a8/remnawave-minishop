import type { components } from "../api/openapi.generated";
import type { ChartRangeBounds } from "./chartRange.svelte";
import type { RevenuePoint } from "./revenueSeriesAgg";
import type { UserSource } from "./userSources";
import type { UsersFilter, UsersTariffFilter } from "./usersRouteFilters";

export type AudienceSnapshot = components["schemas"]["AdminAudienceSnapshotOut"];
/** How active subscriptions are split under the chart. */
export type AudienceView = "type" | "tariff" | "source";
/**
 * One part of the audience: a subscription type, a tariff or where users came from.
 * Trials belong to both the type and the tariff views.
 */
export type AudienceSegment =
  | Extract<UsersFilter, "paid" | "free">
  | Exclude<UsersTariffFilter, "all" | "no_subscription">
  | `source:${UserSource}`;

/** Users of a segment on a recorded day, or null when that day has no breakdown by tariff. */
export function audienceSegmentCount(
  row: AudienceSnapshot,
  segment: AudienceSegment | null
): number | null {
  if (segment === null) return row.total;
  if (segment === "paid" || segment === "free" || segment === "trial") return row[segment];
  if (isSourceSegment(segment)) {
    if (!row.sources) return null;
    const key = segment.slice("source:".length);
    return Object.hasOwn(row.sources, key) ? row.sources[key] : 0;
  }
  if (!row.tariffs) return null;
  // The snapshot keeps users without a tariff under an empty key.
  const key = segment === "no_tariff" ? "" : segment.slice("tariff:".length);
  return Object.hasOwn(row.tariffs, key) ? row.tariffs[key] : 0;
}

export function audienceSeries(
  rows: AudienceSnapshot[],
  segment: AudienceSegment | null
): RevenuePoint[] {
  return rows.flatMap((row) => {
    const amount = audienceSegmentCount(row, segment);
    return amount === null ? [] : [{ date: row.date, amount, total: row.total }];
  });
}

export function isTariffSegment(segment: AudienceSegment | null): boolean {
  return segment === "no_tariff" || Boolean(segment?.startsWith("tariff:"));
}

export function isSourceSegment(
  segment: AudienceSegment | null
): segment is `source:${UserSource}` {
  return Boolean(segment?.startsWith("source:"));
}

/**
 * The last day of the period whose breakdown was estimated after the fact: tariffs from
 * purchases, sources from current attributions.
 */
export function lastRestoredDay(
  rows: AudienceSnapshot[],
  period: ChartRangeBounds | null,
  breakdown: "tariffs" | "sources" = "tariffs"
): string | null {
  if (!period) return null;
  for (let i = rows.length - 1; i >= 0; i--) {
    const row = rows[i];
    if (row.date < period.min) break;
    const restored = breakdown === "tariffs" ? row.tariffs_restored : row.sources_restored;
    if (row.date <= period.max && restored) return row.date;
  }
  return null;
}
