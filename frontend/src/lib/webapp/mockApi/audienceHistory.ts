import type { AudienceSnapshot } from "../../admin/audienceBreakdown";
import type { ActiveTariff } from "../../admin/subscriptionPlans";

type Audience = {
  active_subscriptions: number;
  trial_users: number;
  free_subscription_users: number;
};

const DAYS = 45;
/** Days before the demo store began to record tariffs: their split is an estimate. */
const RESTORED_DAYS = 30;

/** History that ends with the same numbers as the cards under the chart. */
export function mockAudienceHistory(
  audience: Audience,
  tariffs: ActiveTariff[] = [],
  sources: Record<string, number> = {}
): AudienceSnapshot[] {
  const now = new Date();
  return Array.from({ length: DAYS }, (_, index) => {
    const age = DAYS - 1 - index;
    const day = new Date(now);
    day.setUTCDate(now.getUTCDate() - age);
    const earlier = (count: number, wave: number) =>
      age === 0
        ? count
        : Math.max(0, Math.round(count * (1 - age * 0.008) + Math.sin(index / wave) * 2));
    const trial = earlier(audience.trial_users, 2);
    const split: Record<string, number> = {};
    for (const [order, row] of tariffs.entries()) {
      if (row.kind === "trial") continue;
      split[row.tariff_key ?? ""] = row.active_users ? earlier(row.active_users, 3 + order) : 0;
    }
    const outsideTrial = tariffs.length
      ? Object.values(split).reduce((sum, count) => sum + count, 0)
      : earlier(audience.active_subscriptions - audience.trial_users, 3);
    const free = Math.min(outsideTrial, audience.free_subscription_users);
    const total = outsideTrial + trial;
    // Invitations, ads and partners follow their own curves; everyone else came on their own.
    const bySource: Record<string, number> = {};
    for (const [order, [source, count]] of Object.entries(sources).entries()) {
      if (source !== "self") bySource[source] = earlier(count, 4 + order);
    }
    const attributed = Object.values(bySource).reduce((sum, count) => sum + count, 0);
    bySource.self = Math.max(0, total - attributed);
    return {
      date: day.toISOString().slice(0, 10),
      total,
      paid: outsideTrial - free,
      trial,
      free,
      tariffs: tariffs.length ? split : null,
      tariffs_restored: tariffs.length > 0 && index < RESTORED_DAYS,
      sources: Object.keys(sources).length ? bySource : null,
      sources_restored: Object.keys(sources).length > 0 && index < RESTORED_DAYS,
    };
  });
}
