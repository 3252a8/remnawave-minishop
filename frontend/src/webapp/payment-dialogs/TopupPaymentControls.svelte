<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import { CalendarDays, LockKeyhole } from "$components/ui/icons.js";
  import { PaymentMethodPicker } from "$components/patterns/webapp/index.js";
  import type { PartnerBalancePaymentOptions } from "$lib/webapp/billingActions.js";
  import type { ApiClient, BalanceResponse } from "$lib/webapp/publicApi.js";
  import {
    SUBSCRIPTION_DAYS_METHOD,
    subscriptionDaysQuote,
    subscriptionDaysQuoteUsable,
  } from "$lib/webapp/subscriptionDays.js";
  import { methodSelectable } from "$lib/webapp/tariffs.js";
  import type { PaymentMethodView, PlanView, Translate } from "$lib/webapp/types.js";
  import { checkoutHaptics } from "$lib/checkout/haptics.js";
  import CheckoutPromoRow from "../CheckoutPromoRow.svelte";
  import { checkoutFrame } from "../checkout/checkoutFrame.js";
  import { checkoutWindows } from "../checkout/checkoutTemplate.svelte.js";
  import { withoutRepeats } from "../checkout/uniqueKeys.js";
  import CheckoutPaymentFallback from "./CheckoutPaymentFallback.svelte";
  import PartnerBalanceDiscount from "./PartnerBalanceDiscount.svelte";
  import SubscriptionDaysQuote from "./SubscriptionDaysQuote.svelte";

  type PromoControls = {
    visible: boolean;
    input: string;
    code: string;
    isError: boolean;
    status: string;
    apply: () => unknown;
    clear: () => unknown;
    change: (value: string) => unknown;
  };

  let {
    api,
    open,
    plan,
    methods,
    selectedMethod = $bindable(""),
    t,
    currentLang = "ru",
    devices = false,
    busy = false,
    displayMode = "dropdown",
    createPayment,
    failedMethods = [],
    onProviderUnavailable,
    priceLabel = "",
    priceParts = null,
    promoPrice = null,
    quotedPrice = "",
    animated = true,
    promo,
    partnerAmount = 0,
    partnerCurrency = "",
    partnerEligible = false,
    partnerMinimum = 0,
    prefetchedBalance,
    balancePreloadPending = false,
    balanceSource = $bindable<"user" | "partner" | null>(null),
    partnerDiscount = $bindable(0),
    daysSelected = $bindable(false),
    part = "all",
    view = "",
    methodsLabel = "",
  }: {
    api: ApiClient["api"];
    open: boolean;
    plan: PlanView | null;
    methods: PaymentMethodView[];
    selectedMethod?: string;
    t: Translate;
    currentLang?: string;
    devices?: boolean;
    busy?: boolean;
    displayMode?: string;
    createPayment: (options?: PartnerBalancePaymentOptions) => unknown;
    failedMethods?: string[];
    onProviderUnavailable?: (method: string) => void;
    priceLabel?: string;
    priceParts?: { base: string; discounted: string } | null;
    /** The package before and after a promo code, for the total of a wide window. */
    promoPrice?: { base: PlanView; discounted: PlanView } | null;
    /** The server's own price with a code, where no percentage explains it. */
    quotedPrice?: string;
    /** The total rolls to a new price. */
    animated?: boolean;
    promo: PromoControls;
    partnerAmount?: number;
    partnerCurrency?: string;
    partnerEligible?: boolean;
    partnerMinimum?: number;
    prefetchedBalance?: BalanceResponse | null;
    balancePreloadPending?: boolean;
    balanceSource?: "user" | "partner" | null;
    partnerDiscount?: number;
    daysSelected?: boolean;
    /** `all` is the classic window; a checkout template asks for one part per block. */
    part?: "all" | "methods" | "promo" | "balance" | "summary";
    /** The template's view of that block. */
    view?: string;
    /** The template's caption of the methods, instead of the built-in one. */
    methodsLabel?: string;
  } = $props();

  const windows = $derived(checkoutWindows());
  const method = $derived(daysSelected ? SUBSCRIPTION_DAYS_METHOD : selectedMethod);
  const quote = $derived(subscriptionDaysQuote(plan));
  const quoteUsable = $derived(subscriptionDaysQuoteUsable(quote));
  const canPay = $derived(
    Boolean(plan) && !busy && (daysSelected ? quoteUsable : methodSelectable(methods, method))
  );
  // A method is chosen by its id, so a copy of one offers nothing new.
  const shownMethods = $derived(withoutRepeats(methods, (item) => item.id));
  // A wide window has a line for the total, so its button only names the action.
  // Days are no price: the button then keeps saying how many are taken.
  const frame = checkoutFrame();
  const total = $derived(frame.wide && part === "summary" && Boolean(plan) && !daysSelected);
  const inputId = $derived(`webapp-${devices ? "device-topup" : "topup"}-checkout-code`);

  $effect(() => {
    if (!open || !quote) daysSelected = false;
    else if (
      quoteUsable &&
      !methods.some((item) => item.id !== SUBSCRIPTION_DAYS_METHOD && !item.disabled)
    )
      daysSelected = true;
  });

  // Inside a templated window: a tick for another method, a tap on paying.
  const haptics = checkoutHaptics();

  function selectMethod(value: string): void {
    if (value !== method) haptics.selection();
    daysSelected = value === SUBSCRIPTION_DAYS_METHOD;
    if (!daysSelected) selectedMethod = value;
  }

  function submit(): void {
    if (!canPay) return;
    haptics.impact();
    void createPayment({
      paymentMethod: method,
      balanceSource: daysSelected ? null : balanceSource,
      onProviderUnavailable,
    });
  }
</script>

{#if part === "all"}
  <PaymentMethodPicker
    {methods}
    selectedMethod={method}
    mode={displayMode}
    disabled={busy}
    {t}
    onSelect={selectMethod}
  />
  {#if quote && (daysSelected || !quoteUsable)}
    <SubscriptionDaysQuote {quote} {devices} {currentLang} {t} />
  {/if}
  {#if !daysSelected}
    <CheckoutPaymentFallback
      {methods}
      {failedMethods}
      {selectedMethod}
      disabled={busy}
      onSelect={selectMethod}
      {t}
    />
    {#if promo.visible}
      <CheckoutPromoRow
        {inputId}
        inputName={inputId}
        value={promo.input}
        appliedCode={promo.code}
        isError={promo.isError}
        status={promo.status}
        onApply={promo.apply}
        onClear={promo.clear}
        onValueChange={promo.change}
        {t}
      />
    {/if}
    <PartnerBalanceDiscount
      {api}
      {open}
      amount={partnerAmount}
      currency={partnerCurrency}
      eligible={partnerEligible}
      minimumExternalAmount={partnerMinimum}
      {prefetchedBalance}
      balancePreloadComplete={!balancePreloadPending}
      {balancePreloadPending}
      bind:source={balanceSource}
      bind:discount={partnerDiscount}
      {t}
    />
  {/if}
  <Button class="wide bottom-action payment-submit-button" onclick={submit} disabled={!canPay}>
    {#if daysSelected}
      {t("wa_subscription_days_submit", { days: quote?.days_to_charge ?? "—" })}
      <CalendarDays size={17} />
    {:else}
      {t(devices ? "wa_pay" : "wa_buy_traffic")}
      {#if priceParts}
        <span class="promo-price-pair"><s>{priceParts.base}</s><b>{priceParts.discounted}</b></span>
      {:else}
        {priceLabel}
      {/if}
      <LockKeyhole size={17} />
    {/if}
  </Button>
{:else if part === "methods"}
  {#if windows && ["list", "row", "tiles", "strip"].includes(view)}
    <windows.CheckoutMethodChoice
      methods={shownMethods}
      selectedMethod={method}
      {view}
      label={methodsLabel}
      disabled={busy}
      {t}
      onSelect={selectMethod}
    />
  {:else}
    <PaymentMethodPicker
      methods={shownMethods}
      selectedMethod={method}
      mode={view === "grid" ? "buttons" : view === "select" ? "dropdown" : displayMode}
      label={methodsLabel}
      disabled={busy}
      {t}
      onSelect={selectMethod}
    />
  {/if}
  {#if quote && (daysSelected || !quoteUsable)}
    <SubscriptionDaysQuote {quote} {devices} {currentLang} {t} />
  {/if}
  {#if !daysSelected}
    <CheckoutPaymentFallback
      {methods}
      {failedMethods}
      {selectedMethod}
      disabled={busy}
      onSelect={selectMethod}
      {t}
    />
  {/if}
{:else if part === "promo"}
  {#if windows && !daysSelected && promo.visible && view === "row"}
    <windows.CheckoutPromoDisclosure
      value={promo.input}
      appliedCode={promo.code}
      isError={promo.isError}
      status={promo.status}
      onApply={promo.apply}
      onClear={promo.clear}
      onValueChange={promo.change}
      {t}
    />
  {:else if !daysSelected && promo.visible && view !== "hidden"}
    <CheckoutPromoRow
      {inputId}
      inputName={inputId}
      value={promo.input}
      appliedCode={promo.code}
      isError={promo.isError}
      status={promo.status}
      onApply={promo.apply}
      onClear={promo.clear}
      onValueChange={promo.change}
      {t}
    />
  {/if}
{:else if part === "balance"}
  {#if !daysSelected}
    <PartnerBalanceDiscount
      {api}
      {open}
      amount={partnerAmount}
      currency={partnerCurrency}
      eligible={partnerEligible}
      minimumExternalAmount={partnerMinimum}
      {prefetchedBalance}
      balancePreloadComplete={!balancePreloadPending}
      {balancePreloadPending}
      toggle={view === "switch" ? "switch" : "checkbox"}
      bind:source={balanceSource}
      bind:discount={partnerDiscount}
      {t}
    />
  {/if}
{:else}
  {@render payButton()}
{/if}

{#snippet payButton()}
  {const icon = $derived(view !== "bar" && !frame.wide)}
  {#if windows && total}
    <windows.CheckoutTotal
      partnerPrice={priceParts}
      {promoPrice}
      {plan}
      priceText={quotedPrice}
      method={windows.priceMethod(plan, selectedMethod)}
      {animated}
      {t}
    />
  {/if}
  <Button class="wide bottom-action payment-submit-button" onclick={submit} disabled={!canPay}>
    {#if daysSelected}
      {t("wa_subscription_days_submit", { days: quote?.days_to_charge ?? "—" })}
      {#if icon}<CalendarDays size={17} />{/if}
    {:else}
      {t("wa_pay")}
      {#if total}
        <!-- The line above says the price. -->
      {:else if priceParts}
        <span class="promo-price-pair"><s>{priceParts.base}</s><b>{priceParts.discounted}</b></span>
      {:else if frame.priceApart}
        <span class="co-pay-price">{priceLabel}</span>
      {:else}
        {priceLabel}
      {/if}
      {#if icon}<LockKeyhole size={17} />{/if}
    {/if}
  </Button>
{/snippet}
