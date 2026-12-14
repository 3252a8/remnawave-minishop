/**
 * Promo code helpers of the top-up and tariff change dialogs: which kind of
 * sale a plan is, and the plan with a percentage discount applied.
 */
import type { PlanView, TariffChangeAction } from "$lib/webapp/types.js";

type CheckoutPlan = PlanView | TariffChangeAction;

export function planSaleModeBase(plan: CheckoutPlan | null) {
  const fallback =
    Number(plan?.device_count || 0) > 0
      ? "hwid_devices"
      : Number(plan?.traffic_gb || 0) > 0
        ? "traffic_topup"
        : "subscription";
  const saleMode = String(plan?.sale_mode || fallback).toLowerCase();
  if (["traffic", "traffic_package"].includes(saleMode)) return "traffic";
  if (["topup", "premium_topup"].includes(saleMode)) return "traffic_topup";
  if (["hwid_device", "hwid_devices", "hwid_devices_renewal"].includes(saleMode)) return "hwid";
  return "subscription";
}

export function discountedCheckoutPlan<T extends CheckoutPlan>(plan: T | null, discount: number) {
  if (!plan || discount <= 0) return plan;
  const multiplier = Math.max(0, 1 - discount / 100);
  const next: T = { ...plan };
  if (Number(plan.price || 0) > 0) {
    next.price = Math.round(Number(plan.price || 0) * multiplier * 100) / 100;
  }
  if (Number(plan.stars_price || 0) > 0) {
    next.stars_price = Math.max(1, Math.round(Number(plan.stars_price || 0) * multiplier));
  }
  return next;
}
