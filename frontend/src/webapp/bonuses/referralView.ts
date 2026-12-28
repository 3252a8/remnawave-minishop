/**
 * The words of a theme's views of the referral programme («The benefit», «The road of
 * friends», «The invitation»), said once for all three: what the customer and the friend
 * get, who came and what was received.
 */
import type { Fact } from "$components/patterns/webapp/index.js";
import { CalendarDays, Crown, Database, Users, WalletCards } from "$components/ui/icons.js";
import { formatMinorMoney } from "$lib/webapp/formatters";
import { unitPluralBucket } from "$lib/webapp/plurals";
import {
  referralOffer,
  rewardParts,
  rewardSentence,
  welcomeText,
  type RewardPart,
} from "$lib/webapp/referralOffer";
import { formatReceivedSince, type ReferralStats } from "$lib/webapp/referralStats";
import type { ReferralBonusDetail, ReferralState, Translate } from "$lib/webapp/types";

export type ReferralSource = {
  referral: ReferralState;
  details: readonly ReferralBonusDetail[];
  stats: ReferralStats;
  welcomeDays: number;
  /** One reward for a friend, after the first purchase. */
  once: boolean;
};
export type ReferralWords = {
  mine: RewardPart[];
  friend: RewardPart[];
  /** What the friend gets for coming, "" for nothing. */
  welcome: string;
  /** The same where nothing around says of what: «3 days of subscription». */
  gift: string;
  stats: ReferralStats;
  once: boolean;
};

export function referralWords(
  { referral, details, stats, welcomeDays, once }: ReferralSource,
  words: { t: Translate; language: string }
): ReferralWords {
  const offer = referralOffer(details, referral);
  const premiumGb = Number(referral.welcome_premium_gb || 0);
  return {
    mine: rewardParts(offer.mine, offer.currency, words),
    friend: rewardParts(offer.friend, offer.theirs, words),
    welcome: welcomeText({ days: welcomeDays, premiumGb }, words),
    gift: welcomeText({ days: welcomeDays, premiumGb }, words, true),
    stats,
    once,
  };
}

/** What a friend gets, in a sentence: for coming, with a purchase, or both; "" for nothing. */
export function friendSentence({ welcome, friend }: ReferralWords, t: Translate): string {
  const later = rewardSentence(friend, t);
  if (welcome && later) return t("wa_referral_friend_both", { now: welcome, later });
  if (later) return t("wa_referral_friend_later", { later });
  return welcome && t("wa_referral_friend_now", { now: welcome });
}

/** Who came: one fact, for the two numbers are most often the same. */
export function friendsFact(
  { invited, paid }: ReferralStats,
  t: Translate,
  language: string
): Fact[] {
  if (!invited && !paid) return [];
  const count = (key: string, value: number) =>
    t(`wa_referral_${key}_${unitPluralBucket(value, language)}`, { count: value });
  const text =
    paid >= invited
      ? count("all_paid", paid)
      : `${count("came", invited)}, ${paid ? count("paid", paid) : t("wa_referral_none_paid")}`;
  return [{ icon: Users, text }];
}

const GB = 1024 ** 3;

/** What the purchases of the friends gave in all, each kind with its icon. */
export function receivedFacts(
  stats: ReferralStats,
  totals: ReferralState["received_reward_totals"],
  t: Translate,
  language: string
): Fact[] {
  const facts: Fact[] = [];
  if (stats.received) {
    const { days, since } = stats.received;
    const amount = `+${t(`wa_referral_days_${unitPluralBucket(days, language)}`, { value: days })}`;
    facts.push({
      icon: CalendarDays,
      label: t("wa_referral_got"),
      text: since
        ? t("wa_referral_got_since", { amount, date: formatReceivedSince(since, language) })
        : amount,
    });
  }
  const gb = (bytes: unknown) => Number((Number(bytes || 0) / GB).toFixed(3));
  if (gb(totals?.regular_bytes) > 0)
    facts.push({
      icon: Database,
      label: t("wa_referral_regular_received"),
      text: t("wa_referral_got_regular", { gb: gb(totals?.regular_bytes) }),
    });
  if (gb(totals?.premium_bytes) > 0)
    facts.push({
      icon: Crown,
      label: t("wa_referral_premium_received"),
      text: t("wa_referral_got_premium", { gb: gb(totals?.premium_bytes) }),
    });
  for (const [currency, minor] of Object.entries(totals?.balance || {}))
    if (Number(minor) > 0)
      facts.push({
        icon: WalletCards,
        label: t("wa_referral_received_balance"),
        text: `+${formatMinorMoney(minor, currency)}`,
      });
  return facts;
}
