import type { components } from "../api/openapi.generated";
import type { PromoEffectSource } from "./promoEffectDisplay";

export type PromoDraft = Omit<components["schemas"]["PromoCreateBody"], "valid_days"> & {
  valid_days: number;
};

export function hasFixedGrant(promo: PromoEffectSource): boolean {
  return (
    Number(promo.bonus_days || 0) > 0 ||
    Number(promo.regular_traffic_gb || 0) > 0 ||
    Number(promo.premium_traffic_gb || 0) > 0
  );
}

export function effectUsesCheckout(promo: PromoEffectSource): boolean {
  return (
    Boolean(promo.bonus_requires_payment) ||
    Number(promo.discount_percent || 0) > 0 ||
    Number(promo.duration_multiplier || 1) > 1 ||
    Number(promo.traffic_multiplier || 1) > 1
  );
}

export function allowsRepeatPurchases(
  draft: PromoDraft | components["schemas"]["PromoUpdateBody"]
): boolean {
  return (
    !draft.partner_enabled &&
    !draft.new_customers_only &&
    !draft.balance_amount_minor &&
    !draft.target_tariff_key &&
    Number(draft.discount_percent || 0) < 100 &&
    effectUsesCheckout(draft)
  );
}

export type CreateNumberField =
  PromoEffectKind | "min_subscription_days" | "min_traffic_gb" | "max_activations" | "valid_days";
export type PromoEffectKind =
  | "bonus_days"
  | "balance_amount_minor"
  | "regular_traffic_gb"
  | "premium_traffic_gb"
  | "discount_percent"
  | "duration_multiplier"
  | "traffic_multiplier";

function positiveNumber(
  value: number | string | null | undefined,
  fallback: number,
  minimum = 0
): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > minimum ? parsed : fallback;
}

export function toggledEffectPatch(
  kind: PromoEffectKind,
  checked: boolean,
  source: PromoEffectSource
): Partial<PromoDraft> {
  if (kind === "balance_amount_minor") {
    if (!checked) return { balance_amount_minor: 0 };
    return {
      balance_amount_minor: -1,
      bonus_days: 0,
      regular_traffic_gb: 0,
      premium_traffic_gb: 0,
      discount_percent: null,
      duration_multiplier: null,
      traffic_multiplier: null,
      bonus_requires_payment: false,
      applies_to: "all",
      min_subscription_months: null,
      min_subscription_days: null,
      subscription_tariff_key: null,
      exact_subscription_days: null,
      min_traffic_gb: null,
      partner_id: null,
      partner_enabled: false,
    };
  }
  const values: Record<Exclude<PromoEffectKind, "balance_amount_minor">, number | null> = {
    bonus_days: checked ? Math.max(1, Math.trunc(positiveNumber(source.bonus_days, 7))) : 0,
    regular_traffic_gb: checked ? positiveNumber(source.regular_traffic_gb, 50) : 0,
    premium_traffic_gb: checked ? positiveNumber(source.premium_traffic_gb, 20) : 0,
    discount_percent: checked ? positiveNumber(source.discount_percent, 10) : null,
    duration_multiplier: checked ? positiveNumber(source.duration_multiplier, 2, 1) : null,
    traffic_multiplier: checked ? positiveNumber(source.traffic_multiplier, 2, 1) : null,
  };
  return { [kind]: values[kind] } as Partial<PromoDraft>;
}
