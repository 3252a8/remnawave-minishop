import { paymentProviderLabel } from "$lib/admin/paymentTable.js";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type SubscriptionSourceLike =
  | {
      provider?: unknown;
      promo_code?: unknown;
    }
  | null
  | undefined;

/** Subscription providers that are not payment methods. */
const SUBSCRIPTION_SOURCES: Record<string, [key: string, fallback: string]> = {
  admin: ["user_subscription_source_admin", "Administrator"],
  bonus: ["user_subscription_source_bonus", "Bonus"],
  family: ["user_subscription_source_family", "Access from another person"],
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

/** Who granted the subscription: a payment provider name or a translated source. */
export function subscriptionProviderLabel(provider: unknown, at: Translate): string {
  const raw = typeof provider === "string" ? provider.trim() : "";
  if (!raw) return "—";
  const source = SUBSCRIPTION_SOURCES[raw.toLowerCase()];
  return source ? at(source[0], {}, source[1]) : paymentProviderLabel(raw, at);
}

/** Activation promo code when the subscription was granted by a promo code. */
export function subscriptionActivationPromoCode(sub: SubscriptionSourceLike): string {
  const provider = typeof sub?.provider === "string" ? sub.provider.trim().toLowerCase() : "";
  if (provider !== "promo") return "";
  return typeof sub?.promo_code === "string" ? sub.promo_code.trim() : "";
}

/** Plain-text provider label with the activation promo code when available. */
export function subscriptionProviderWithCode(sub: SubscriptionSourceLike, at: Translate): string {
  const label = subscriptionProviderLabel(sub?.provider, at);
  const code = subscriptionActivationPromoCode(sub);
  return code ? `${label} · ${code}` : label;
}

/** How the tariff got bound to the subscription; unknown future values stay readable as-is. */
export function tariffBindingSourceLabel(source: unknown, at: Translate): string {
  const raw = typeof source === "string" ? source.trim() : "";
  if (!raw) return "—";
  const known = TARIFF_BINDING_SOURCES[raw.toLowerCase()];
  return known ? at(known[0], {}, known[1]) : raw;
}
