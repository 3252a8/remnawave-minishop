<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Input from "$components/ui/input.svelte";
  import {
    AnimatedPrice,
    EmptyCard,
    PaymentMethodPicker,
  } from "$components/patterns/webapp/index.js";
  import CheckoutPromoRow from "../CheckoutPromoRow.svelte";
  import PartnerBalanceDiscount from "./PartnerBalanceDiscount.svelte";
  import CheckoutPaymentFallback from "./CheckoutPaymentFallback.svelte";
  import type { ApiClient, BalanceResponse } from "$lib/webapp/publicApi.js";
  import type { PaymentMethodView, PlanView, StringAction, Translate } from "$lib/webapp/types.js";

  type LabelPricePair = { base: string; discounted: string };
  type PlanPricePair = { base: PlanView; discounted: PlanView };

  let {
    api,
    paymentModalOpen = false,
    partnerAmount = 0,
    partnerCurrency = "",
    partnerEligible = false,
    partnerMinimum = 0,
    prefetchedBalance,
    balancePreloadComplete = false,
    balanceRecurringEligible = false,
    balanceAutoRenew = $bindable(true),
    balanceSource = $bindable<"user" | "partner" | null>(null),
    partnerBalanceDiscount = $bindable(0),
    hasMethods = false,
    balanceFullyCovers = false,
    paymentMethods = [],
    selectedMethod = "",
    failedPaymentMethods = [],
    unavailableFallbackMethods = [],
    effectiveMethod = "",
    payerEmail = $bindable(""),
    payerPhone = $bindable(""),
    paymentMethodsDisplayMode = "dropdown",
    selectPaymentMethod = () => {},
    checkoutQuoteError = "",
    showCheckoutPromo = false,
    checkoutPromoInput = "",
    checkoutPromoAppliedCode = "",
    checkoutPromoIsError = false,
    checkoutPromoStatus = "",
    applyCheckoutPromo = () => {},
    clearCheckoutPromo = () => {},
    setCheckoutPromoInput = () => {},
    payDisabled = false,
    verifyCheckoutEmail,
    createPayment = () => {},
    scheduleBalanceRenewal,
    scheduleBalanceRenewalDisabled = false,
    partnerPrice = null,
    promoPrice = null,
    selectedPlan = null,
    quotedPlan = null,
    providerManagesPrice = false,
    fallbackPrice = "",
    animated = true,
    replacePriceAnimations = false,
    priceUpdateIntervalMs = 0,
    t = (key) => key,
  }: {
    api: ApiClient["api"];
    paymentModalOpen?: boolean;
    partnerAmount?: number;
    partnerCurrency?: string;
    partnerEligible?: boolean;
    partnerMinimum?: number;
    prefetchedBalance?: BalanceResponse | null;
    balancePreloadComplete?: boolean;
    balanceRecurringEligible?: boolean;
    balanceAutoRenew?: boolean;
    balanceSource?: "user" | "partner" | null;
    partnerBalanceDiscount?: number;
    hasMethods?: boolean;
    balanceFullyCovers?: boolean;
    paymentMethods?: PaymentMethodView[];
    selectedMethod?: string;
    failedPaymentMethods?: string[];
    unavailableFallbackMethods?: string[];
    effectiveMethod?: string;
    payerEmail?: string;
    payerPhone?: string;
    paymentMethodsDisplayMode?: "dropdown" | "buttons" | string;
    selectPaymentMethod?: (methodId: string) => void;
    checkoutQuoteError?: string;
    showCheckoutPromo?: boolean;
    checkoutPromoInput?: string;
    checkoutPromoAppliedCode?: string;
    checkoutPromoIsError?: boolean;
    checkoutPromoStatus?: string;
    applyCheckoutPromo?: () => unknown;
    clearCheckoutPromo?: () => unknown;
    setCheckoutPromoInput?: StringAction;
    payDisabled?: boolean;
    verifyCheckoutEmail?: () => void;
    createPayment?: () => unknown;
    scheduleBalanceRenewal?: () => unknown;
    scheduleBalanceRenewalDisabled?: boolean;
    partnerPrice?: LabelPricePair | null;
    promoPrice?: PlanPricePair | null;
    selectedPlan?: PlanView | null;
    quotedPlan?: PlanView | null;
    providerManagesPrice?: boolean;
    fallbackPrice?: string;
    animated?: boolean;
    replacePriceAnimations?: boolean;
    priceUpdateIntervalMs?: number;
    t?: Translate;
  } = $props();
  const paymentMethod = $derived(effectiveMethod || selectedMethod);
</script>

<div class="payment-divider" aria-hidden="true"></div>
{#if !balanceFullyCovers}
  <CheckoutPaymentFallback
    methods={paymentMethods}
    failedMethods={failedPaymentMethods}
    {selectedMethod}
    unavailableMethods={unavailableFallbackMethods}
    disabled={payDisabled}
    onSelect={selectPaymentMethod}
    {t}
  />
{/if}
{#if hasMethods}
  <PaymentMethodPicker
    methods={paymentMethods}
    {selectedMethod}
    mode={paymentMethodsDisplayMode}
    disabled={balanceFullyCovers}
    {t}
    onSelect={selectPaymentMethod}
  />
{:else}
  <EmptyCard>{t("wa_payment_methods_not_configured")}</EmptyCard>
{/if}
{#if String(paymentMethod || "").toLowerCase() === "wata_subscription"}
  <div class="wata-subscription-contacts">
    <p>{t("wa_wata_subscription_contacts_hint")}</p>
    <label>
      <span>{t("wa_wata_subscription_email")}</span>
      <Input
        bind:value={payerEmail}
        type="email"
        autocomplete="email"
        placeholder={t("wa_email_placeholder")}
        required
      />
    </label>
    <label>
      <span>{t("wa_wata_subscription_phone")}</span>
      <Input
        bind:value={payerPhone}
        type="tel"
        autocomplete="tel"
        inputmode="tel"
        placeholder="+79991234567"
        required
      />
    </label>
  </div>
{/if}
{#if checkoutQuoteError}
  <small class="checkout-quote-error">
    {checkoutQuoteError}
  </small>
{/if}
{#if showCheckoutPromo}
  <CheckoutPromoRow
    value={checkoutPromoInput}
    appliedCode={checkoutPromoAppliedCode}
    isError={checkoutPromoIsError}
    status={checkoutPromoStatus}
    onApply={applyCheckoutPromo}
    onClear={clearCheckoutPromo}
    onValueChange={setCheckoutPromoInput}
    {t}
  />
  {#if checkoutPromoIsError && checkoutPromoStatus}
    <small class="checkout-quote-error" role="alert">{checkoutPromoStatus}</small>
  {/if}
{/if}
<PartnerBalanceDiscount
  {api}
  open={paymentModalOpen}
  amount={partnerAmount}
  currency={partnerCurrency}
  eligible={partnerEligible}
  minimumExternalAmount={partnerMinimum}
  {prefetchedBalance}
  {balancePreloadComplete}
  recurringEligible={balanceRecurringEligible}
  bind:autoRenew={balanceAutoRenew}
  bind:source={balanceSource}
  bind:discount={partnerBalanceDiscount}
  {t}
/>
{#if scheduleBalanceRenewal}
  <small>{t("wa_balance_renewal_scheduled_hint")}</small>
  <Button
    variant="outline"
    class="wide"
    onclick={verifyCheckoutEmail || scheduleBalanceRenewal}
    disabled={scheduleBalanceRenewalDisabled}
  >
    {t("wa_balance_schedule_renewal")}
  </Button>
{/if}
<Button
  class="wide bottom-action payment-submit-button"
  onclick={verifyCheckoutEmail || createPayment}
  disabled={payDisabled}
>
  {t("wa_pay")}
  {#if !verifyCheckoutEmail && partnerPrice}
    <span class="promo-price-pair">
      <s>{partnerPrice.base}</s>
      <b>{partnerPrice.discounted}</b>
    </span>
  {:else if !verifyCheckoutEmail && selectedPlan && !providerManagesPrice}
    {#if promoPrice}
      <span class="promo-price-pair">
        <s
          ><AnimatedPrice
            plan={promoPrice.base}
            method={paymentMethod}
            {animated}
            replaceAnimations={replacePriceAnimations}
            updateIntervalMs={priceUpdateIntervalMs}
          /></s
        >
        <b
          ><AnimatedPrice
            plan={promoPrice.discounted}
            method={paymentMethod}
            {animated}
            replaceAnimations={replacePriceAnimations}
            updateIntervalMs={priceUpdateIntervalMs}
          /></b
        >
      </span>
    {:else}
      <AnimatedPrice
        plan={quotedPlan}
        method={paymentMethod}
        {animated}
        replaceAnimations={replacePriceAnimations}
        updateIntervalMs={priceUpdateIntervalMs}
      />
    {/if}
  {:else if !verifyCheckoutEmail}
    {selectedPlan ? fallbackPrice : ""}
  {/if}
</Button>

<style>
  .wata-subscription-contacts {
    display: grid;
    gap: 10px;
  }

  .wata-subscription-contacts p {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.4;
  }

  .wata-subscription-contacts label {
    display: grid;
    gap: 6px;
  }

  .wata-subscription-contacts label > span {
    font-size: 13px;
    font-weight: 700;
  }
</style>
