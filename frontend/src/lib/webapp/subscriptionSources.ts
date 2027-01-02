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

/** Devices of somebody else's subscription: nothing of it was bought by this customer. */
export function isSharedSubscription(sub: SubscriptionSource | null | undefined): boolean {
  return (
    String(sub?.provider || "")
      .trim()
      .toLowerCase() === "family"
  );
}

/** The tariff to renew first. Somebody else's plan is not a choice of this customer. */
export function ownTariffKey(
  sub:
    | (SubscriptionSource & {
        balance_renewal_eligible_tariff_key?: string | null;
        tariff_key?: string | null;
      })
    | null
    | undefined
): string | null | undefined {
  if (isSharedSubscription(sub)) return null;
  return sub?.balance_renewal_eligible_tariff_key || sub?.tariff_key;
}

/** A renewal of a tariff that is on sale: its customer does not choose among the others. */
export function renewsListedTariff(
  sub: (SubscriptionSource & { active?: boolean; tariff_key?: string | null }) | null | undefined,
  catalog: readonly { key?: unknown }[]
): boolean {
  return Boolean(
    sub?.active &&
    !isSharedSubscription(sub) &&
    sub.tariff_key &&
    catalog.some((tariff) => tariff.key === sub.tariff_key)
  );
}

/** A purchase replaces this subscription instead of adding days to it. */
export function yieldsToPurchase(sub: SubscriptionSource | null | undefined): boolean {
  return isTrialSubscription(sub) || isSharedSubscription(sub);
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
