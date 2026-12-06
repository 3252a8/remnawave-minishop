import type { LoginMethodReward } from "../rewardPresentation";

const scenario = new URLSearchParams(window.location.search).get("reward_preview");
const emptyTerms = { days: 0, regular_gb: 0, premium_gb: 0, amount_minor: 0, currency: "" };
const googleOffer: LoginMethodReward = {
  ...emptyTerms,
  method: "google",
  status: "available",
  requires_purchase: true,
  days: 7,
  regular_gb: 15,
};
let emailLinked = false;

export function demoLoginRewardEmailUnlinked(): boolean {
  return scenario === "link-email" && !emailLinked;
}

export function completeDemoRewardEmailLink(): void {
  emailLinked = true;
}

export function demoLoginRewards(telegramLinked: boolean): LoginMethodReward[] {
  if (scenario === "combined" && !telegramLinked)
    return [
      {
        ...emptyTerms,
        method: "telegram",
        status: "available",
        requires_purchase: true,
        regular_gb: 15,
      },
    ];
  if (scenario === "link-email")
    return [
      {
        ...emptyTerms,
        method: "email",
        status: emailLinked ? "applied" : "available",
        requires_purchase: false,
        amount_minor: 12550,
        currency: "RUB",
      },
      { ...googleOffer, requires_purchase: false },
    ];
  if (scenario === "offers")
    return [
      googleOffer,
      {
        ...emptyTerms,
        method: "yandex",
        status: "available",
        requires_purchase: true,
        premium_gb: 5,
      },
    ];
  if (scenario === "receipts")
    return [
      {
        ...emptyTerms,
        method: "google",
        status: "awaiting_payment",
        requires_purchase: true,
        days: 7,
        regular_gb: 15,
      },
      {
        ...emptyTerms,
        method: "email",
        status: "applied",
        requires_purchase: false,
        amount_minor: 12550,
        currency: "RUB",
      },
      {
        ...emptyTerms,
        method: "yandex",
        status: "pending",
        requires_purchase: false,
        premium_gb: 5,
      },
    ];
  return [];
}
