/** Captions of a templated purchase window. */
import { isFreePlan, isTrafficPlan, type PeriodLike } from "$lib/checkout/resolve.js";
import { billingDurationDays } from "$lib/webapp/subscriptionPeriods.js";
import type { Translate } from "$lib/webapp/types.js";

/** What the summary bar says under the tariff and the period: how long it will last. */
export function checkoutBarDetail(
  plan: PeriodLike | null,
  gift: boolean,
  until: string,
  t: Translate
): string {
  if (gift) return isTrafficPlan(plan) ? "" : t("wa_co_from_activation");
  if (until) return t("wa_co_until", { date: until });
  const days = isFreePlan(plan) && !isTrafficPlan(plan) ? billingDurationDays(plan) : null;
  return days ? t("wa_co_free_subtitle", { days }) : "";
}

/** The subtitle of a templated purchase window. */
export function checkoutLayoutSubtitle(
  plan: PeriodLike | null,
  gift: boolean,
  description: string,
  t: Translate
): string {
  if (gift) return t("wa_gift_purchase_description");
  const days = isFreePlan(plan) && !isTrafficPlan(plan) ? billingDurationDays(plan) : null;
  return days ? t("wa_co_free_subtitle", { days }) : description;
}
