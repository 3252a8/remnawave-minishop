/**
 * What the views of a theme say of the subscription on the home screen: words and numbers
 * ready to be drawn, one source for all of them. What the owner hides («What the
 * subscription shows») is empty, and what a block beside the subscription already says is
 * left to that block, unless the owner asks for it here too.
 */
import { capital } from "$lib/webapp/capital.js";
import {
  formatFraction,
  formatMoney,
  formatTrafficBytes,
  roundToHalf,
} from "$lib/webapp/formatters.js";
import type { HomeCare } from "$lib/webapp/homeCare";
import type { HomeView } from "$lib/webapp/homeView.svelte";
import { isTrialSubscription } from "$lib/webapp/subscriptionSources";
import { isForeverSubscription } from "$lib/webapp/traffic.js";
import type { HomeViewData } from "../homeViews.js";
import { trafficFigures } from "../meterFigures";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
/** From here on the days are told in years, as the core's card tells them. */
const YEARS_FROM_DAYS = 1000;
/** Up to here a day of the month is told without its year in a headline. */
const NEAR_DAYS = 300;

/** A meter: «62 GB» «of 150 GB» and the share between them. */
export type HomeMeter = {
  name: string;
  used: string;
  of: string;
  /** What is left, «88 GB». */
  left: string;
  /** Used, 0 to 1. */
  share: number;
  spent: boolean;
};

export type HomeSays = {
  care: HomeCare;
  /** The tariff, or what the subscription is when there is no name to say. */
  name: string;
  /** The number of the term and its word: «23» «days», «∞» and nothing. */
  term: { value: string; word: string } | null;
  forever: boolean;
  /** «Until 15 May 2037», «Ended on 25 December». */
  end: string;
  /** The same in the middle of a line: «until 15 May 2037». */
  until: string;
  /** The day alone, under a headline that says the rest: «25 December». */
  day: string;
  /** The end as a headline: «15 May» «2037», «Tomorrow at 05:10». */
  date: { text: string; year: string } | null;
  /** How much of the paid period is left, 0 to 1; null when the shop does not know it. */
  left: number | null;
  /** The start of the paid period and its end, for a scale. */
  span: { start: number; now: number; end: number; known: boolean } | null;
  traffic: HomeMeter | null;
  /** The traffic has no limit, and no block says so. */
  unlimited: boolean;
  premium: HomeMeter | null;
  devices: { taken: number | null; max: number } | null;
  balance: string;
};

/** A number stays on one line with its word: «88 GB». */
const joined = (text: string) => text.replace(/(\d) (?=\S)/g, "$1\u00a0");

export { capital };

/** The end in milliseconds, or null for a store that sends no date. */
function endOf(home: HomeView): number | null {
  return home.subscriptionEndAtMs;
}

/** The day of the end as the core writes it: the server's own text first. */
function endDay(home: HomeView): Date | null {
  const text = String(home.subscription.end_date_text || "");
  const day = /(\d{2})\.(\d{2})\.(\d{4})/.exec(text);
  if (day) return new Date(Date.UTC(+day[3], +day[2] - 1, +day[1]));
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(home.subscription.end_date || ""));
  return iso ? new Date(Date.UTC(+iso[1], +iso[2] - 1, +iso[3])) : null;
}

/** «15 May», without the year: a headline sets it apart. */
export function dayText(date: Date, language: string, month: "long" | "short" = "long"): string {
  return new Intl.DateTimeFormat(language, { day: "numeric", month, timeZone: "UTC" })
    .format(date)
    .replace(/\.$/, "")
    .replace(/ /g, "\u00a0");
}

/** What is left of the term: minutes in the last hour, hours in the last day, then days. */
export function termLeft(home: HomeView): { value: string; word: string } {
  const { subscription, input } = home;
  const word = (value: number, unit: string) => input.termUnitLabel(value, unit);
  if (!subscription.active) return { value: "0", word: word(0, "day") };
  if (isForeverSubscription(subscription)) return { value: "∞", word: "" };
  const end = endOf(home);
  const ms = end === null ? null : end - home.nowMs;
  if (ms !== null && ms > 0 && ms < DAY) {
    const [unit, size] = ms < HOUR ? (["minute", MINUTE] as const) : (["hour", HOUR] as const);
    const value = Math.ceil(ms / size);
    return { value: String(value), word: word(value, unit) };
  }
  const days = Math.max(0, Math.round(Number(subscription.days_left || 0)));
  if (days < YEARS_FROM_DAYS) return { value: String(days), word: word(days, "day") };
  const years = roundToHalf(days / 365);
  return { value: formatFraction(years), word: word(years, "year") };
}

function meter(home: HomeView, name: string, used: unknown, limit: unknown): HomeMeter {
  const [spent, all] = [Number(used || 0), Number(limit || 0)];
  const { value, of } = trafficFigures(spent, all, home.t);
  return {
    name,
    used: value,
    of,
    left: joined(formatTrafficBytes(Math.max(0, all - spent))),
    share: all > 0 ? Math.min(1, spent / all) : 0,
    spent: all > 0 && spent >= all,
  };
}

const regularMeter = (home: HomeView) =>
  meter(
    home,
    home.t("wa_home_traffic_used"),
    home.subscription.traffic_used_bytes,
    home.subscription.traffic_limit_bytes
  );
const premiumMeter = (home: HomeView) =>
  meter(
    home,
    home.premiumTitle(),
    home.subscription.premium_used_bytes,
    home.subscription.premium_limit_bytes
  );

export function homeSays(data: HomeViewData): HomeSays {
  const { home, care, balance, devicesData, beside, language } = data;
  const { subscription: sub, visibility, t } = home;
  const { state } = care;
  const active = Boolean(sub.active);
  const hidden = (part: keyof typeof visibility) => visibility[part] === "hidden";
  /** Said here: the owner asks for it, or no block on the screen says it. */
  const said = (part: "regularTraffic" | "premiumTraffic", block: string, drawn: boolean) =>
    active && !hidden(part) && (visibility[part] === "visible" || !(beside.has(block) && drawn));

  const forever = active && isForeverSubscription(sub);
  const end = endOf(home);
  const day = endDay(home);
  const lastDay = active && end !== null && end > home.nowMs && end - home.nowMs < DAY;
  const clock =
    lastDay && end !== null
      ? new Intl.DateTimeFormat(language, { hour: "2-digit", minute: "2-digit" })
          .format(end)
          .replace(/\s/g, "\u00a0")
      : "";
  // The last day is told by the customer's own clock, the rest as the core tells the day.
  const local = lastDay && end !== null ? new Date(end) : null;
  const shown =
    local !== null
      ? new Date(Date.UTC(local.getFullYear(), local.getMonth(), local.getDate()))
      : day;
  const year = shown ? String(shown.getUTCFullYear()) : "";
  const date = shown ? dayText(shown, language) : "";
  const nameOf = () => {
    if (state === "trial") return t("wa_trial_title");
    const tariff = hidden("tariffName") ? "" : data.currentTariffName.trim();
    if (tariff && state !== "none") return tariff;
    if (state === "ended") return t("wa_home_subscription_expired");
    return t(state === "none" ? "wa_home_subscription_inactive" : "wa_home_subscription_active");
  };
  const name = nameOf();
  const endText = () => {
    if (state === "none") return t("wa_home_subscription_inactive_hint");
    if (hidden("subscriptionEnd")) return "";
    if (state === "ended") return date ? t("wa_subscription_expired_on", { date }) : "";
    if (forever) return t("wa_sub_term_forever");
    if (!date) return "";
    return t("wa_until_date", { date: clock ? `${date}, ${clock}` : `${date} ${year}` });
  };
  const until = endText();
  const daysAhead = shown ? (shown.getTime() - home.nowMs) / DAY : 0;
  const headline = () => {
    if (hidden("subscriptionEnd") || forever || !date || state === "none") return null;
    if (state === "ended") return { text: t("wa_subscription_expired_on", { date }), year: "" };
    // The year is news only when it is far.
    if (!clock || !local) return { text: date, year: daysAhead > NEAR_DAYS ? year : "" };
    const today = new Date(home.nowMs).getDate() === local.getDate();
    return {
      text: t(today ? "wa_home_today_at" : "wa_home_tomorrow_at", { time: clock }),
      year: "",
    };
  };
  // A trial is measured by its own length: nothing was paid for it.
  const period = Number(
    (state === "trial" || isTrialSubscription(sub)
      ? home.input.appSettings?.trial_duration_days
      : sub.last_paid_duration_days) || 0
  );
  // A store that sends the day alone still has a scale: to the end of that day.
  const last = end ?? (day ? day.getTime() + DAY : null);
  const daysLeft = end === null ? Number(sub.days_left || 0) : (end - home.nowMs) / DAY;
  const known = period > 0 && daysLeft <= period + 1;
  const max = Math.max(0, Math.round(Number(devicesData?.max_devices ?? sub.max_devices ?? 0)));
  const taken = devicesData?.current_devices;
  return {
    care,
    name,
    term: hidden("subscriptionPeriod") || state === "none" ? null : termLeft(home),
    forever,
    end: capital(until),
    until,
    day: hidden("subscriptionEnd") ? "" : date,
    date: headline(),
    left: active && !forever && known ? Math.max(0, Math.min(1, daysLeft / period)) : null,
    span:
      last === null || forever || state === "none"
        ? null
        : {
            start: active && !known ? home.nowMs : last - (period || 30) * DAY,
            now: home.nowMs,
            end: last,
            known: known || !active,
          },
    traffic:
      home.regularTrafficLimitVisible() &&
      said("regularTraffic", "traffic", home.showRegularTraffic)
        ? regularMeter(home)
        : null,
    unlimited: active && !hidden("regularTraffic") && !home.regularTrafficLimitVisible(),
    premium:
      home.showPremiumTraffic && said("premiumTraffic", "premium_traffic", true)
        ? premiumMeter(home)
        : null,
    devices:
      active && max > 0 && !beside.has("devices")
        ? { max, taken: Number.isFinite(Number(taken ?? NaN)) ? Number(taken) : null }
        : null,
    balance: home.showHomeBalance ? formatMoney(balance.amount, balance.currency) : "",
  };
}

/** Steps of a scale, in milliseconds: the first that gives no more than `MOST` of them. */
const STEPS = [1, 3, 6, 12, 24, 48, 72, 168, 336, 730, 2190, 8760, 26280].map(
  (hours) => hours * HOUR
);
const MOST = 45;

export type ScaleTick = { at: number; kind: "past" | "now" | "left" };

/**
 * The scale of a term: even ticks from the start of the paid period to its end, those gone,
 * the moment now and those left. In the last day it is the day itself, hour by hour.
 */
export function scaleTicks(span: NonNullable<HomeSays["span"]>): ScaleTick[] {
  const last = span.end > span.now && span.end - span.now < DAY;
  const start = last ? Math.max(span.start, span.end - DAY) : Math.min(span.start, span.now);
  const whole = Math.max(HOUR, span.end - start);
  const step = STEPS.find((size) => whole / size <= MOST) ?? STEPS[STEPS.length - 1];
  const count = Math.max(4, Math.round(whole / step));
  const now = Math.round(((span.now - start) / whole) * count);
  return Array.from({ length: count + 1 }, (_, index) => ({
    at: start + (whole * index) / count,
    kind: index < now ? "past" : index === now ? "now" : "left",
  }));
}
