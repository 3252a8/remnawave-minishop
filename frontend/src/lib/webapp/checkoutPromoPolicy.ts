import { billingDurationDays } from "./subscriptionPeriods.js";
import {
  methodManagesPrice,
  methodsForPlan,
  firstAvailableMethod,
  type BillingPlan,
  type PaymentMethod,
} from "./tariffs.js";

const FIXED_RECURRING_METHODS = new Set([
  "platega_subscription",
  "rollypay_subscription",
  "wata_subscription",
]);

export function checkoutPromoPaymentMethods(
  methods: PaymentMethod[],
  plan: BillingPlan | null,
  allowTributeSubscription = false
): PaymentMethod[] {
  return methodsForPlan(methods, plan).filter((method) => {
    const id = String(method.id || "").toLowerCase();
    // Recurring amounts cannot carry arbitrary one-time code effects.
    const tributeSubscription = id === "tribute" && checkoutPlanSaleMode(plan) === "subscription";
    return (
      !FIXED_RECURRING_METHODS.has(id) &&
      (!tributeSubscription || allowTributeSubscription) &&
      !methodManagesPrice(methods, plan, id)
    );
  });
}

export function checkoutPromoSelectionMethods(
  methods: PaymentMethod[],
  plan: BillingPlan | null,
  selectedMethod: string,
  appliedCode: string
): PaymentMethod[] {
  const compatible = checkoutPromoPaymentMethods(methods, plan);
  const keepTributeQuote =
    selectedMethod.toLowerCase() === "tribute" &&
    !methodManagesPrice(methods, plan, selectedMethod) &&
    Boolean(appliedCode || !firstAvailableMethod(compatible));
  return keepTributeQuote ? checkoutPromoPaymentMethods(methods, plan, true) : compatible;
}

type SelectPaymentMethod = (methodId: string) => void;

export function selectPaymentMethodWithPromoReset(
  methodId: string,
  plan: BillingPlan | null,
  selectMethod: SelectPaymentMethod,
  clearCheckoutPromo: () => void
): void {
  selectMethod(methodId);
  const saleMode = String(plan?.sale_mode || "subscription").toLowerCase();
  if (String(methodId || "").toLowerCase() === "tribute" && saleMode === "subscription") {
    clearCheckoutPromo();
  }
}

export function checkoutPromoAffectsQuotedPlan(
  discount: number,
  scopeMatches: boolean,
  thresholdMatches: boolean
): boolean {
  return discount > 0 && scopeMatches && thresholdMatches;
}

export function normalizedCheckoutPromoDiscount(
  appliedCode: string,
  discountPercent: number
): number {
  const value = Number(discountPercent || 0);
  if (!appliedCode || !Number.isFinite(value) || value <= 0) return 0;
  return Math.min(100, value);
}

export function checkoutPlanSaleMode(plan: BillingPlan | null): string {
  const fallback =
    Number(plan?.device_count || 0) > 0
      ? "hwid_devices"
      : Number(plan?.traffic_gb || 0) > 0
        ? "traffic"
        : "subscription";
  const saleMode = String(plan?.sale_mode || fallback).toLowerCase();
  if (["traffic", "traffic_package"].includes(saleMode)) return "traffic";
  if (["topup", "premium_topup"].includes(saleMode)) return "traffic_topup";
  if (["hwid_device", "hwid_devices", "hwid_devices_renewal"].includes(saleMode)) return "hwid";
  return "subscription";
}

export function checkoutPromoMatchesPlan(
  plan: BillingPlan | null,
  appliesTo: string,
  minSubscriptionDays: number | null,
  minTrafficGb: number | null,
  exactSubscriptionDays: number | null = null
): boolean {
  const saleMode = checkoutPlanSaleMode(plan);
  const scope = String(appliesTo || "all").toLowerCase();
  if (scope !== "all" && scope !== saleMode) return false;

  if (saleMode === "subscription") {
    return checkoutPromoMatchesSubscriptionPeriod(plan, minSubscriptionDays, exactSubscriptionDays);
  }
  const minimumTrafficGb = Number(minTrafficGb || 0);
  if ((saleMode === "traffic" || saleMode === "traffic_topup") && minimumTrafficGb > 0) {
    return Number(plan?.traffic_gb || plan?.months || 0) >= minimumTrafficGb;
  }
  return true;
}

export function checkoutPromoMatchesSubscriptionPeriod(
  plan: BillingPlan | null,
  minDays: number | null,
  exactDays: number | null
): boolean {
  if (checkoutPlanSaleMode(plan) !== "subscription") return true;
  const days = billingDurationDays(plan);
  if (exactDays !== null && days !== exactDays) return false;
  return minDays === null || Number(days || 0) >= minDays;
}

export function discountedCheckoutPlan(
  plan: BillingPlan | null,
  discount: number
): BillingPlan | null {
  if (!plan || discount <= 0) return plan;
  const multiplier = Math.max(0, 1 - discount / 100);
  const next: BillingPlan = { ...plan };
  if (Number(plan.price || 0) > 0) {
    next.price = Math.round(Number(plan.price || 0) * multiplier * 100) / 100;
  }
  if (Number(plan.stars_price || 0) > 0) {
    next.stars_price = Math.max(1, Math.round(Number(plan.stars_price || 0) * multiplier));
  }
  return next;
}

export function checkoutPromoBlockVisible(
  providerManagesPrice: boolean,
  hasSelectionOrPromoState: boolean,
  compatibleMethodAvailable = false
): boolean {
  return (!providerManagesPrice || compatibleMethodAvailable) && hasSelectionOrPromoState;
}
