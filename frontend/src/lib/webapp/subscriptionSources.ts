type SubscriptionSource = { provider?: unknown; is_trial?: unknown; status_from_panel?: unknown };

const unpaidProviders = new Set(["", "admin", "promo", "referral", "bonus"]);

export function isTrialSubscription(sub: SubscriptionSource | null | undefined): boolean {
  return Boolean(
    sub?.is_trial ||
    String(sub?.provider || "")
      .trim()
      .toLowerCase() === "trial" ||
    String(sub?.status_from_panel || "")
      .trim()
      .toUpperCase() === "TRIAL"
  );
}

export function isUnpaidSubscription(sub: SubscriptionSource | null | undefined): boolean {
  return Boolean(
    sub &&
    !isTrialSubscription(sub) &&
    unpaidProviders.has(
      String(sub.provider || "")
        .trim()
        .toLowerCase()
    )
  );
}
