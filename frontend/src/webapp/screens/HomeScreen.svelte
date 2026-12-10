<script lang="ts">
  import type { ApiClient } from "$lib/webapp/publicApi";
  import { createHomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import SurveyCards from "../SurveyCards.svelte";
  import HomeLoginRewards from "../HomeLoginRewards.svelte";
  import type { LoginMethodLink, LoginMethodReward } from "$lib/webapp/rewardPresentation";
  import ThemeEffectSurface from "../ThemeEffectSurface.svelte";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import { onMount, untrack } from "svelte";
  import { slide } from "svelte/transition";
  import {
    CheckCircle2,
    CalendarDays,
    CircleQuestionMark,
    CreditCard,
    Database,
    Download,
    Gift,
    Repeat2,
    Send,
  } from "$components/ui/icons.js";

  import MaintenanceAnnouncements from "../MaintenanceAnnouncements.svelte";
  import HomeLogoEditor from "../HomeLogoEditor.svelte";
  import { currentLogoSession } from "$lib/webapp/logoEditor";
  import HomeAnnouncement from "../HomeAnnouncement.svelte";
  import { parseMaintenanceAppearance } from "$lib/webapp/bannerAppearance";
  import HomeAnnouncements from "../HomeAnnouncements.svelte";
  import { watchOverflow } from "$lib/webapp/overflowWatch";
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import { AttentionDot } from "$components/ui/index.js";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import NotificationPreferenceSwitch from "$components/patterns/NotificationPreferenceSwitch.svelte";
  import TelegramNotificationsBanner from "../TelegramNotificationsBanner.svelte";
  import ServerStatusCard from "../ServerStatusCard.svelte";
  import HomeCompactSummaryCard from "../HomeCompactSummaryCard.svelte";
  import HomeBalanceCard from "../HomeBalanceCard.svelte";
  import { LinearProgress } from "$components/patterns/webapp/index.js";
  import { formatTrafficGb } from "../../lib/webapp/formatters.js";
  import { shouldShowUserBalance } from "$lib/webapp/balanceUiPolicy.js";
  import {
    DEFAULT_HOME_ELEMENT_VISIBILITY,
    themeHomeElementIsVisible,
    type HomeElementVisibility,
  } from "$lib/webapp/themeStyle.js";
  import {
    trafficPercent as trafficPercentFn,
    trafficLabel as trafficLabelFn,
    trafficResetLabel as trafficResetLabelFn,
    trafficResetScheduled as trafficResetScheduledFn,
    trafficNextResetLabel as trafficNextResetLabelFn,
    regularTrafficLimitVisible as regularTrafficLimitVisibleFn,
    premiumTrafficPercent as premiumTrafficPercentFn,
    premiumTrafficLabel as premiumTrafficLabelFn,
    premiumNextResetLabel as premiumNextResetLabelFn,
    premiumTrafficResetLabel as premiumTrafficResetLabelFn,
    premiumTrafficLimitVisible as premiumTrafficLimitVisibleFn,
    premiumTitle as premiumTitleFn,
    premiumServerLabels as premiumServerLabelsFn,
    activeSubscriptionTermLabel as activeSubscriptionTermLabelFn,
  } from "../../lib/webapp/traffic.js";
  import type {
    AppSettings,
    BalanceView,
    BooleanAction,
    BrandConfig,
    ReferralState,
    SubscriptionView,
    TermUnitLabel,
    Translate,
    OpenLinkAction,
    VoidAction,
  } from "$lib/webapp/types.js";
  import type { ServerStatusStore } from "$lib/webapp/stores/serverStatusStore.svelte";

  const logoEditor = currentLogoSession();
  let logoSlot = $state<HTMLElement>();
  let crowded = $state(false);
  const SUBSCRIPTION_EXPIRY_WARNING_MS = 72 * 60 * 60 * 1000;
  const SUBSCRIPTION_EXPIRING_SOON_MS = 24 * 60 * 60 * 1000;
  const RESET_DETAIL_TRANSITION = { duration: 220 };
  const REGULAR_TRAFFIC_RESET_DETAIL_ID = "regular-traffic-reset-detail";
  const PREMIUM_TRAFFIC_RESET_DETAIL_ID = "premium-traffic-reset-detail";
  const COUNTDOWN_IDLE_REFRESH_MS = 60_000;

  let {
    api,
    account = "",
    language = "ru",
    surveyApi,
    onSurveyClosed = () => {},
    loginMethodRewards,
    loginMethodLink,
    routePrefix = "",
    appSettings = {},
    balance = {} as BalanceView,
    brand = {},
    brandTitle = "",
    canChangeTariff = false,
    premiumTrafficTopupBarClickable = false,
    premiumTrafficTopupUnlocked = false,
    regularTrafficTopupBarClickable = false,
    regularTrafficTopupUnlocked = false,
    referral = {},
    currentTariffName = "",
    hasActiveTariffSubscription = false,
    hasMultipleTariffs = false,
    subscription = {},
    autoRenewBusy = false,
    linkTelegramBusy = false,
    telegramNotificationsNeedPrompt = false,
    telegramNotificationsStartLink = "",
    telegramNotificationsStatus = "unknown",
    trafficMode = false,
    trialBusy = false,
    termUnitLabel = () => "",
    activateTrial = () => {},
    toggleAutoRenew = () => {},
    linkTelegramAndActivateTrial = () => {},
    linkTelegramAndClaimReferralWelcome = () => {},
    openConnectLink = () => {},
    openPaymentModal = () => {},
    openBalanceTopup = () => {},
    openTelegramNotificationsBot = () => {},
    openRegularTopupModal = () => {},
    openPremiumTopupModal = () => {},
    openTariffChangeModal = () => {},
    goSecurity = () => {},
    goStatus = () => {},
    openExternalLink = () => {},
    serverStatusShowOnHome = false,
    compactHomeEnabled = false,
    homeElementVisibility = DEFAULT_HOME_ELEMENT_VISIBILITY,
    statusStore,
    primaryPayActionLabel = () => "",
    t = (key) => key,
  }: {
    api?: ApiClient["api"];
    /** The signed-in account: home keeps its banners and surveys per account. */
    account?: string;
    language?: string;
    appSettings?: AppSettings;
    balance?: BalanceView;
    brand?: BrandConfig;
    surveyApi?: ApiClient["api"];
    onSurveyClosed?: VoidAction;
    loginMethodRewards?: LoginMethodReward[];
    loginMethodLink: LoginMethodLink;
    routePrefix?: string;
    brandTitle?: string;
    canChangeTariff?: boolean;
    premiumTrafficTopupBarClickable?: boolean;
    premiumTrafficTopupUnlocked?: boolean;
    regularTrafficTopupBarClickable?: boolean;
    regularTrafficTopupUnlocked?: boolean;
    referral?: ReferralState;
    currentTariffName?: string;
    hasActiveTariffSubscription?: boolean;
    hasMultipleTariffs?: boolean;
    subscription?: SubscriptionView;
    autoRenewBusy?: boolean;
    linkTelegramBusy?: boolean;
    telegramNotificationsNeedPrompt?: boolean;
    telegramNotificationsStartLink?: string;
    telegramNotificationsStatus?: string;
    trafficMode?: boolean;
    trialBusy?: boolean;
    termUnitLabel?: TermUnitLabel;
    activateTrial?: VoidAction;
    toggleAutoRenew?: BooleanAction;
    linkTelegramAndActivateTrial?: VoidAction;
    linkTelegramAndClaimReferralWelcome?: VoidAction;
    openConnectLink?: VoidAction;
    openPaymentModal?: VoidAction;
    openBalanceTopup?: VoidAction;
    openTelegramNotificationsBot?: VoidAction;
    openRegularTopupModal?: VoidAction;
    openPremiumTopupModal?: VoidAction;
    openTariffChangeModal?: VoidAction;
    goSecurity?: VoidAction;
    goStatus?: VoidAction;
    openExternalLink?: OpenLinkAction;
    serverStatusShowOnHome?: boolean;
    compactHomeEnabled?: boolean;
    homeElementVisibility?: HomeElementVisibility;
    statusStore: ServerStatusStore;
    primaryPayActionLabel?: () => string;
    t?: Translate;
  } = $props();

  let pageVisible = $state(
    typeof document === "undefined" || document.visibilityState !== "hidden"
  );

  let nowMs = $state(Date.now());
  let regularTrafficResetOpen = $state(false);
  let premiumTrafficResetOpen = $state(false);

  function trafficPercent(sub: SubscriptionView) {
    return trafficPercentFn(sub);
  }
  function trafficLabel(sub: SubscriptionView) {
    return trafficLabelFn(sub, t);
  }
  function trafficResetLabel(sub: SubscriptionView) {
    return trafficResetLabelFn(sub, t);
  }
  function trafficResetScheduled(sub: SubscriptionView = subscription) {
    return trafficResetScheduledFn(sub);
  }
  function trafficNextResetLabel(sub: SubscriptionView) {
    return trafficNextResetLabelFn(sub, t);
  }
  function regularTrafficLimitVisible(sub: SubscriptionView = subscription) {
    return regularTrafficLimitVisibleFn(sub);
  }
  function regularTrafficDepleted(sub: SubscriptionView = subscription) {
    const used = Number(sub?.traffic_used_bytes || 0);
    const limit = Number(sub?.traffic_limit_bytes || 0);
    return limit > 0 && used >= limit;
  }
  // Used-up traffic is the problem to solve first: its top-up becomes the
  // primary action instead of the third secondary button.
  const depletedTopupFirst = $derived(
    Boolean(subscription.active) &&
      regularTrafficTopupUnlocked &&
      regularTrafficLimitVisible(subscription) &&
      regularTrafficDepleted(subscription)
  );
  function regularTrafficCardClass(sub: SubscriptionView = subscription) {
    return [
      "traffic-card-compact",
      regularTrafficTopupBarClickable ? "traffic-card-clickable" : "",
      regularTrafficDepleted(sub) ? "traffic-card-depleted" : "",
    ]
      .filter(Boolean)
      .join(" ");
  }
  function premiumTrafficAvailable(sub: SubscriptionView = subscription) {
    return !regularTrafficDepleted(sub);
  }
  function premiumTrafficPercent(sub: SubscriptionView) {
    return premiumTrafficPercentFn(sub);
  }
  function premiumTrafficLimitVisible(sub: SubscriptionView = subscription) {
    return premiumTrafficLimitVisibleFn(sub);
  }
  function premiumTrafficLabel(sub: SubscriptionView) {
    return premiumTrafficLabelFn(sub, t);
  }
  function premiumNextResetLabel(sub: SubscriptionView) {
    return premiumNextResetLabelFn(sub, t);
  }
  function premiumTrafficResetLabel(sub: SubscriptionView) {
    return premiumTrafficResetLabelFn(sub, t);
  }
  function premiumTitle(sub: SubscriptionView = subscription) {
    return premiumTitleFn(sub, t);
  }
  function premiumTrafficMetaLabel(sub: SubscriptionView = subscription) {
    return sub?.premium_is_limited
      ? t("wa_premium_access_limited", {}, "Premium access is temporarily limited")
      : premiumTrafficResetLabel(sub);
  }
  function premiumServerLabels(sub: SubscriptionView) {
    return premiumServerLabelsFn(sub);
  }
  function activeSubscriptionTermLabel(sub: SubscriptionView) {
    return activeSubscriptionTermLabelFn(sub, { t, termUnitLabel });
  }
  function trialTrafficLabel() {
    const limit = Number(appSettings?.trial_traffic_limit_gb || 0);
    return limit > 0 ? formatTrafficGb(limit) : t("wa_unlimited_traffic");
  }
  function trialDurationLabel() {
    const days = Number(appSettings?.trial_duration_days || 0);
    return t("wa_sub_term_value_unit", {
      value: days,
      unit: termUnitLabel(days, "day"),
    });
  }
  function parseSubscriptionEndMs(sub: SubscriptionView) {
    const raw = String(sub?.end_date || "").trim();
    if (!raw) return null;
    const parsed = Date.parse(raw);
    return Number.isFinite(parsed) ? parsed : null;
  }
  function dateOnlyFromEndText(text: unknown) {
    const value = String(text || "").trim();
    if (!value) return "";
    return value.split(/\s+/)[0] || value;
  }
  function dateOnlyFromIso(text: unknown) {
    const match = String(text || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    return match ? `${match[3]}.${match[2]}.${match[1]}` : "";
  }
  function subscriptionEndDateLabel(sub: SubscriptionView) {
    return dateOnlyFromEndText(sub?.end_date_text) || dateOnlyFromIso(sub?.end_date);
  }
  function formatSubscriptionCountdown(ms: number) {
    const totalSeconds = Math.max(0, Math.floor(ms / 1000));
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;
    const pad = (value: number) => String(value).padStart(2, "0");
    return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
  }

  const trialOfferAvailable = $derived(
    Boolean(!subscription?.active && appSettings?.trial_enabled && appSettings?.trial_available)
  );
  const trialPaymentEnabled = $derived(Boolean(appSettings?.trial_payment_enabled));
  const trialRequiresOauth = $derived(
    Boolean(
      !subscription?.active && appSettings?.trial_enabled && appSettings?.trial_requires_oauth
    )
  );
  const trialRequiresTelegram = $derived(
    Boolean(trialRequiresOauth && appSettings?.trial_block_reason === "disposable_email")
  );
  const referralWelcomeRequiresTelegram = $derived(
    Boolean(
      !subscription?.active &&
      referral?.welcome_bonus_requires_telegram &&
      Number(referral?.welcome_bonus_days || 0) > 0
    )
  );
  // A trial/welcome card above already carries the screen's primary action, so
  // the purchase button steps down to secondary instead of competing with it.
  const trialCardHasPrimary = $derived(
    trialOfferAvailable || trialRequiresOauth || referralWelcomeRequiresTelegram
  );
  const subscriptionEndAtMs = $derived(parseSubscriptionEndMs(subscription));
  const subscriptionEndMs = $derived(subscription?.active ? subscriptionEndAtMs : null);
  const subscriptionExpired = $derived(
    Boolean(
      !subscription?.active &&
      (String(subscription?.status || "").toUpperCase() === "EXPIRED" ||
        (subscriptionEndAtMs && subscriptionEndAtMs <= nowMs))
    )
  );
  const subscriptionRemainingMs = $derived(Math.max(0, Number(subscriptionEndMs || 0) - nowMs));
  const subscriptionExpiryWarning = $derived(
    Boolean(
      subscription?.active &&
      subscriptionEndMs &&
      subscriptionRemainingMs > 0 &&
      subscriptionRemainingMs <= SUBSCRIPTION_EXPIRY_WARNING_MS
    )
  );
  const subscriptionEndDateText = $derived(subscriptionEndDateLabel(subscription));
  const subscriptionEndCountdown = $derived(formatSubscriptionCountdown(subscriptionRemainingMs));
  const subscriptionEndCountdownLabel = $derived(
    t(
      "wa_subscription_remaining_countdown",
      { countdown: subscriptionEndCountdown },
      `left: ${subscriptionEndCountdown}`
    )
  );
  const subscriptionExpiringSoon = $derived(
    Boolean(
      subscription?.active &&
      subscriptionEndMs &&
      subscriptionRemainingMs > 0 &&
      subscriptionRemainingMs < SUBSCRIPTION_EXPIRING_SOON_MS
    )
  );
  const subscriptionTermDisplayText = $derived(
    subscriptionExpiringSoon
      ? t("wa_subscription_expiring_soon", {}, "Ending soon!")
      : activeSubscriptionTermLabel(subscription)
  );
  const subscriptionEndDisplayText = $derived(
    subscriptionExpiryWarning
      ? `${subscriptionEndDateText || subscription.end_date_text} \u00b7 ${subscriptionEndCountdownLabel}`
      : subscriptionEndDateText
  );
  const statusCardClass = $derived(
    ["status-card", subscriptionExpiryWarning ? "status-card-warning" : ""]
      .filter(Boolean)
      .join(" ")
  );
  const autoRenewVisible = $derived(
    Boolean(subscription?.active && subscription?.auto_renew_available)
  );
  const autoRenewEnabled = $derived(Boolean(subscription?.auto_renew_enabled));
  const balanceAvailable = $derived(
    Boolean(
      balance.enabled ||
      Object.prototype.hasOwnProperty.call(balance, "amount") ||
      Object.prototype.hasOwnProperty.call(balance, "amount_minor")
    )
  );
  const showSubscriptionPeriod = $derived(
    subscriptionExpiryWarning ||
      themeHomeElementIsVisible(
        homeElementVisibility.subscriptionPeriod,
        Boolean(subscription.active && subscriptionTermDisplayText),
        Boolean(subscription.active && subscriptionTermDisplayText)
      )
  );
  const showTariffName = $derived(
    themeHomeElementIsVisible(
      homeElementVisibility.tariffName,
      Boolean(hasActiveTariffSubscription && hasMultipleTariffs && currentTariffName),
      Boolean(hasActiveTariffSubscription && currentTariffName)
    )
  );
  const showSubscriptionEnd = $derived(
    subscriptionExpiryWarning ||
      subscriptionExpired ||
      themeHomeElementIsVisible(
        homeElementVisibility.subscriptionEnd,
        Boolean(subscription.active && (subscriptionEndDisplayText || subscription.remaining_text)),
        Boolean(subscription.active && (subscriptionEndDisplayText || subscription.remaining_text))
      )
  );
  const showChangeTariff = $derived(
    themeHomeElementIsVisible(
      homeElementVisibility.changeTariff,
      Boolean(canChangeTariff),
      Boolean(canChangeTariff)
    )
  );
  const showHomeBalance = $derived(
    themeHomeElementIsVisible(
      homeElementVisibility.balance,
      shouldShowUserBalance(balance),
      balanceAvailable
    )
  );
  const showRegularTraffic = $derived(
    themeHomeElementIsVisible(
      homeElementVisibility.regularTraffic,
      Boolean(subscription.active && regularTrafficLimitVisible(subscription)),
      Boolean(subscription.active && regularTrafficLimitVisible(subscription))
    )
  );
  const showPremiumTraffic = $derived(
    themeHomeElementIsVisible(
      homeElementVisibility.premiumTraffic,
      Boolean(
        subscription.active &&
        premiumTrafficAvailable(subscription) &&
        premiumTrafficLimitVisible(subscription)
      ),
      Boolean(
        subscription.active &&
        premiumTrafficAvailable(subscription) &&
        premiumTrafficLimitVisible(subscription)
      )
    )
  );
  const showAutoRenew = $derived(
    themeHomeElementIsVisible(homeElementVisibility.autoRenew, autoRenewVisible, autoRenewVisible)
  );

  $effect(() => {
    if (!pageVisible || !subscription?.active || !subscriptionEndMs) return;
    const remainingMs = Math.max(0, Number(subscriptionEndMs) - nowMs);
    if (!remainingMs) return;
    const delay =
      remainingMs <= SUBSCRIPTION_EXPIRY_WARNING_MS
        ? 1000
        : Math.min(
            COUNTDOWN_IDLE_REFRESH_MS,
            Math.max(1000, remainingMs - SUBSCRIPTION_EXPIRY_WARNING_MS)
          );
    const countdownTimer = window.setTimeout(() => {
      nowMs = Date.now();
    }, delay);
    return () => window.clearTimeout(countdownTimer);
  });

  const dismissals = createHomeBannerDismissals(
    () => surveyApi ?? api,
    untrack(() => account)
  );

  onMount(() => {
    const onVisibilityChange = () => {
      pageVisible = document.visibilityState !== "hidden";
      if (pageVisible) nowMs = Date.now();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  });
</script>

{#if logoEditor}<HomeLogoEditor session={logoEditor} mark={logoSlot} {t} />{/if}
<main class="home-layout" {@attach watchOverflow((value) => (crowded = value))}>
  <div class="login-brand home-brand" style="position:relative;isolation:isolate">
    <ThemeEffectSurface name="home.header.surface" />
    <div class="home-logo-slot" bind:this={logoSlot}>
      <BrandMark {brand} size="xl" />
    </div>
    <h1>{brandTitle}</h1>
  </div>

  <div class="home-bottom" class:compact-home={compactHomeEnabled}>
    {#if telegramNotificationsNeedPrompt}
      <TelegramNotificationsBanner
        {dismissals}
        startLink={telegramNotificationsStartLink}
        status={telegramNotificationsStatus}
        onOpenBot={openTelegramNotificationsBot}
        {t}
      />
    {/if}
    <HomeAnnouncements {api} {account} {language} {dismissals} {t} />
    {#if serverStatusShowOnHome}<MaintenanceAnnouncements
        status={statusStore.data}
        {language}
        {dismissals}
        {t}
      />{/if}
    {#if subscription.grace_until}
      {@const style = parseMaintenanceAppearance(subscription.grace_banner_appearance)}
      <HomeAnnouncement
        title={t("wa_grace_title")}
        body={t("wa_subscription_grace_message", {
          date: new Date(String(subscription.grace_until)).toLocaleString(language, {
            dateStyle: "medium",
            timeStyle: "short",
          }),
        })}
        {...style}
      />
    {/if}
    {#snippet statusBlock()}
      {#if compactHomeEnabled}
        <UserExtensionPoint target="user.home.summary">
          <HomeCompactSummaryCard
            {balance}
            {subscription}
            {trafficMode}
            {currentTariffName}
            {hasActiveTariffSubscription}
            {subscriptionTermDisplayText}
            {subscriptionEndDisplayText}
            {subscriptionExpiryWarning}
            {subscriptionExpired}
            {autoRenewVisible}
            {autoRenewEnabled}
            {autoRenewBusy}
            {showSubscriptionPeriod}
            {showTariffName}
            {showSubscriptionEnd}
            {showChangeTariff}
            {showHomeBalance}
            {showRegularTraffic}
            {showPremiumTraffic}
            {showAutoRenew}
            {regularTrafficTopupBarClickable}
            {premiumTrafficTopupBarClickable}
            {openBalanceTopup}
            {openRegularTopupModal}
            {openPremiumTopupModal}
            {openTariffChangeModal}
            {toggleAutoRenew}
            {t}
          />
        </UserExtensionPoint>
      {:else}
        {#if showHomeBalance}
          <UserExtensionPoint target="user.home.balance">
            <HomeBalanceCard {balance} {openBalanceTopup} {t} />
          </UserExtensionPoint>
        {/if}

        <!-- A trial or welcome card already explains the inactive state and carries
             the primary action, so the inactive card would only repeat it. -->
        {#if subscription.active || (!trialCardHasPrimary && !subscription.grace_until)}
          <UserExtensionPoint target="user.home.subscription">
            {#if subscription.active}
              <Card class={statusCardClass} style="position:relative;isolation:isolate">
                <ThemeEffectSurface name="home.card.surface" />
                <div class="sub-status">
                  <CheckCircle2 class="sub-status-icon" size={23} />
                  <div class="sub-status-main">
                    <h2>
                      {trafficMode ? t("wa_home_access_active") : t("wa_home_subscription_active")}
                      {#if showSubscriptionPeriod}
                        <span class="meta-separator" aria-hidden="true"></span>
                        {subscriptionTermDisplayText}
                      {/if}
                    </h2>
                    {#if showTariffName || showSubscriptionEnd}
                      <div
                        class:sub-status-details-with-tariff={showTariffName && showSubscriptionEnd}
                        class="sub-status-details"
                      >
                        {#if showTariffName}
                          <p class="current-tariff-line">
                            {t("wa_current_tariff", { tariff: currentTariffName })}
                          </p>
                        {/if}
                        {#if showSubscriptionEnd}
                          <p class="subscription-end-line">
                            {subscriptionEndDisplayText
                              ? t("wa_until_date", { date: subscriptionEndDisplayText })
                              : subscription.remaining_text}
                          </p>
                        {/if}
                      </div>
                    {/if}
                  </div>
                  {#if showChangeTariff}
                    <Button
                      data-webapp-action="open-tariff-change"
                      class="status-tariff-action"
                      variant="secondary"
                      onclick={openTariffChangeModal}
                    >
                      <Repeat2 size={17} />
                      {t("wa_change_tariff")}
                    </Button>
                  {/if}
                </div>
                {#if showAutoRenew}
                  <!-- A switch row, like notification settings: one control in the
                       card instead of a framed box with a 28px button. -->
                  <div class="auto-renew-row">
                    <CalendarDays class="auto-renew-icon" size={18} />
                    <span class="auto-renew-copy">
                      <strong>{t("wa_auto_renew_title", {}, "Auto-renewal")}</strong>
                      <small>
                        {autoRenewEnabled
                          ? t(
                              "wa_auto_renew_on_hint",
                              {},
                              "We renew the subscription before it ends"
                            )
                          : t(
                              "wa_auto_renew_off_hint",
                              {},
                              "The subscription will not renew by itself"
                            )}
                      </small>
                    </span>
                    <NotificationPreferenceSwitch
                      checked={autoRenewEnabled}
                      disabled={autoRenewBusy ||
                        (!autoRenewEnabled && !subscription?.auto_renew_can_enable)}
                      ariaLabel={t("wa_auto_renew_title", {}, "Auto-renewal")}
                      onCheckedChange={(checked) => toggleAutoRenew(checked)}
                    />
                  </div>
                {/if}
              </Card>
            {:else}
              <HomeAnnouncement
                tone="danger"
                title={t("wa_home_subscription_inactive")}
                body={t("wa_home_subscription_inactive_hint")}
              />
            {/if}
          </UserExtensionPoint>
        {/if}
      {/if}

      {#if subscription.active}
        {#if !compactHomeEnabled}
          <UserExtensionPoint target="user.home.traffic">
            {#if showRegularTraffic}
              <Card compact class={regularTrafficCardClass(subscription)}>
                {#if regularTrafficTopupBarClickable}
                  <button
                    data-webapp-action="open-regular-topup"
                    class="card-click-target"
                    type="button"
                    onclick={openRegularTopupModal}
                    aria-label={t("wa_add_traffic")}
                  ></button>
                {/if}
                <div
                  class="premium-server-dropdown premium-server-dropdown-inline traffic-reset-dropdown"
                  data-open={regularTrafficResetOpen ? "true" : undefined}
                >
                  <button
                    class="traffic-summary-row premium-server-summary premium-server-trigger"
                    type="button"
                    aria-expanded={regularTrafficResetOpen}
                    aria-controls={REGULAR_TRAFFIC_RESET_DETAIL_ID}
                    onclick={() => {
                      regularTrafficResetOpen = !regularTrafficResetOpen;
                    }}
                  >
                    <span class="traffic-summary-left premium-summary-trigger">
                      <span class="premium-summary-copy">
                        {regularTrafficDepleted(subscription)
                          ? t("wa_home_traffic_depleted", {}, "Traffic used up")
                          : t("wa_home_traffic_used")}
                        {#if trafficResetScheduled(subscription)}
                          <span class="traffic-summary-separator" aria-hidden="true"></span>
                          {trafficResetLabel(subscription)}
                        {/if}
                      </span>
                      <CircleQuestionMark class="premium-server-help-icon" size={15} />
                    </span>
                    <strong class="traffic-summary-right">
                      <span>{trafficLabel(subscription)}</span>
                      <span class="traffic-summary-separator" aria-hidden="true"></span>
                      <span>{trafficPercent(subscription)}%</span>
                    </strong>
                  </button>
                  {#if regularTrafficResetOpen}
                    <div
                      id={REGULAR_TRAFFIC_RESET_DETAIL_ID}
                      class="premium-server-list premium-server-list-dropdown traffic-reset-detail"
                      transition:slide={RESET_DETAIL_TRANSITION}
                    >
                      <div class="traffic-reset-detail-inner">
                        {#if trafficResetScheduled(subscription)}
                          <div class="traffic-reset-date-row">
                            <small>{t("wa_traffic_next_reset_label", {}, "Next reset")}</small>
                            <strong>{trafficNextResetLabel(subscription)}</strong>
                          </div>
                        {:else}
                          <div class="traffic-reset-date-row">
                            <small>{t("wa_traffic_reset_policy", {}, "Traffic reset policy")}</small
                            >
                            <strong>{trafficResetLabel(subscription)}</strong>
                          </div>
                          <p class="traffic-reset-note">
                            {t(
                              "wa_traffic_reset_none_details",
                              {},
                              "Traffic does not reset automatically: available volume stays until you use it. If the tariff supports top-ups, you can add traffic with a separate package."
                            )}
                          </p>
                        {/if}
                      </div>
                    </div>
                  {/if}
                </div>
                <LinearProgress
                  value={trafficPercent(subscription)}
                  label={t("wa_home_traffic_used")}
                />
              </Card>
            {/if}
            {#if showPremiumTraffic}
              <Card
                compact
                class={`traffic-card-compact ${premiumTrafficTopupBarClickable ? "traffic-card-clickable " : ""}premium-traffic-card${subscription?.premium_is_limited ? " premium-traffic-card-limited" : ""}`}
              >
                {#if premiumTrafficTopupBarClickable}
                  <button
                    data-webapp-action="open-premium-topup"
                    class="card-click-target"
                    type="button"
                    onclick={openPremiumTopupModal}
                    aria-label={t("wa_add_traffic_premium", { target: premiumTitle(subscription) })}
                  ></button>
                {/if}
                <div
                  class="premium-server-dropdown premium-server-dropdown-inline traffic-reset-dropdown"
                  data-open={premiumTrafficResetOpen ? "true" : undefined}
                >
                  <button
                    class="traffic-summary-row premium-server-summary premium-server-trigger"
                    type="button"
                    aria-expanded={premiumTrafficResetOpen}
                    aria-controls={PREMIUM_TRAFFIC_RESET_DETAIL_ID}
                    onclick={() => {
                      premiumTrafficResetOpen = !premiumTrafficResetOpen;
                    }}
                  >
                    <span class="traffic-summary-left premium-summary-trigger">
                      <span class="premium-summary-copy">
                        {premiumTitle(subscription)}
                        <span class="traffic-summary-separator" aria-hidden="true"></span>
                        {premiumTrafficMetaLabel(subscription)}
                      </span>
                      <CircleQuestionMark class="premium-server-help-icon" size={15} />
                    </span>
                    <strong class="traffic-summary-right">
                      <span>{premiumTrafficLabel(subscription)}</span>
                      <span class="traffic-summary-separator" aria-hidden="true"></span>
                      <span>{premiumTrafficPercent(subscription)}%</span>
                    </strong>
                  </button>
                  {#if premiumTrafficResetOpen}
                    <div
                      id={PREMIUM_TRAFFIC_RESET_DETAIL_ID}
                      class="premium-server-list premium-server-list-dropdown traffic-reset-detail"
                      transition:slide={RESET_DETAIL_TRANSITION}
                    >
                      <div class="traffic-reset-detail-inner">
                        <div class="traffic-reset-date-row">
                          <small>{t("wa_traffic_next_reset_label", {}, "Next reset")}</small>
                          <strong>{premiumNextResetLabel(subscription)}</strong>
                        </div>
                        {#if premiumServerLabels(subscription).length}
                          <div>
                            {#each premiumServerLabels(subscription).slice(0, 8) as label, index (index)}
                              <span>{label}</span>
                            {/each}
                          </div>
                        {/if}
                      </div>
                    </div>
                  {/if}
                </div>
                <LinearProgress
                  class="premium-progress"
                  value={premiumTrafficPercent(subscription)}
                  label={premiumTitle(subscription)}
                />
              </Card>
            {/if}
          </UserExtensionPoint>
        {/if}
      {:else}
        {#if trialOfferAvailable}
          <Card class="trial-card trial-offer-card">
            <div class="trial-card-head">
              <Gift size={22} />
              <span>
                <strong>{t("wa_trial_offer_title", {}, "Start with a grace period")}</strong>
                <small>{t("wa_trial_title")}</small>
              </span>
            </div>
            <p class="trial-card-description">
              {trialPaymentEnabled
                ? t(
                    "wa_trial_offer_paid_description",
                    { duration: trialDurationLabel(), traffic: trialTrafficLabel() },
                    "Pay once to activate {duration} of trial access with {traffic}."
                  )
                : t(
                    "wa_trial_offer_description",
                    { duration: trialDurationLabel(), traffic: trialTrafficLabel() },
                    "Activate a trial: {duration} of access and {traffic} available to download for free."
                  )}
            </p>
            <div class="trial-card-facts">
              <span>
                <small>{t("wa_trial_duration_label", {}, "Duration")}</small>
                <strong>{trialDurationLabel()}</strong>
              </span>
              <span>
                <small>{t("wa_trial_download_traffic_label", {}, "Available to download")}</small>
                <strong>{trialTrafficLabel()}</strong>
              </span>
            </div>
            <Button class="wide trial-card-action" onclick={activateTrial} disabled={trialBusy}>
              <Gift size={18} />
              {trialPaymentEnabled
                ? t("wa_trial_pay_and_activate", {}, "Pay and activate")
                : t("wa_trial_try_free", {}, "Try for free")}
            </Button>
          </Card>
        {:else if trialRequiresOauth}
          <Card class="trial-card trial-offer-card">
            <div class="trial-card-head">
              <Gift size={22} />
              <span>
                <strong>
                  {trialRequiresTelegram
                    ? t("wa_trial_telegram_required_title", {}, "Link Telegram to start trial")
                    : t("wa_trial_oauth_required_title", {}, "Link an account to start trial")}
                </strong>
                <small>{t("wa_trial_title")}</small>
              </span>
            </div>
            <p class="trial-card-description">
              {trialRequiresTelegram
                ? t(
                    "wa_trial_telegram_required_description",
                    { duration: trialDurationLabel(), traffic: trialTrafficLabel() },
                    "To activate a {duration} trial with {traffic}, link Telegram first."
                  )
                : t(
                    "wa_trial_oauth_required_description",
                    { duration: trialDurationLabel(), traffic: trialTrafficLabel() },
                    "To activate a {duration} trial with {traffic}, link Telegram or another available login provider first."
                  )}
            </p>
            <div class="trial-card-facts">
              <span>
                <small>{t("wa_trial_duration_label", {}, "Duration")}</small>
                <strong>{trialDurationLabel()}</strong>
              </span>
              <span>
                <small>{t("wa_trial_download_traffic_label", {}, "Available to download")}</small>
                <strong>{trialTrafficLabel()}</strong>
              </span>
            </div>
            {#if trialRequiresTelegram}
              <Button
                class="wide trial-card-action settings-telegram-link-btn attention-wrap"
                variant="telegram"
                onclick={linkTelegramAndActivateTrial}
                disabled={linkTelegramBusy || trialBusy}
              >
                <AttentionDot />
                <Send size={18} />
                {t("wa_trial_link_telegram_and_activate", {}, "Link and activate")}
              </Button>
            {:else}
              <Button class="wide trial-card-action attention-wrap" onclick={goSecurity}>
                <AttentionDot />
                {t("wa_trial_choose_oauth_provider", {}, "Choose login provider")}
              </Button>
            {/if}
          </Card>
        {/if}
      {/if}
    {/snippet}
    <!-- A scrolling home shows the subscription before offers; keyed, so nothing remounts. -->
    {#each crowded ? ["status", "offers"] : ["offers", "status"] as block (block)}
      {#if block === "offers"}
        <HomeLoginRewards
          rewards={loginMethodRewards}
          link={loginMethodLink}
          {language}
          {dismissals}
          referral={!subscription.active && referralWelcomeRequiresTelegram
            ? {
                days: Number(referral.welcome_bonus_days || 0),
                busy: linkTelegramBusy,
                claim: linkTelegramAndClaimReferralWelcome,
              }
            : undefined}
          {t}
        />
        {#if surveyApi}<SurveyCards
            api={surveyApi}
            {account}
            {t}
            {routePrefix}
            {language}
            {dismissals}
            onclosed={onSurveyClosed}
          />{/if}
      {:else}{@render statusBlock()}{/if}
    {/each}

    {#if serverStatusShowOnHome}
      <UserExtensionPoint target="user.home.status">
        <ServerStatusCard {statusStore} {goStatus} {openExternalLink} {t} />
      </UserExtensionPoint>
    {/if}

    <div class="action-stack">
      {#if depletedTopupFirst}
        <Button
          data-webapp-action="open-regular-topup"
          class="wide"
          onclick={openRegularTopupModal}
        >
          <Database size={18} />
          {t("wa_add_traffic")}
        </Button>
      {/if}
      {#if subscription.active}
        <Button
          class="wide"
          variant={depletedTopupFirst ? "secondary" : "default"}
          onclick={openConnectLink}
        >
          <Download size={18} />
          {t("wa_install_and_configure")}
        </Button>
      {/if}
      <Button
        data-webapp-action="open-payment"
        class="wide"
        variant={subscription.active || trialCardHasPrimary ? "secondary" : "default"}
        onclick={openPaymentModal}
      >
        {#if subscription.active}
          <CreditCard size={18} />
        {:else if trafficMode}
          <Database size={18} />
        {/if}
        {primaryPayActionLabel()}
      </Button>
      {#if regularTrafficTopupUnlocked && regularTrafficLimitVisible(subscription) && !depletedTopupFirst}
        <Button
          data-webapp-action="open-regular-topup"
          class="wide"
          variant="secondary"
          onclick={openRegularTopupModal}
        >
          <Database size={18} />
          {t("wa_add_traffic")}
        </Button>
      {/if}
      {#if premiumTrafficTopupUnlocked && premiumTrafficAvailable(subscription) && premiumTrafficLimitVisible(subscription)}
        <Button
          data-webapp-action="open-premium-topup"
          class="wide"
          variant="secondary"
          onclick={openPremiumTopupModal}
        >
          <Database size={18} />
          {t("wa_add_traffic_premium", { target: premiumTitle(subscription) })}
        </Button>
      {/if}
    </div>
  </div>
</main>
