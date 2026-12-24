/**
 * What an add-on purchase leads to: "3 → 6 devices", "150 → 200 GB". Only limits the
 * server named are counted: an unlimited or unknown one has no sum to show.
 */
import type { CheckoutAddonKind } from "$lib/webapp/tariffs.js";
import { premiumTrafficLimitVisible, regularTrafficLimitVisible } from "$lib/webapp/traffic.js";
import type {
  BillingOptionsResponse,
  DeviceTopupOptions,
  PlanView,
  SubscriptionView,
} from "$lib/webapp/types.js";

const GB = 1024 ** 3;

/** The limit a purchase adds to, in devices or gigabytes. */
export type AddonLimit = { kind: CheckoutAddonKind; units: number };
export type AddonResult = { kind: CheckoutAddonKind; from: number; to: number };

function amount(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : null;
}

export function deviceAddonLimit(options: DeviceTopupOptions | null): AddonLimit | null {
  // The server sends 0 for "no limit" and null when it cannot tell.
  const units = amount(options?.current_limit);
  return units ? { kind: "devices", units } : null;
}

export function trafficAddonLimit(
  premium: boolean,
  options: BillingOptionsResponse | null,
  subscription: SubscriptionView | null | undefined
): AddonLimit | null {
  // The options carry the premium counters of this very moment, the profile the regular ones.
  const source = premium ? { ...subscription, ...options } : subscription;
  if (!(premium ? premiumTrafficLimitVisible(source) : regularTrafficLimitVisible(source))) {
    return null;
  }
  const bytes = amount(premium ? source?.premium_limit_bytes : source?.traffic_limit_bytes);
  if (bytes === null) return null;
  return { kind: premium ? "premium_traffic" : "traffic", units: round(bytes / GB) };
}

function round(value: number): number {
  return Math.round(value * 100) / 100;
}

/** How much a package adds to the limit; a renewal of earlier devices adds nothing. */
function added(kind: CheckoutAddonKind, plan: PlanView): number {
  if (plan.renewal) return 0;
  const units = kind === "devices" ? plan.device_count || plan.months : plan.traffic_gb;
  return amount(units) || 0;
}

/** `trafficMultiplier`: an applied promo code may grant more gigabytes than the package names. */
export function addonResult(
  limit: AddonLimit | null,
  plan: PlanView | null,
  trafficMultiplier = 1
): AddonResult | null {
  if (!limit || !plan) return null;
  const units = added(limit.kind, plan) * (limit.kind === "devices" ? 1 : trafficMultiplier);
  if (!(units > 0)) return null;
  return { kind: limit.kind, from: limit.units, to: round(limit.units + units) };
}
