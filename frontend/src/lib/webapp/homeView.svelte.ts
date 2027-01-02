/**
 * What the blocks of the home screen derive from the screen's data: the texts of the
 * subscription, which of its parts are shown (the theme's `home_*_visibility`), the
 * trial offer and the order of the action buttons. One instance per home screen;
 * every block reads it, so a block that moves keeps the same answers.
 */
import { isSharedSubscription } from "./subscriptionSources.js";
import { formatSubscriptionCountdown, formatTrafficGb } from "./formatters.js";
import { shouldShowUserBalance } from "./balanceUiPolicy.js";
import {
  DEFAULT_HOME_ELEMENT_VISIBILITY,
  themeHomeElementIsVisible,
  type HomeElementVisibility,
} from "./themeStyle.js";
import {
  activeSubscriptionTermLabel,
  premiumNextResetLabel,
  premiumServerLabels,
  premiumTitle,
  premiumTrafficLabel,
  premiumTrafficLimitVisible,
  premiumTrafficPercent,
  premiumTrafficResetLabel,
  regularTrafficLimitVisible,
  trafficLabel,
  trafficNextResetLabel,
  trafficPercent,
  trafficResetLabel,
  trafficResetScheduled,
} from "./traffic.js";
import type {
  AppSettings,
  BalanceView,
  ReferralState,
  SubscriptionView,
  TermUnitLabel,
  Translate,
} from "./types.js";

const SUBSCRIPTION_EXPIRY_WARNING_MS = 72 * 60 * 60 * 1000;
const SUBSCRIPTION_EXPIRING_SOON_MS = 24 * 60 * 60 * 1000;
const COUNTDOWN_IDLE_REFRESH_MS = 60_000;

/** The data of the home screen the derived values depend on. */
export type HomeViewInput = {
  appSettings: AppSettings;
  balance: BalanceView;
  canChangeTariff: boolean;
  currentTariffName: string;
  hasActiveTariffSubscription: boolean;
  hasMultipleTariffs: boolean;
  homeElementVisibility?: HomeElementVisibility;
  premiumTrafficTopupUnlocked: boolean;
  referral: ReferralState;
  regularTrafficTopupBarClickable: boolean;
  regularTrafficTopupUnlocked: boolean;
  subscription: SubscriptionView;
  termUnitLabel: TermUnitLabel;
  t: Translate;
};

function parseEndMs(sub: SubscriptionView): number | null {
  const raw = String(sub?.end_date || "").trim();
  if (!raw) return null;
  const parsed = Date.parse(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

function dateOnlyFromEndText(text: unknown): string {
  const value = String(text || "").trim();
  if (!value) return "";
  return value.split(/\s+/)[0] || value;
}

function dateOnlyFromIso(text: unknown): string {
  const match = String(text || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
  return match ? `${match[3]}.${match[2]}.${match[1]}` : "";
}

export function regularTrafficDepleted(sub: SubscriptionView): boolean {
  const used = Number(sub?.traffic_used_bytes || 0);
  const limit = Number(sub?.traffic_limit_bytes || 0);
  return limit > 0 && used >= limit;
}

export class HomeView {
  /** The current time, ticking while the end of the subscription is shown counting down. */
  nowMs = $state(Date.now());
  pageVisible = $state(typeof document === "undefined" || document.visibilityState !== "hidden");

  #input: () => HomeViewInput;

  constructor(input: () => HomeViewInput) {
    this.#input = input;
  }

  get input(): HomeViewInput {
    return this.#input();
  }
  get subscription(): SubscriptionView {
    return this.input.subscription;
  }
  get t(): Translate {
    return this.input.t;
  }
  get visibility(): HomeElementVisibility {
    return this.input.homeElementVisibility ?? DEFAULT_HOME_ELEMENT_VISIBILITY;
  }

  // Traffic, with the screen's translations.
  trafficPercent = (sub: SubscriptionView = this.subscription) => trafficPercent(sub);
  trafficLabel = (sub: SubscriptionView = this.subscription) => trafficLabel(sub, this.t);
  trafficResetLabel = (sub: SubscriptionView = this.subscription) => trafficResetLabel(sub, this.t);
  trafficResetScheduled = (sub: SubscriptionView = this.subscription) => trafficResetScheduled(sub);
  trafficNextResetLabel = (sub: SubscriptionView = this.subscription) =>
    trafficNextResetLabel(sub, this.t);
  regularTrafficLimitVisible = (sub: SubscriptionView = this.subscription) =>
    regularTrafficLimitVisible(sub);
  regularTrafficDepleted = (sub: SubscriptionView = this.subscription) =>
    regularTrafficDepleted(sub);
  premiumTrafficAvailable = (sub: SubscriptionView = this.subscription) =>
    !regularTrafficDepleted(sub);
  premiumTrafficPercent = (sub: SubscriptionView = this.subscription) => premiumTrafficPercent(sub);
  premiumTrafficLimitVisible = (sub: SubscriptionView = this.subscription) =>
    premiumTrafficLimitVisible(sub);
  premiumTrafficLabel = (sub: SubscriptionView = this.subscription) =>
    premiumTrafficLabel(sub, this.t);
  premiumNextResetLabel = (sub: SubscriptionView = this.subscription) =>
    premiumNextResetLabel(sub, this.t);
  premiumTitle = (sub: SubscriptionView = this.subscription) => premiumTitle(sub, this.t);
  premiumServerLabels = (sub: SubscriptionView = this.subscription) => premiumServerLabels(sub);
  premiumTrafficMetaLabel = (sub: SubscriptionView = this.subscription) =>
    sub?.premium_is_limited
      ? this.t("wa_premium_access_limited", {}, "Premium access is temporarily limited")
      : premiumTrafficResetLabel(sub, this.t);
  regularTrafficCardClass = (sub: SubscriptionView = this.subscription) =>
    [
      "traffic-card-compact",
      this.input.regularTrafficTopupBarClickable ? "traffic-card-clickable" : "",
      regularTrafficDepleted(sub) ? "traffic-card-depleted" : "",
    ]
      .filter(Boolean)
      .join(" ");

  // Used-up traffic is the problem to solve first: its top-up becomes the
  // primary action instead of the third secondary button.
  depletedTopupFirst = $derived(
    Boolean(this.subscription.active) &&
      this.input.regularTrafficTopupUnlocked &&
      regularTrafficLimitVisible(this.subscription) &&
      regularTrafficDepleted(this.subscription)
  );

  // The trial offer.
  trialTrafficLabel = () => {
    const limit = Number(this.input.appSettings?.trial_traffic_limit_gb || 0);
    return limit > 0 ? formatTrafficGb(limit) : this.t("wa_unlimited_traffic");
  };
  trialDurationLabel = () => {
    const days = Number(this.input.appSettings?.trial_duration_days || 0);
    return this.t("wa_sub_term_value_unit", {
      value: days,
      unit: this.input.termUnitLabel(days, "day"),
    });
  };
  trialOfferAvailable = $derived(
    Boolean(
      !this.subscription?.active &&
      this.input.appSettings?.trial_enabled &&
      this.input.appSettings?.trial_available
    )
  );
  trialPaymentEnabled = $derived(Boolean(this.input.appSettings?.trial_payment_enabled));
  trialRequiresOauth = $derived(
    Boolean(
      !this.subscription?.active &&
      this.input.appSettings?.trial_enabled &&
      this.input.appSettings?.trial_requires_oauth
    )
  );
  trialRequiresTelegram = $derived(
    Boolean(
      this.trialRequiresOauth && this.input.appSettings?.trial_block_reason === "disposable_email"
    )
  );
  referralWelcomeRequiresTelegram = $derived(
    Boolean(
      !this.subscription?.active &&
      this.input.referral?.welcome_bonus_requires_telegram &&
      Number(this.input.referral?.welcome_bonus_days || 0) > 0
    )
  );
  // A trial/welcome card above already carries the screen's primary action, so
  // the purchase button steps down to secondary instead of competing with it.
  trialCardHasPrimary = $derived(
    this.trialOfferAvailable || this.trialRequiresOauth || this.referralWelcomeRequiresTelegram
  );

  // The end of the subscription.
  subscriptionEndAtMs = $derived(parseEndMs(this.subscription));
  subscriptionEndMs = $derived(this.subscription?.active ? this.subscriptionEndAtMs : null);
  subscriptionExpired = $derived(
    Boolean(
      !this.subscription?.active &&
      (String(this.subscription?.status || "").toUpperCase() === "EXPIRED" ||
        (this.subscriptionEndAtMs && this.subscriptionEndAtMs <= this.nowMs))
    )
  );
  subscriptionRemainingMs = $derived(Math.max(0, Number(this.subscriptionEndMs || 0) - this.nowMs));
  subscriptionExpiryWarning = $derived(
    Boolean(
      this.subscription?.active &&
      // The owner renews it; the day of it is theirs to watch.
      !isSharedSubscription(this.subscription) &&
      this.subscriptionEndMs &&
      this.subscriptionRemainingMs > 0 &&
      this.subscriptionRemainingMs <= SUBSCRIPTION_EXPIRY_WARNING_MS
    )
  );
  subscriptionExpiringSoon = $derived(
    Boolean(
      this.subscription?.active &&
      !isSharedSubscription(this.subscription) &&
      this.subscriptionEndMs &&
      this.subscriptionRemainingMs > 0 &&
      this.subscriptionRemainingMs < SUBSCRIPTION_EXPIRING_SOON_MS
    )
  );
  subscriptionTermDisplayText = $derived(
    this.subscriptionExpiringSoon
      ? this.t("wa_subscription_expiring_soon", {}, "Ending soon!")
      : activeSubscriptionTermLabel(this.subscription, {
          t: this.t,
          termUnitLabel: this.input.termUnitLabel,
        })
  );
  subscriptionEndDisplayText = $derived.by(() => {
    const sub = this.subscription;
    const date = dateOnlyFromEndText(sub?.end_date_text) || dateOnlyFromIso(sub?.end_date);
    if (!this.subscriptionExpiryWarning) return date;
    const countdown = formatSubscriptionCountdown(this.subscriptionRemainingMs);
    const label = this.t(
      "wa_subscription_remaining_countdown",
      { countdown },
      `left: ${countdown}`
    );
    return `${date || sub.end_date_text} · ${label}`;
  });
  statusCardClass = $derived(
    ["status-card", this.subscriptionExpiryWarning ? "status-card-warning" : ""]
      .filter(Boolean)
      .join(" ")
  );
  autoRenewVisible = $derived(
    Boolean(this.subscription?.active && this.subscription?.auto_renew_available)
  );
  autoRenewEnabled = $derived(Boolean(this.subscription?.auto_renew_enabled));

  // Which parts of the subscription the theme shows (home_*_visibility).
  showSubscriptionPeriod = $derived(
    this.subscriptionExpiryWarning ||
      themeHomeElementIsVisible(
        this.visibility.subscriptionPeriod,
        Boolean(this.subscription.active && this.subscriptionTermDisplayText),
        Boolean(this.subscription.active && this.subscriptionTermDisplayText)
      )
  );
  showTariffName = $derived(
    themeHomeElementIsVisible(
      this.visibility.tariffName,
      Boolean(
        this.input.hasActiveTariffSubscription &&
        this.input.hasMultipleTariffs &&
        this.input.currentTariffName
      ),
      Boolean(this.input.hasActiveTariffSubscription && this.input.currentTariffName)
    )
  );
  showSubscriptionEnd = $derived(
    this.subscriptionExpiryWarning ||
      this.subscriptionExpired ||
      themeHomeElementIsVisible(
        this.visibility.subscriptionEnd,
        Boolean(
          this.subscription.active &&
          (this.subscriptionEndDisplayText || this.subscription.remaining_text)
        ),
        Boolean(
          this.subscription.active &&
          (this.subscriptionEndDisplayText || this.subscription.remaining_text)
        )
      )
  );
  showChangeTariff = $derived(
    themeHomeElementIsVisible(
      this.visibility.changeTariff,
      Boolean(this.input.canChangeTariff),
      Boolean(this.input.canChangeTariff)
    )
  );
  showHomeBalance = $derived.by(() => {
    const balance = this.input.balance;
    const available = Boolean(
      balance.enabled ||
      Object.prototype.hasOwnProperty.call(balance, "amount") ||
      Object.prototype.hasOwnProperty.call(balance, "amount_minor")
    );
    return themeHomeElementIsVisible(
      this.visibility.balance,
      shouldShowUserBalance(balance),
      available
    );
  });
  showRegularTraffic = $derived(
    themeHomeElementIsVisible(
      this.visibility.regularTraffic,
      Boolean(this.subscription.active && regularTrafficLimitVisible(this.subscription)),
      Boolean(this.subscription.active && regularTrafficLimitVisible(this.subscription))
    )
  );
  showPremiumTraffic = $derived.by(() => {
    const sub = this.subscription;
    const available = Boolean(
      sub.active && !regularTrafficDepleted(sub) && premiumTrafficLimitVisible(sub)
    );
    return themeHomeElementIsVisible(this.visibility.premiumTraffic, available, available);
  });
  showAutoRenew = $derived(
    themeHomeElementIsVisible(
      this.visibility.autoRenew,
      this.autoRenewVisible,
      this.autoRenewVisible
    )
  );

  /**
   * Keeps `nowMs` moving while the subscription's end is near: every second in its
   * last three days, otherwise at most once a minute. Call from an effect.
   */
  tick(): (() => void) | undefined {
    if (!this.pageVisible || !this.subscription?.active || !this.subscriptionEndMs) return;
    const remainingMs = Math.max(0, Number(this.subscriptionEndMs) - this.nowMs);
    if (!remainingMs) return;
    const delay =
      remainingMs <= SUBSCRIPTION_EXPIRY_WARNING_MS
        ? 1000
        : Math.min(
            COUNTDOWN_IDLE_REFRESH_MS,
            Math.max(1000, remainingMs - SUBSCRIPTION_EXPIRY_WARNING_MS)
          );
    const timer = window.setTimeout(() => {
      this.nowMs = Date.now();
    }, delay);
    return () => window.clearTimeout(timer);
  }

  /** Follows the page's visibility; returns the listener's removal. */
  watchVisibility(): () => void {
    const onVisibilityChange = () => {
      this.pageVisible = document.visibilityState !== "hidden";
      if (this.pageVisible) this.nowMs = Date.now();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }
}
