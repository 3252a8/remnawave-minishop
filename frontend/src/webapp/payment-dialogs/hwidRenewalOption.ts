/** Caption of the "renew extra devices" option of the purchase dialog. */
import { formatCompactNumber } from "$lib/webapp/formatters.js";
import { isSubscriptionPlan, priceLabel } from "$lib/webapp/tariffs.js";
import type { PlanView, SubscriptionView, Translate } from "$lib/webapp/types.js";

/** Same shape as `CheckoutRenewalOption` of CheckoutPeriodOptions.svelte. */
type CheckoutRenewalOption = { label: string; hint: string; bonusLabel: string; warning: string };

export function hwidRenewalOptionFor(
  plan: PlanView | null,
  subscription: SubscriptionView,
  method: string,
  t: Translate
): CheckoutRenewalOption {
  const renewal = plan?.hwid_renewal?.available ? plan.hwid_renewal : null;
  const price = renewal
    ? priceLabel(
        {
          price: renewal.price || 0,
          stars_price: renewal.stars_price,
          currency: renewal.currency || plan?.currency,
        },
        method
      )
    : "";
  const count = Number(renewal?.device_count || subscription?.extra_hwid_devices || 0);
  const bonusGb = Number(renewal?.traffic_bonus_gb || 0);
  const desync = Boolean(
    subscription?.device_topup_renewal_available &&
    subscription?.extra_hwid_devices_valid_until_text
  );
  return {
    label: t("wa_hwid_devices_renewal_checkbox", { count, price }),
    hint:
      renewal?.valid_from_text && renewal?.valid_until_text
        ? t("wa_hwid_devices_renewal_checkbox_hint", {
            from: renewal.valid_from_text,
            to: renewal.valid_until_text,
          })
        : t("wa_hwid_devices_renewal_checkbox_hint_short"),
    bonusLabel:
      bonusGb > 0 ? t("wa_hwid_devices_traffic_bonus", { gb: formatCompactNumber(bonusGb) }) : "",
    warning: desync
      ? t("wa_hwid_devices_desync_notice", {
          date: subscription.extra_hwid_devices_valid_until_text,
        })
      : "",
  };
}

/** Whether a plan can renew the customer's extra devices with this payment method. */
export function hwidRenewalAvailable(
  plan: PlanView | null,
  subscription: SubscriptionView,
  starsMethod: boolean
): boolean {
  const renewal = plan?.hwid_renewal?.available ? plan.hwid_renewal : null;
  if (!subscription?.active || !isSubscriptionPlan(plan) || !renewal) return false;
  return Number((starsMethod ? renewal.stars_price : renewal.price) || 0) > 0;
}

/** The note for extra devices that end sooner than the subscription being bought. */
export function hwidRenewalUnavailableNote(
  plan: PlanView | null,
  subscription: SubscriptionView,
  t: Translate
): string {
  const count = Number(subscription?.extra_hwid_devices || 0);
  if (!subscription?.active || !(count > 0) || !isSubscriptionPlan(plan)) return "";
  return t("wa_hwid_devices_renewal_unavailable", {
    count,
    date: subscription.extra_hwid_devices_valid_until_text || "",
  });
}

/** The plan with the extra-device renewal added to its price. */
export function planWithHwidRenewal(plan: PlanView): PlanView {
  const renewal = plan.hwid_renewal?.available ? plan.hwid_renewal : null;
  if (!renewal) return plan;
  const withRenewal: PlanView = {
    ...plan,
    price: Number(plan.price || 0) + Number(renewal.price || 0),
  };
  if (Number(plan.stars_price || 0) > 0 && Number(renewal.stars_price || 0) > 0) {
    withRenewal.stars_price = Number(plan.stars_price || 0) + Number(renewal.stars_price || 0);
  }
  return withRenewal;
}
