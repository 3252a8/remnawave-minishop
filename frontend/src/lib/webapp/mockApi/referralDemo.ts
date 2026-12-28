/**
 * The referral programme of the demo in another state, by the address (`?referral_demo=…`),
 * for screenshots and checks of the views of «Bonuses».
 */
import type { DemoRecord } from "./dataset";

const NOTHING = {
  invited_count: 0,
  purchased_count: 0,
  received_bonus_days: null,
  received_reward_totals: null,
};
const LONG = "Семейный безлимитный для всей семьи";

const STATES: Record<string, DemoRecord> = {
  none: NOTHING,
  waiting: { ...NOTHING, invited_count: 3 },
  few: { ...NOTHING, invited_count: 3, purchased_count: 2, received_bonus_days: 35 },
  // Money instead of days, traffic beside them, a tariff with a long name.
  money: {
    reward_choice: "balance",
    reward_currency: "RUB",
    bonus_details: [
      {
        id: "tariff:family",
        type: "tariff_summary",
        tariff_key: "family",
        tariff_name: LONG,
        title: LONG,
        inviter_min_days: 14,
        inviter_max_days: 62,
        friend_min_days: 7,
        friend_max_days: 31,
        details: [
          {
            id: "family:30",
            title: "30",
            inviter_days: 14,
            friend_days: 7,
            inviter_balance_minor: 7500,
          },
          {
            id: "family:360",
            title: "360",
            inviter_days: 62,
            friend_days: 31,
            inviter_balance_minor: 1250000,
            traffic: {
              inviter: { regular_gb: 100, premium_gb: 25, permanent: true },
              referee: { regular_gb: 50, premium_gb: 0, permanent: false },
            },
          },
        ],
      },
    ],
  },
  // One tariff, the friend alone is rewarded, once.
  friend: {
    ...NOTHING,
    reward_choice: null,
    one_bonus_per_referee: true,
    welcome_bonus_days: 0,
    bonus_details: [{ id: "std:30", title: "30", months: 1, inviter_days: 0, friend_days: 7 }],
  },
  // Nothing is given and no link is made.
  empty: {
    ...NOTHING,
    reward_choice: null,
    welcome_bonus_days: 0,
    bonus_details: [],
    webapp_link: null,
    bot_link: null,
  },
};

export function referralDemo(referral: DemoRecord): DemoRecord {
  const name = new URLSearchParams(window.location.search).get("referral_demo") || "";
  return { ...referral, ...STATES[name] };
}
