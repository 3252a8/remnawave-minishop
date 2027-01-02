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
  import { checkoutHaptics } from "$lib/appearance/haptics.js";
  import { checkoutFrame } from "../parts/checkoutFrame.js";
  import { withoutRepeats } from "../checkout/uniqueKeys.js";
  import { checkoutWindows } from "../checkout/checkoutTemplate.svelte.js";

  type LabelPricePair = { base: string; discounted: string };
  type PlanPricePair = { base: PlanView; discounted: PlanView };
  /** `all` is the classic window; a checkout template asks for one part per block. */
  type PaymentPart = "all" | "methods" | "promo" | "balance" | "summary";
  type PayAction = "pay" | "renew" | "gift";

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
    offeredMethods = [],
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
    payWaits = false,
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
    part = "all",
    methodsView = "",
    methodsLabel = "",
    promoView = "field",
    balanceView = "checkbox",
    action = "pay",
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
    /** Every method of the window: a promo code or a balance leaves some out of `paymentMethods`. */
    offeredMethods?: PaymentMethodView[];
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
    /** The price is being confirmed: nothing is paid yet, but the button does not go out and on again. */
    payWaits?: boolean;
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
    part?: PaymentPart;
    methodsView?: string;
    /** The template's caption of the methods, instead of the built-in one. */
    methodsLabel?: string;
    promoView?: string;
    balanceView?: string;
    /** What the button of a template says it does: pay, renew or give. */
    action?: PayAction;
    t?: Translate;
  } = $props();
  const windows = $derived(checkoutWindows());
  const paymentMethod = $derived(effectiveMethod || selectedMethod);
  // The currency the price is written in; the classic window keeps the method's.
  // The plan decides it, not its quote: a promo code can take all the money off.
  const shownMethod = $derived(
    part === "all" || !windows ? paymentMethod : windows.priceMethod(selectedPlan, paymentMethod)
  );
  // Inside a templated window: a tick for another method, a tap on paying.
  const haptics = checkoutHaptics();
  function selectMethod(methodId: string) {
    if (methodId !== selectedMethod) haptics.selection();
    selectPaymentMethod(methodId);
  }
  function pay() {
    if (payWaits) return;
    haptics.impact();
    return (verifyCheckoutEmail || createPayment)();
  }
  function scheduleRenewal() {
    haptics.impact();
    return (verifyCheckoutEmail || scheduleBalanceRenewal)?.();
  }
  const all = $derived(part === "all");
  // A wide window has a line for the total, so its button only names the action.
  const frame = checkoutFrame();
  const totalLine = $derived(frame.wide && !all && Boolean(selectedPlan));
  const priceOnButton = $derived(!verifyCheckoutEmail && !totalLine);
  const PAY_LABELS: Record<PayAction, { alone: string; priced: string }> = {
    pay: { alone: "wa_pay", priced: "wa_pay" },
    renew: { alone: "wa_co_renew", priced: "wa_co_renew_for" },
    gift: { alone: "wa_co_give", priced: "wa_co_give_for" },
  };
  // The classic window keeps its one word for everything.
  const payLabel = $derived(
    PAY_LABELS[all ? "pay" : action][
      priceOnButton &&
      !frame.priceApart &&
      (partnerPrice || (selectedPlan && !providerManagesPrice))
        ? "priced"
        : "alone"
    ]
  );
  const pickerMode = $derived(
    methodsView === "grid"
      ? "buttons"
      : methodsView === "select"
        ? "dropdown"
        : paymentMethodsDisplayMode
  );
</script>

{#if all}<div class="payment-divider" aria-hidden="true"></div>{/if}
{#if (all || part === "methods") && !balanceFullyCovers}
  <CheckoutPaymentFallback
    methods={paymentMethods}
    failedMethods={failedPaymentMethods}
    {selectedMethod}
    unavailableMethods={unavailableFallbackMethods}
    disabled={payDisabled || payWaits}
    onSelect={selectMethod}
    {t}
  />
{/if}
{#if windows && part === "summary" && totalLine}
  <windows.CheckoutTotal
    {partnerPrice}
    {promoPrice}
    plan={quotedPlan}
    fixedText={providerManagesPrice ? fallbackPrice : ""}
    method={shownMethod}
    {animated}
    updateIntervalMs={priceUpdateIntervalMs}
    {t}
  />
{:else if !all && part !== "methods"}
  <!-- Another part of the window. -->
{:else if windows && hasMethods && ["list", "row", "tiles", "strip"].includes(methodsView)}
  <windows.CheckoutMethodChoice
    methods={paymentMethods}
    offered={offeredMethods}
    {selectedMethod}
    view={methodsView}
    label={methodsLabel}
    disabled={balanceFullyCovers}
    unused={balanceFullyCovers}
    {t}
    onSelect={selectMethod}
  />
{:else if hasMethods}
  <PaymentMethodPicker
    methods={all ? paymentMethods : withoutRepeats(paymentMethods, (method) => method.id)}
    selectedMethod={methodsView === "grid" && balanceFullyCovers ? "" : selectedMethod}
    mode={pickerMode}
    label={methodsLabel}
    disabled={balanceFullyCovers}
    {t}
    onSelect={selectMethod}
  />
{:else if !balanceFullyCovers}
  <EmptyCard>{t("wa_payment_methods_not_configured")}</EmptyCard>
{/if}
{#if (all || part === "methods") && String(paymentMethod || "").toLowerCase() === "wata_subscription"}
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
{#if (all || part === "summary") && checkoutQuoteError}
  <small class="checkout-quote-error">
    {checkoutQuoteError}
  </small>
{/if}
{#if windows && (all || part === "promo") && showCheckoutPromo && promoView === "row"}
  <windows.CheckoutPromoDisclosure
    value={checkoutPromoInput}
    appliedCode={checkoutPromoAppliedCode}
    isError={checkoutPromoIsError}
    status={checkoutPromoStatus}
    onApply={applyCheckoutPromo}
    onClear={clearCheckoutPromo}
    onValueChange={setCheckoutPromoInput}
    {t}
  />
{:else if (all || part === "promo") && showCheckoutPromo && promoView !== "hidden"}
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
{#if all || part === "balance"}<PartnerBalanceDiscount
    {api}
    toggle={balanceView === "switch" ? "switch" : "checkbox"}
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
  />{/if}
{#if (all || part === "summary") && scheduleBalanceRenewal}
  <small>{t("wa_balance_renewal_scheduled_hint")}</small>
  <Button
    variant="outline"
    class="wide"
    onclick={scheduleRenewal}
    disabled={scheduleBalanceRenewalDisabled}
  >
    {t("wa_balance_schedule_renewal")}
  </Button>
{/if}
{#if all || part === "summary"}<Button
    class="wide bottom-action payment-submit-button"
    onclick={pay}
    disabled={payDisabled}
    aria-disabled={(payWaits && !all) || undefined}
  >
    {t(payLabel)}
    {#if priceOnButton && partnerPrice}
      <span class="promo-price-pair">
        <s>{partnerPrice.base}</s>
        <b>{partnerPrice.discounted}</b>
      </span>
    {:else if priceOnButton && selectedPlan && !providerManagesPrice}
      {#if promoPrice}
        <span class="promo-price-pair">
          <s
            ><AnimatedPrice
              plan={promoPrice.base}
              method={shownMethod}
              {animated}
              replaceAnimations={replacePriceAnimations}
              updateIntervalMs={priceUpdateIntervalMs}
            /></s
          >
          <b
            ><AnimatedPrice
              plan={promoPrice.discounted}
              method={shownMethod}
              {animated}
              replaceAnimations={replacePriceAnimations}
              updateIntervalMs={priceUpdateIntervalMs}
            /></b
          >
        </span>
      {:else}
        <AnimatedPrice
          plan={quotedPlan}
          method={shownMethod}
          {animated}
          replaceAnimations={replacePriceAnimations}
          updateIntervalMs={priceUpdateIntervalMs}
        />
      {/if}
    {:else if priceOnButton}
      {selectedPlan ? fallbackPrice : ""}
    {/if}
  </Button>{/if}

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
