import { legacyMonthsToDays } from "../subscriptionPeriods";
import type { DemoRecord } from "./dataset";
import { demoTariffs } from "./state";

export function demoReferralBalances(referral: DemoRecord, currency: string | null): DemoRecord {
  const tariffs = (demoTariffs().tariffs || []) as DemoRecord[];
  let hasReward = false;
  function period(row: DemoRecord, key: unknown): DemoRecord {
    const tariff = tariffs.find((item) => item.key === key);
    const amounts = (tariff?.referral_referee_balance_minor || {}) as DemoRecord;
    const duration =
      tariff?.period_unit === "day"
        ? row.duration_days || legacyMonthsToDays(row.months)
        : row.months;
    const amount = currency ? Number(amounts[String(duration)] || 0) : 0;
    if (amount > 0) hasReward = true;
    return { ...row, referee_balance_minor: amount };
  }
  const details = (referral.bonus_details || []) as DemoRecord[];
  const bonus_details = details.map((item) => {
    if (Array.isArray(item.details))
      return {
        ...item,
        details: item.details.map((row: DemoRecord) => period(row, item.tariff_key)),
      };
    return period(item, item.tariff_key);
  });
  return { ...referral, bonus_details, referee_reward_currency: hasReward ? currency : null };
}
