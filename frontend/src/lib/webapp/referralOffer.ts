/**
 * What the referral programme promises, in the words of the views of a theme
 * (webapp/bonuses): what a friend's purchase gives the customer and the friend, over every
 * tariff and term the shop pays for (`referral.bonus_details`), in the kind of reward the
 * customer chose. «To the balance» gives money instead of days where the shop set an amount
 * and days where it did not, as the server pays it (`referral_service.py`). The core's own
 * card lists the terms row by row and does not ask.
 */
import { formatMinorMoney } from "./formatters";
import { unitPluralBucket } from "./plurals";
import type { ReferralBonusDetail, ReferralState, Translate } from "./types";

/** The least and the most over the terms on sale; `min` 0: some give nothing, «up to». */
export type Span = { min: number; max: number };
export type Reward = {
  days: Span | null;
  /** In minor units of the balance's currency. */
  money: Span | null;
  regular: Span | null;
  premium: Span | null;
};

type Role = "inviter" | "referee";
type Terms = Record<string, unknown>;

const record = (value: unknown): Terms =>
  value && typeof value === "object" ? (value as Terms) : {};
const amount = (value: unknown): number => {
  const number = Number(value);
  return Number.isFinite(number) && number > 0 ? number : 0;
};

function span(values: readonly number[]): Span | null {
  const max = Math.max(0, ...values);
  return max ? { min: Math.min(...values), max } : null;
}

/** The terms on sale: those of every tariff, or the periods of the only one. */
function termsOf(details: readonly ReferralBonusDetail[] | undefined): Terms[] {
  return (details ?? []).flatMap((detail) =>
    Array.isArray(detail.details) ? (detail.details as Terms[]) : [detail as Terms]
  );
}

function rewardOf(terms: readonly Terms[], role: Role, inMoney: boolean): Reward {
  const inviter = role === "inviter";
  const money = terms.map((row) =>
    inMoney ? amount(inviter ? row.inviter_balance_minor : row.referee_balance_minor) : 0
  );
  const traffic = terms.map((row) => record(record(row.traffic)[role]));
  return {
    // The inviter takes money instead of the days, the friend gets it with them.
    days: span(
      terms.map((row, index) =>
        inviter && money[index] ? 0 : amount(inviter ? row.inviter_days : row.friend_days)
      )
    ),
    money: span(money),
    regular: span(traffic.map((row) => amount(row.regular_gb))),
    premium: span(traffic.map((row) => amount(row.premium_gb))),
  };
}

export type ReferralOffer = { mine: Reward; friend: Reward; currency: string; theirs: string };

export function referralOffer(
  details: readonly ReferralBonusDetail[] | undefined,
  referral: Pick<
    ReferralState,
    "reward_choice" | "reward_currency" | "referee_reward_currency"
  > = {}
): ReferralOffer {
  const terms = termsOf(details);
  const currency = String(referral.reward_currency || "");
  const theirs = String(referral.referee_reward_currency || "");
  return {
    mine: rewardOf(terms, "inviter", referral.reward_choice === "balance" && Boolean(currency)),
    friend: rewardOf(terms, "referee", Boolean(theirs)),
    currency,
    theirs,
  };
}

/** A narrow space that does not break: the dash of a range stands clear of its digits. */
const THIN = "\u202f";
type Words = { t: Translate; language: string };

/** «14 – 62», or the number alone. */
const range = ({ min, max }: Span, text: (value: number) => string = String): string =>
  min && min !== max ? `${text(min)}${THIN}–${THIN}${text(max)}` : text(max);

/** «75 – 300 ₽»: the currency once, wherever the language writes it. */
function moneyRange({ min, max }: Span, currency: string): string {
  const most = formatMinorMoney(max, currency);
  if (!min || min === max) return most;
  const tail = /\D*$/.exec(most)![0];
  const least = formatMinorMoney(min, currency);
  return `${tail && least.endsWith(tail) ? least.slice(0, -tail.length) : least}${THIN}–${THIN}${most}`;
}

/** The plural of the days; after «up to» Russian asks for the genitive. */
function daysPlural({ min, max }: Span, language: string): "one" | "few" | "many" {
  const bucket = unitPluralBucket(max, language);
  if (min || language.toLowerCase() !== "ru") return bucket;
  return bucket === "one" ? "few" : "many";
}

export type RewardPart = {
  /** «up to», where some terms give nothing. */
  upto: boolean;
  /** What is said large. */
  value: string;
  /** What it is of. */
  unit: string;
  /** All of it in a sentence. */
  text: string;
};

/** The parts of a reward, the most telling first: money, days, traffic. */
export function rewardParts(
  reward: Reward,
  currency: string,
  { t, language }: Words
): RewardPart[] {
  const part = (of: Span, value: string, unit: string, whole: string): RewardPart => ({
    upto: !of.min,
    value,
    unit,
    text: of.min ? whole : t("wa_referral_upto", { value: whole }),
  });
  const { days, money, regular, premium } = reward;
  const gb = (of: Span) => range(of, (value) => String(Number(value.toFixed(3))));
  const parts: RewardPart[] = [];
  if (money) {
    const value = moneyRange(money, currency);
    parts.push(part(money, value, t("wa_referral_money_unit"), value));
  }
  if (days) {
    const plural = daysPlural(days, language);
    const value = range(days);
    parts.push(
      part(
        days,
        value,
        t(`wa_referral_days_unit_${plural}`),
        t(`wa_referral_days_${plural}`, { value })
      )
    );
  }
  for (const [of, key] of [
    [regular, "regular"],
    [premium, "premium"],
  ] as const)
    if (of) {
      const value = gb(of);
      const unit = t(`wa_referral_${key}_unit`);
      parts.push(part(of, value, unit, `${value} ${unit}`));
    }
  return parts;
}

/** All of a reward in a sentence: «14 – 62 days and up to 100 GB of traffic»; "" for nothing. */
export function rewardSentence(parts: readonly RewardPart[], t: Translate): string {
  const texts = parts.map(({ text }) => text);
  const last = texts.pop();
  if (!last) return "";
  return texts.length ? t("wa_referral_and", { first: texts.join(", "), last }) : last;
}

/** What a friend gets for coming, before any purchase; `whole`: with what it is of; "" for nothing. */
export function welcomeText(
  { days, premiumGb }: { days: number; premiumGb: number },
  { t, language }: Words,
  whole = false
): string {
  // The server gives one or the other: the traffic takes the place of the days.
  if (premiumGb > 0) return `${premiumGb} ${t("wa_referral_premium_unit")}`;
  if (days <= 0) return "";
  const plural = unitPluralBucket(days, language);
  return whole
    ? `${days} ${t(`wa_referral_days_unit_${plural}`)}`
    : t(`wa_referral_days_${plural}`, { value: days });
}
