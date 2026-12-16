import { paymentProviderLabel } from "$lib/admin/paymentTable.js";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

/** Subscription providers that are not payment methods. */
const SUBSCRIPTION_SOURCES: Record<string, [key: string, fallback: string]> = {
  admin: ["user_subscription_source_admin", "Administrator"],
  bonus: ["user_subscription_source_bonus", "Bonus"],
  offline: ["user_subscription_source_offline", "Outside the shop"],
  promo: ["user_subscription_source_promo", "Promo code"],
  referral: ["user_subscription_source_referral", "Referral program"],
  trial: ["user_subscription_source_trial", "Trial"],
};

/** Values of `tariff_binding_source` written by the subscription service. */
const TARIFF_BINDING_SOURCES: Record<string, [key: string, fallback: string]> = {
  admin: ["user_tariff_binding_admin", "Assigned by administrator"],
  payment: ["user_tariff_binding_payment", "Payment"],
  promo: ["user_tariff_binding_promo", "Promo code"],
  user: ["user_tariff_binding_user", "Changed by the user"],
};

/**
 * Sources of subscriptions nobody paid for. The dashboard counts them as free; recording a
 * payment made outside the shop turns them into paid ones.
 */
const UNPAID_SUBSCRIPTION_SOURCES = new Set(["", "admin", "promo", "referral", "bonus"]);

export function isUnpaidSubscriptionSource(provider: unknown): boolean {
  const raw = typeof provider === "string" ? provider.trim().toLowerCase() : "";
  return UNPAID_SUBSCRIPTION_SOURCES.has(raw);
}

/** Who granted the subscription: a payment provider name or a translated source. */
export function subscriptionProviderLabel(provider: unknown, at: Translate): string {
  const raw = typeof provider === "string" ? provider.trim() : "";
  if (!raw) return "—";
  const source = SUBSCRIPTION_SOURCES[raw.toLowerCase()];
  return source ? at(source[0], {}, source[1]) : paymentProviderLabel(raw, at);
}

/** How the tariff got bound to the subscription; unknown future values stay readable as-is. */
export function tariffBindingSourceLabel(source: unknown, at: Translate): string {
  const raw = typeof source === "string" ? source.trim() : "";
  if (!raw) return "—";
  const known = TARIFF_BINDING_SOURCES[raw.toLowerCase()];
  return known ? at(known[0], {}, known[1]) : raw;
}
