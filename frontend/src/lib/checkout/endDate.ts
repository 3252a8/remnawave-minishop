/**
 * When the subscription will end after paying for a plan, for the checkout
 * template captions. The server answers it in the checkout quote
 * (`end_date`: the later of now and the current end, plus the plan's days and
 * bonus days); until the quote arrives the same rule is applied here without
 * bonus days, so the caption never jumps to an unrelated date.
 */
import { billingDurationDays } from "$lib/webapp/subscriptionPeriods.js";
import { isTrialSubscription } from "$lib/webapp/tariffs.js";
import { isFreePlan, isTrafficPlan, type PeriodLike } from "./resolve.js";

type SubscriptionLike = {
  active?: unknown;
  billing_model?: unknown;
  end_date?: unknown;
  end_date_text?: unknown;
  status?: unknown;
  provider?: unknown;
  /** On a trial: whether a purchase keeps its remaining days. */
  trial_days_strategy?: unknown;
};
type PlanLike = PeriodLike | null | undefined;

const DAY_MS = 86_400_000;

function parseIso(value: unknown): Date | null {
  if (typeof value !== "string" || !value.trim()) return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? new Date(time) : null;
}

/** "15.05.2037" or "15.05.2037 16:49" as the core writes dates. */
function parseDateText(value: unknown): Date | null {
  const match = /^(\d{2})\.(\d{2})\.(\d{4})(?:\s+(\d{1,2}):(\d{2}))?/.exec(String(value || ""));
  if (!match) return null;
  const [, day, month, year, hours = "0", minutes = "0"] = match;
  return new Date(Date.UTC(+year, +month - 1, +day, +hours, +minutes));
}

export function checkoutEndDate(
  plan: PlanLike,
  subscription: SubscriptionLike | null | undefined,
  now: Date = new Date()
): Date | null {
  // A traffic package buys gigabytes, not days.
  const days = isTrafficPlan(plan) ? null : billingDurationDays(plan);
  if (!days) return null;
  let start = now;
  // A store may start the paid period from the payment, dropping the trial's remaining days.
  const restarts =
    isTrialSubscription(subscription) && subscription?.trial_days_strategy === "start_from_payment";
  if (subscription?.active && !restarts && String(subscription.billing_model || "") !== "traffic") {
    const end = parseIso(subscription.end_date) || parseDateText(subscription.end_date_text);
    if (end && end > start) start = end;
  }
  return new Date(start.getTime() + days * DAY_MS);
}

/** The date as the core shows subscription ends: dd.mm.yyyy. */
export function formatCheckoutDate(date: Date | null): string {
  if (!date) return "";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(date.getUTCDate())}.${pad(date.getUTCMonth() + 1)}.${date.getUTCFullYear()}`;
}

/** The core writes a subscription without an end as one that ends in 2099 or later. */
const FOREVER_YEAR = 2099;

function subscriptionEnd(subscription: SubscriptionLike | null | undefined): Date | null {
  return parseIso(subscription?.end_date) || parseDateText(subscription?.end_date_text);
}

/** Nothing can be added to a subscription that never ends, so no date is promised. */
function neverEnds(end: Date | null): boolean {
  return Boolean(end && end.getUTCFullYear() >= FOREVER_YEAR);
}

/**
 * The new end date: the quote's when it has one, else the same rule locally.
 * Empty for a free plan, which has its own wording, and for an endless subscription.
 */
export function checkoutEndDateText(
  plan: PlanLike,
  subscription: SubscriptionLike | null | undefined,
  quote?: { end_date?: unknown } | null,
  now: Date = new Date()
): string {
  if (plan && plan.price !== undefined && isFreePlan(plan)) return "";
  if (isTrafficPlan(plan)) return "";
  if (subscription?.active && neverEnds(subscriptionEnd(subscription))) return "";
  return formatCheckoutDate(parseIso(quote?.end_date) || checkoutEndDate(plan, subscription, now));
}

/** The current end of an active subscription, dd.mm.yyyy; empty when it never ends. */
export function currentEndDateText(subscription: SubscriptionLike | null | undefined): string {
  if (!subscription?.active) return "";
  const end = subscriptionEnd(subscription);
  return neverEnds(end) ? "" : formatCheckoutDate(end);
}

/** The current term of a renewed subscription next to what it becomes after paying. */
export type CheckoutTerm = {
  /** The end now, dd.mm.yyyy; empty when the store sends no end date. */
  now: string;
  /** The end after paying; empty when the choice adds no days (gigabytes, a free plan). */
  until: string;
  /** The part of the new term that is already paid for, 0 to 1. */
  share: number;
  /** The subscription ran out: the new term starts from the payment. */
  ended: boolean;
  /** It never ends. */
  forever: boolean;
  /** The days this payment adds, and the most that any offered period would. */
  days: number;
  longest: number;
};

/**
 * How much of the term's bar the paid part takes. Ten years already paid for
 * would leave nothing to see of one more month, and a few days left nothing of
 * the other side: both keep a tenth of the bar, the rest is shared as it is.
 */
export function termBarShare(term: Pick<CheckoutTerm, "share">): number {
  return term.share > 0 ? 0.1 + 0.8 * term.share : 0;
}

/**
 * How much of a ring stands for a term: a month beside a year would be a sliver, so
 * the half is always full and the other half follows the square root.
 */
export function termRingLevel(term: Pick<CheckoutTerm, "days" | "longest"> | null): number {
  return term && term.longest > 0 ? 0.5 + 0.5 * Math.sqrt(term.days / term.longest) : 1;
}

export function checkoutTerm(
  plan: PlanLike,
  subscription: SubscriptionLike | null | undefined,
  quote?: { end_date?: unknown } | null,
  today: Date = new Date(),
  offered: readonly PlanLike[] = []
): CheckoutTerm {
  const end = subscriptionEnd(subscription);
  const forever = neverEnds(end);
  const next = forever ? "" : checkoutEndDateText(plan, subscription, quote, today);
  const until = next
    ? parseIso(quote?.end_date) || checkoutEndDate(plan, subscription, today)
    : null;
  const left = end ? end.getTime() - today.getTime() : 0;
  const total = until ? until.getTime() - today.getTime() : 0;
  const days = Math.round((total - Math.max(0, left)) / DAY_MS);
  const lengths = offered.map((item) => (isTrafficPlan(item) ? 0 : billingDurationDays(item) || 0));
  return {
    now: formatCheckoutDate(end),
    until: next,
    share: total > 0 ? Math.max(0, Math.min(1, left / total)) : 0,
    ended: Boolean(end) && left <= 0,
    forever,
    days: Math.max(0, days),
    longest: Math.max(0, days, ...lengths),
  };
}
