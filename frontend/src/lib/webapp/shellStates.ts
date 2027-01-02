/**
 * The state attributes of the shell (`lib/theme/shellStates.ts`), from the data the
 * Mini App already has: the same rules the home screen uses for «Ending soon» and for
 * the top-up offer.
 */
import {
  SUBSCRIPTION_EXPIRING_MS,
  THEME_SHELL_STATES,
  TRAFFIC_LOW_SHARE,
  type SubscriptionState,
  type TrafficState,
} from "$lib/theme/shellStates";
import { isSharedSubscription, isTrialSubscription } from "./subscriptionSources";

type Subscription = {
  active?: unknown;
  status?: unknown;
  end_date?: unknown;
  traffic_used_bytes?: unknown;
  traffic_limit_bytes?: unknown;
  provider?: unknown;
  is_trial?: unknown;
  status_from_panel?: unknown;
};

/** A theme's own thresholds (`style.progress.thresholds`), as its shell attributes carry them. */
export type StateThresholds = {
  /** The share of the traffic used from which it is «low», 0…1. */
  lowShare?: number;
  /** How long before the end the subscription is «expiring». */
  expiringMs?: number;
};

/** The thresholds a theme set: `data-traffic-low` (per cent) and `data-sub-expiring` (hours). */
export function stateThresholds(lookAttributes: Record<string, string>): StateThresholds {
  const low = Number(lookAttributes["data-traffic-low"]);
  const hours = Number(lookAttributes["data-sub-expiring"]);
  return {
    ...(low > 0 ? { lowShare: low / 100 } : {}),
    ...(hours > 0 ? { expiringMs: hours * 3_600_000 } : {}),
  };
}

export function subscriptionState(
  sub: Subscription | null | undefined,
  nowMs: number,
  expiringMs: number = SUBSCRIPTION_EXPIRING_MS
): SubscriptionState {
  if (!sub) return "none";
  const endMs = Date.parse(String(sub.end_date || ""));
  if (sub.active) {
    if (isTrialSubscription(sub)) return "trial";
    if (isSharedSubscription(sub)) return "active";
    const left = endMs - nowMs;
    return Number.isFinite(left) && left > 0 && left < expiringMs ? "expiring" : "active";
  }
  // As the home screen tells an ended subscription from none at all.
  const status = String(sub.status || "").toUpperCase();
  const ended =
    status === "EXPIRED" || status === "DISABLED" || (Number.isFinite(endMs) && endMs <= nowMs);
  return ended ? "inactive" : "none";
}

export function trafficState(
  sub: Subscription | null | undefined,
  lowShare: number = TRAFFIC_LOW_SHARE
): TrafficState {
  const limit = Number(sub?.traffic_limit_bytes || 0);
  if (!sub || !(limit > 0)) return "ok";
  const used = Number(sub.traffic_used_bytes || 0);
  if (used >= limit) return "depleted";
  return used / limit >= lowShare ? "low" : "ok";
}

/** The attributes to set on the shell and on `<html>`. */
export function shellStateAttributes(
  sub: Subscription | null | undefined,
  screen: string,
  nowMs: number,
  thresholds: StateThresholds = {}
): Record<string, string> {
  const attributes: Record<string, string> = {
    [THEME_SHELL_STATES.sub.attribute]: subscriptionState(sub, nowMs, thresholds.expiringMs),
    [THEME_SHELL_STATES.traffic.attribute]: trafficState(sub, thresholds.lowShare),
  };
  if (screen) attributes[THEME_SHELL_STATES.screen.attribute] = screen;
  return attributes;
}
