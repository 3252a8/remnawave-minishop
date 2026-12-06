import { formatMinorMoney } from "./formatters";
import { unitPluralBucket } from "./plurals";
import type { Translate, UserProfile } from "./types";

type RewardTerms = {
  days: number;
  regular_gb: number;
  premium_gb: number;
  amount_minor: number;
  currency: string;
};

export type LoginMethodReward = NonNullable<UserProfile["login_method_rewards"]>[number];
export type RewardLine = { id: "days" | "regular" | "premium" | "balance"; text: string };
export type LoginMethodLink = {
  start: (method: string) => void;
  needsBrowser: (method: string) => boolean;
  busy: boolean;
  status: string;
};

export function subscriptionRewardDays(days: number, t: Translate, language: string): string {
  return t(`wa_reward_subscription_days_${unitPluralBucket(days, language)}`, { days });
}

export function rewardTerms(
  item: RewardTerms,
  t: Translate,
  { includeBalance = true, language }: { includeBalance?: boolean; language?: string } = {}
): RewardLine[] {
  const parts: RewardLine[] = [];
  if (item.days)
    parts.push({
      id: "days",
      text: language
        ? subscriptionRewardDays(item.days, t, language)
        : t("wa_survey_days", { days: item.days }),
    });
  if (item.regular_gb)
    parts.push({
      id: "regular",
      text: t("wa_reward_regular_traffic", { gb: Number(item.regular_gb.toFixed(3)) }),
    });
  if (item.premium_gb)
    parts.push({
      id: "premium",
      text: t("wa_reward_premium_traffic", { gb: Number(item.premium_gb.toFixed(3)) }),
    });
  if (includeBalance && item.amount_minor && item.currency)
    parts.push({
      id: "balance",
      text: t("wa_survey_reward_balance_amount", {
        amount: formatMinorMoney(item.amount_minor, item.currency),
      }),
    });
  return parts;
}

export function loginMethodRewardText(
  reward: LoginMethodReward,
  t: Translate,
  language: string
): string {
  return rewardTerms(reward, t, { language })
    .map(({ text }) => text)
    .join(" · ");
}
