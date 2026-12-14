import type { components } from "../api/openapi.generated";
import type { ChartRangeBounds } from "./chartRange.svelte";
import type { RevenuePoint } from "./revenueSeriesAgg";
import type { UsersFilter, UsersTariffFilter } from "./usersRouteFilters";

export type AudienceSnapshot = components["schemas"]["AdminAudienceSnapshotOut"];
/** How active subscriptions are split under the chart. */
export type AudienceView = "type" | "tariff";
/** One part of the audience: a subscription type or a tariff. Trials belong to both views. */
export type AudienceSegment =
  Extract<UsersFilter, "paid" | "free"> | Exclude<UsersTariffFilter, "all" | "no_subscription">;

/** Users of a segment on a recorded day, or null when that day has no breakdown by tariff. */
export function audienceSegmentCount(
  row: AudienceSnapshot,
  segment: AudienceSegment | null
): number | null {
  if (segment === null) return row.total;
  if (segment === "paid" || segment === "free" || segment === "trial") return row[segment];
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

/** The last day whose tariffs were estimated from purchases, when the period includes one. */
export function lastRestoredDay(
  rows: AudienceSnapshot[],
  period: ChartRangeBounds | null
): string | null {
  if (!period) return null;
  for (let i = rows.length - 1; i >= 0; i--) {
    const row = rows[i];
    if (row.date < period.min) break;
    if (row.date <= period.max && row.tariffs_restored) return row.date;
  }
  return null;
}
