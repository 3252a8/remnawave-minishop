<script lang="ts">
  import { Button } from "$components/ui/index.js";
  import Card from "$components/ui/card.svelte";
  import {
    CalendarDays,
    CheckCircle2,
    CreditCard,
    Database,
    Repeat2,
  } from "$components/ui/icons.js";
  import NotificationPreferenceSwitch from "$components/patterns/NotificationPreferenceSwitch.svelte";
  import type { HomeAction, HomeCare } from "$lib/webapp/homeCare";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import type { BalanceView, BooleanAction, Translate, VoidAction } from "$lib/webapp/types.js";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import HomeAnnouncement from "../HomeAnnouncement.svelte";
  import HomeBalanceCard from "../HomeBalanceCard.svelte";
  import HomeCompactSummaryCard from "../HomeCompactSummaryCard.svelte";
  import ThemeEffectSurface from "../ThemeEffectSurface.svelte";
  import { termBarShare } from "../parts/termBar.js";
  import { activeCheckoutLayout } from "../checkout/checkoutTemplate.svelte.js";
  import "../parts/term-bar.css";
  import type { HomeSheetView } from "./homeViews.js";
  import HomeSubscriptionView from "./HomeSubscriptionView.svelte";

  // The subscription of the home screen: the compact summary (subscription, traffic
  // and balance in one card), or the balance and the subscription card, or a view of
  // the theme (`HomeSubscriptionView`): one card with the action the state asks for.
  let {
    home,
    compact,
    view = null,
    care,
    beside = new Set(),
    joined = false,
    devicesData = null,
    term = false,
    tariffOrder = [],
    language = "ru",
    balance,
    trafficMode,
    currentTariffName,
    hasActiveTariffSubscription,
    autoRenewBusy,
    regularTrafficTopupBarClickable,
    premiumTrafficTopupBarClickable,
    openBalanceTopup,
    openRegularTopupModal,
    openPremiumTopupModal,
    openTariffChangeModal,
    openPaymentModal,
    toggleAutoRenew,
    t,
  }: {
    home: HomeView;
    compact: boolean;
    /** A view of the theme with a sheet of its own; null: the core's card. */
    view?: HomeSheetView | null;
    /** What the subscription needs now, for a view of the theme. */
    care: HomeCare;
    /** The blocks on the screen with the subscription: a view does not repeat them. */
    beside?: ReadonlySet<string>;
    /** The theme leaves no gap between the blocks. */
    joined?: boolean;
    /** The customer's devices, when the cabinet has them already. */
    devicesData?: Record<string, unknown> | null;
    /** The bar of the term in the card, in the tariff's colour. */
    term?: boolean;
    tariffOrder?: readonly string[];
    language?: string;
    balance: BalanceView;
    trafficMode: boolean;
    currentTariffName: string;
    hasActiveTariffSubscription: boolean;
    autoRenewBusy: boolean;
    regularTrafficTopupBarClickable: boolean;
    premiumTrafficTopupBarClickable: boolean;
    openBalanceTopup: VoidAction;
    openRegularTopupModal: VoidAction;
    openPremiumTopupModal: VoidAction;
    openTariffChangeModal: VoidAction;
    openPaymentModal: VoidAction;
    toggleAutoRenew: BooleanAction;
    t: Translate;
  } = $props();
  const isolatedSurface = "position:relative;isolation:isolate";
  const subscription = $derived(home.subscription);
  const shown = $derived(
    Boolean(subscription.active) || (!home.trialCardHasPrimary && !subscription.grace_until)
  );
  /** The actions of a view: what each opens is what the buttons below open. */
  const ACTIONS = {
    change: { icon: Repeat2, word: "wa_change_tariff", mark: "open-tariff-change" },
    renew: { icon: CreditCard, word: "wa_home_renew", mark: "open-payment" },
    choose: { icon: CreditCard, word: "wa_home_choose_tariff", mark: "open-payment" },
    topup: { icon: Database, word: "wa_add_traffic", mark: "open-regular-topup" },
  } as const;
  const opens = $derived<Record<HomeAction, VoidAction>>({
    change: openTariffChangeModal,
    renew: openPaymentModal,
    choose: openPaymentModal,
    topup: openRegularTopupModal,
  });
  /** What is left of the last paid period, for the bar of the term. */
  const termLeft = $derived.by(() => {
    const period = Number(subscription.last_paid_duration_days || 0);
    if (!term || !period) return null;
    return Math.min(1, Math.max(0, Number(subscription.days_left || 0)) / period);
  });
  const tariffAccent = $derived(
    activeCheckoutLayout()?.tariffs?.[String(subscription.tariff_key || "")]?.accent || null
  );
</script>

{#snippet tariffAction()}
  <Button
    data-webapp-action="open-tariff-change"
    class="status-tariff-action"
    variant="secondary"
    onclick={openTariffChangeModal}
  >
    <Repeat2 size={17} />
    {t("wa_change_tariff")}
  </Button>
{/snippet}

{#snippet autoRenewRow()}
  <!-- A switch row, like notification settings: one control in the
       card instead of a framed box with a 28px button. -->
  <div class="auto-renew-row">
    <CalendarDays class="auto-renew-icon" size={18} />
    <span class="auto-renew-copy">
      <strong>{t("wa_auto_renew_title", {}, "Auto-renewal")}</strong>
      <small>
        {home.autoRenewEnabled
          ? t("wa_auto_renew_on_hint", {}, "We renew the subscription before it ends")
          : t("wa_auto_renew_off_hint", {}, "The subscription will not renew by itself")}
      </small>
    </span>
    <NotificationPreferenceSwitch
      checked={home.autoRenewEnabled}
      disabled={autoRenewBusy || (!home.autoRenewEnabled && !subscription?.auto_renew_can_enable)}
      ariaLabel={t("wa_auto_renew_title", {}, "Auto-renewal")}
      onCheckedChange={(checked) => toggleAutoRenew(checked)}
    />
  </div>
{/snippet}

{#snippet viewAction(slim = false)}
  {#if care.action}
    {const { icon: Icon, word, mark } = $derived(ACTIONS[care.action])}
    <Button
      data-webapp-action={mark}
      data-home-action={care.action}
      class="home-act{slim ? ' is-slim' : ''}{care.main ? ' is-main' : ''}"
      variant={care.main ? "default" : "secondary"}
      onclick={opens[care.action]}
    >
      <Icon size={17} />
      <span>{t(word)}</span>
    </Button>
  {/if}
{/snippet}
{#snippet viewRenew()}
  {#if home.showAutoRenew}
    <div class="home-sub-renew">
      <span>{t("wa_auto_renew_title", {}, "Auto-renewal")}</span>
      <NotificationPreferenceSwitch
        checked={home.autoRenewEnabled}
        disabled={autoRenewBusy || (!home.autoRenewEnabled && !subscription?.auto_renew_can_enable)}
        ariaLabel={t("wa_auto_renew_title", {}, "Auto-renewal")}
        onCheckedChange={(checked) => toggleAutoRenew(checked)}
      />
    </div>
  {/if}
{/snippet}

{#if compact}
  <UserExtensionPoint target="user.home.summary">
    <HomeCompactSummaryCard
      {balance}
      {subscription}
      {trafficMode}
      {currentTariffName}
      {hasActiveTariffSubscription}
      subscriptionTermDisplayText={home.subscriptionTermDisplayText}
      subscriptionEndDisplayText={home.subscriptionEndDisplayText}
      subscriptionExpiryWarning={home.subscriptionExpiryWarning}
      subscriptionExpired={home.subscriptionExpired}
      autoRenewVisible={home.autoRenewVisible}
      autoRenewEnabled={home.autoRenewEnabled}
      {autoRenewBusy}
      showSubscriptionPeriod={home.showSubscriptionPeriod}
      showTariffName={home.showTariffName}
      showSubscriptionEnd={home.showSubscriptionEnd}
      showChangeTariff={home.showChangeTariff}
      showHomeBalance={home.showHomeBalance}
      showRegularTraffic={home.showRegularTraffic}
      showPremiumTraffic={home.showPremiumTraffic}
      showAutoRenew={home.showAutoRenew}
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
  {#if home.showHomeBalance && !(view === "compact" && shown)}
    <UserExtensionPoint target="user.home.balance">
      <HomeBalanceCard {balance} {openBalanceTopup} {t} />
    </UserExtensionPoint>
  {/if}

  <!-- A trial or welcome card already explains the inactive state and carries
       the primary action, so the inactive card would only repeat it. -->
  {#if shown}
    <!-- The compact view of a theme stands at both points: of the summary, whose place it
         takes, and of the subscription, where a plugin of any other view stands. -->
    <UserExtensionPoint
      target={view === "compact" ? "user.home.summary" : "user.home.subscription"}
      standsFor={view === "compact" ? "user.home.subscription" : ""}
    >
      {#if view}
        <Card
          class="status-card home-sub-card{joined ? ' is-joined' : ''}"
          data-part="home.subscription"
          style={isolatedSurface}
        >
          <ThemeEffectSurface name="home.card.surface" />
          <HomeSubscriptionView
            {view}
            {home}
            {care}
            {balance}
            {currentTariffName}
            {devicesData}
            {beside}
            {tariffOrder}
            {language}
            {joined}
            {openBalanceTopup}
            action={viewAction}
            renew={viewRenew}
          />
        </Card>
      {:else if subscription.active}
        <Card class={home.statusCardClass} data-part="home.subscription" style={isolatedSurface}>
          <ThemeEffectSurface name="home.card.surface" />
          <div class="sub-status">
            <CheckCircle2 class="sub-status-icon" size={23} />
            <div class="sub-status-main">
              <h2>
                {trafficMode ? t("wa_home_access_active") : t("wa_home_subscription_active")}
                {#if home.showSubscriptionPeriod}
                  <span class="meta-separator" aria-hidden="true"></span>
                  {home.subscriptionTermDisplayText}
                {/if}
              </h2>
              {#if home.showTariffName || home.showSubscriptionEnd}
                <div
                  class={[
                    "sub-status-details",
                    {
                      "sub-status-details-with-tariff":
                        home.showTariffName && home.showSubscriptionEnd,
                    },
                  ]}
                >
                  {#if home.showTariffName}
                    <p class="current-tariff-line">
                      {t("wa_current_tariff", { tariff: currentTariffName })}
                    </p>
                  {/if}
                  {#if home.showSubscriptionEnd}
                    <p class="subscription-end-line">
                      {home.subscriptionEndDisplayText
                        ? t("wa_until_date", { date: home.subscriptionEndDisplayText })
                        : subscription.remaining_text}
                    </p>
                  {/if}
                </div>
              {/if}
            </div>
            {#if home.showChangeTariff}
              {@render tariffAction()}
            {/if}
          </div>
          {#if termLeft !== null}
            <div
              class="co-term-bar is-left"
              aria-hidden="true"
              style:--tc-accent={tariffAccent}
              style:--co-term-now={termBarShare({ share: termLeft }).toFixed(4)}
            ></div>
          {/if}
          {#if home.showAutoRenew}
            {@render autoRenewRow()}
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
