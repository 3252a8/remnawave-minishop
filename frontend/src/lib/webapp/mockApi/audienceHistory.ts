import type { AudienceSnapshot } from "../../admin/audienceBreakdown";
import type { ActiveTariff } from "../../admin/subscriptionPlans";
import { USER_SOURCES } from "../../admin/userSources";

type Audience = {
  active_subscriptions: number;
  trial_users: number;
  free_subscription_users: number;
};

const DAYS = 240;
/** Days before the demo store began to record tariffs: their split is an estimate. */
const RESTORED_DAYS = 225;

export function fallbackAudienceStats() {
  const users = {
    total_users: 248,
    active_today: 9,
    active_subscriptions: 172,
    paid_subscriptions: 141,
    trial_users: 8,
    free_subscription_users: 23,
    inactive_users: 76,
    expired_subscription_users: 31,
    banned_users: 3,
    referral_users: 34,
  };
  const sources = { self: 118, invited: 34, ad: 12, partner: 8 };
  return {
    users,
    active_sources: sources,
    audience_history: mockAudienceHistory(users, [], sources),
  };
}

export function demoAudienceStats(
  filterUsers: (params: URLSearchParams) => readonly unknown[],
  tariffs: ActiveTariff[]
) {
  const count = (filter: string) => filterUsers(new URLSearchParams({ filter })).length;
  const users = {
    total_users: count("active"),
    active_today: count("active_today"),
    banned_users: count("banned"),
    referral_users: count("referred"),
    active_subscriptions: count("active_subscription"),
    paid_subscriptions: count("paid"),
    trial_users: count("trial"),
    free_subscription_users: count("free"),
    inactive_users: count("inactive_subscription"),
    expired_subscription_users: count("expired_subscription"),
  };
  const sources = Object.fromEntries(
    USER_SOURCES.map((source) => [
      source,
      filterUsers(new URLSearchParams({ filter: "active_subscription", source })).length,
    ])
  );
  return {
    users,
    active_tariffs: tariffs,
    active_sources: sources,
    audience_history: mockAudienceHistory(users, tariffs, sources),
  };
}

/** History that ends with the same numbers as the cards under the chart. */
function mockAudienceHistory(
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
        : Math.max(0, Math.round(count * Math.exp(-age * 0.008) + Math.sin(index / wave) * 2));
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
