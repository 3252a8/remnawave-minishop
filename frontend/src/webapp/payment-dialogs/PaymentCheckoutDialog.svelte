<script lang="ts">
  import { renewsListedTariff } from "$lib/webapp/subscriptionSources.js";
  import { untrack } from "svelte";
  import {
    balanceRecurringEligible,
    balanceSourceSupportsRenewal,
  } from "$lib/webapp/balanceUiPolicy.js";
  import { createCheckoutPaymentFallback } from "$lib/webapp/checkoutPaymentFallback.svelte.js";
  import CheckoutHeader from "./CheckoutHeader.svelte";
  import {
    activeCheckoutLayout,
    checkoutWindows,
    createCheckoutOpening,
    type CheckoutWindows,
  } from "../checkout/checkoutTemplate.svelte.js";
  import type { ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";
  import {
    addonsChargedFromStart,
    addonsDifferFromStart,
    initialAddonSelection,
    limitFactsWithSelection,
    methodRefusesAddons,
    offersAddonChoice,
    planWithAddons,
  } from "./checkoutAddonPolicy.js";
  import HwidRenewalOption from "./HwidRenewalOption.svelte";
  import {
    addonPresetValue,
    checkoutAddonDefinitionsFor,
    checkoutDialogDescription,
    checkoutDialogTitle,
    showCheckoutPurchaseDescription,
    checkoutPaymentPart as paymentPart,
    showCompactCheckoutHeader,
  } from "./checkoutDialogText.js";
  import { createCheckoutQuote, type CheckoutQuoteBody } from "./checkoutQuote.svelte.js";
  import {
    hwidRenewalAvailable,
    hwidRenewalOptionFor,
    hwidRenewalUnavailableNote,
    planWithHwidRenewal,
  } from "./hwidRenewalOption.js";
  import { checkoutUnitPrice } from "$lib/webapp/checkoutUnitPrice.js";
  import { ArrowLeft, ArrowRight } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { CheckoutAddonSliders, EmptyCard } from "$components/patterns/webapp/index.js";
  import CheckoutPeriodOptions, {
    type CheckoutPeriodOption,
    type CheckoutRenewalOption,
  } from "./CheckoutPeriodOptions.svelte";
  import CheckoutPaymentControls from "./CheckoutPaymentControls.svelte";
  import CheckoutTariffPicker from "./CheckoutTariffPicker.svelte";
  import PendingPaymentCard from "./PendingPaymentCard.svelte";
  import TrialPaymentSummary from "./TrialPaymentSummary.svelte";
  import type {
    CheckoutPaymentOptions,
    PaymentCheckoutDialogProps,
  } from "./PaymentCheckoutDialog.types.js";
  import {
    checkoutPromoAffectsQuotedPlan,
    checkoutPromoBlockVisible,
    checkoutPromoMatchesPlan,
    checkoutPromoMatchesSubscriptionPeriod,
    checkoutPromoPaymentMethods,
    checkoutPromoSelectionMethods,
    discountedCheckoutPlan as discountedCheckoutPlanFn,
    normalizedCheckoutPromoDiscount,
    selectPaymentMethodWithPromoReset,
  } from "$lib/webapp/checkoutPromoPolicy.js";
  import {
    checkoutBalanceLookupPlan,
    createCheckoutBalancePreload,
  } from "$lib/webapp/checkoutBalancePreload.svelte.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import * as wataCheckout from "$lib/webapp/wataSubscriptionCheckout.js";
  import {
    planKey as planKeyFn,
    planDisplayTitle as planDisplayTitleFn,
    planSubtitle as planSubtitleFn,
    planUnitHint as planUnitHintFn,
    priceLabel as priceLabelFn,
    firstAvailableMethod,
    isTrialPaymentPlan,
    isSubscriptionPlan,
    methodSelectable,
    methodManagesPrice,
    methodMinimumAmount,
    methodsForPlan,
    tariffLimitFacts,
  } from "$lib/webapp/tariffs.js";
  import type {
    CheckoutAddonDefinition,
    CheckoutAddonKind,
    CheckoutAddonSelection,
    PlanView,
  } from "$lib/webapp/types.js";
  let {
    api,
    inline = false,
    gift = false,
    giftDelivery,
    verifyCheckoutEmail,
    createPayment = () => {},
    hasMultipleTariffs = false,
    methods = [],
    paymentMethodsDisplayMode = "dropdown",
    pendingPayment = null,
    payBusy = false,
    paymentModalOpen = $bindable(false),
    paymentStep = $bindable("tariff"),
    plans = [],
    selectedMethod = $bindable(""),
    selectedPlan = $bindable(null),
    selectedTariff = null,
    selectedTariffKey = $bindable(""),
    selectedTariffPlans = [],
    renewHwidDevices = $bindable(true),
    singleTariffMode = false,
    subscription = {},
    subscriptionPurchaseDescription = "",
    subscriptionPurchaseNotice = "",
    tariffCatalog = [],
    tariffMode = false,
    trafficMode = false,
    checkoutAddonValueAnimationEnabled = true,
    checkoutAddonEditorExpandedByDefault = false,
    closePaymentModal = () => {},
    checkoutPromoAppliedCode = "",
    checkoutPromoInput = "",
    checkoutPromoIsError = false,
    checkoutPromoPriceText = "",
    checkoutPromoEffectiveAmount = 0,
    checkoutPromoStatus = "",
    checkoutPromoDiscountPercent = 0,
    checkoutPromoAppliesTo = "all",
    checkoutPromoMinSubscriptionDays = null,
    checkoutPromoExactSubscriptionDays = null,
    checkoutPromoMinTrafficGb = null,
    checkoutAddonPreset = null,
    planRequested = false,
    currentLang = "ru",
    applyCheckoutPromo = () => {},
    backToTariffList = () => {},
    clearCheckoutPromo = () => {},
    continueWithSelectedTariff = () => {},
    resumePendingPayment = () => {},
    cancelPendingPayment = () => {},
    selectTariff = () => {},
    setCheckoutPromoInput = () => {},
    t = (key) => key,
    termUnitLabel = () => "",
  }: PaymentCheckoutDialogProps = $props();

  const paymentFallback = createCheckoutPaymentFallback(
    () => paymentModalOpen,
    () => `${planKeyFn(selectedPlan)}:${selectedTariffKey}`
  );

  const methodUsesStars = () =>
    String(calculationMethod || "")
      .toLowerCase()
      .includes("stars");
  function providerManagesPrice() {
    return methodManagesPrice(methods, selectedPlan, calculationMethod);
  }
  function tributeShopSubscriptionSelected(methodId = calculationMethod) {
    return (
      String(methodId || "").toLowerCase() === "tribute" &&
      !providerManagesPrice() &&
      isSubscriptionPlan(selectedPlan)
    );
  }
  function selectPaymentMethod(methodId: string) {
    selectPaymentMethodWithPromoReset(
      methodId,
      selectedPlan,
      (nextMethod) => (selectedMethod = nextMethod),
      clearCheckoutPromo
    );
  }
  let checkoutDeviceCount = $state(0);
  let balanceSource = $state<"user" | "partner" | null>(null);
  // No other way to pay for the plan: prices and codes are counted in the money of the balance.
  const onlyBalance = $derived(
    Boolean(selectedPlan) && !firstAvailableMethod(methodsForPlan(methods, selectedPlan))
  );
  const calculationMethod = $derived(balanceSource || onlyBalance ? "balance" : selectedMethod);
  let partnerBalanceDiscount = $state(0);
  let balanceAutoRenew = $state(true);
  let checkoutRegularLimitGb = $state<number | null>(null);
  let checkoutPremiumLimitGb = $state<number | null>(null);
  // The window opened with paid add-ons: a template shows them even without their block.
  let addonsCharged = $state(false);
  let checkoutPlanIdentity = $state("");
  const quote = createCheckoutQuote(
    () => api,
    () => t
  );
  let checkoutSliderInteracting = $state(false);
  const checkoutAddonSelection = $derived<CheckoutAddonSelection>({
    device_count: checkoutDeviceCount,
    regular_limit_gb: checkoutRegularLimitGb,
    premium_limit_gb: checkoutPremiumLimitGb,
  });
  function checkoutAddonDefinitions(
    plan: PlanView | null
  ): Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>> {
    return checkoutAddonDefinitionsFor(plan, methodUsesStars());
  }

  function planWithSelectedCheckoutAddons(plan: PlanView | null): PlanView | null {
    return planWithAddons(plan, checkoutAddonDefinitions(plan), checkoutAddonSelection);
  }

  function checkoutAddonsSelected(): boolean {
    return addonsDifferFromStart(checkoutAddonDefinitions(selectedPlan), checkoutAddonSelection);
  }

  function checkoutAddonsUnavailableForMethod(plan: PlanView | null): boolean {
    return !balanceFullyCovers && methodRefusesAddons(plan, selectedMethod);
  }

  function updateCheckoutAddon(kind: CheckoutAddonKind, value: number): void {
    quote.clear();
    if (kind === "devices") {
      checkoutDeviceCount = value;
      if (value > 0) renewHwidDevices = false;
    } else if (kind === "traffic") {
      checkoutRegularLimitGb = value;
    } else {
      checkoutPremiumLimitGb = value;
    }
  }

  function checkoutPresetValue(
    kind: CheckoutAddonKind,
    requested: number | null,
    fallback: number | null
  ): number | null {
    return addonPresetValue(checkoutAddonDefinitions(selectedPlan), kind, requested, fallback);
  }

  function handleCheckoutSliderInteraction(active: boolean): void {
    if (checkoutSliderInteracting === active) return;
    checkoutSliderInteracting = active;
    if (active) quote.pause();
  }

  function checkoutPaymentOptions(): CheckoutPaymentOptions {
    return {
      onProviderUnavailable: paymentFallback.onUnavailable(),
      balanceSource,
      balanceOnly: balanceFullyCovers,
      balanceAutoRenew: balanceAutoRenew && balanceFullyCovers && recurringBalanceSelected,
      checkoutAddons: checkoutAddonSelection,
      ...wataCheckout.wataSubscriptionContacts(effectivePaymentMethod, payerEmail, payerPhone),
    };
  }

  function checkoutQuotePlan(plan: PlanView | null): PlanView | null {
    const optimistic = planWithCheckoutSelection(plan);
    if (!optimistic || checkoutSliderInteracting || !quote.value || quote.error) {
      return optimistic;
    }
    return {
      ...optimistic,
      price: Number(quote.value.effective_amount ?? optimistic.price ?? 0),
      stars_price:
        quote.value.effective_stars == null
          ? optimistic.stars_price
          : Number(quote.value.effective_stars),
    };
  }

  function applyPromoWithCheckoutAddons(): unknown {
    return applyCheckoutPromo({
      checkoutAddons: checkoutAddonSelection,
      paymentMethod: calculationMethod,
    });
  }

  $effect(() => {
    const paymentMethod = calculationMethod;
    untrack(() => {
      void applyCheckoutPromo({ paymentMethod, updateContextOnly: true });
    });
  });
  function hwidRenewalAvailableForMethod(plan: PlanView | null) {
    if (providerManagesPrice() || tributeShopSubscriptionSelected()) return false;
    return hwidRenewalAvailable(plan, subscription, methodUsesStars());
  }
  function planWithSelectedHwidRenewal(plan: PlanView | null) {
    if (!plan || !renewHwidDevices || !hwidRenewalAvailableForMethod(plan)) return plan;
    return planWithHwidRenewal(plan);
  }
  function planWithCheckoutSelection(plan: PlanView | null): PlanView | null {
    return planWithSelectedHwidRenewal(planWithSelectedCheckoutAddons(plan));
  }
  function checkoutPaymentPriceLabel(plan: PlanView | null, method = calculationMethod) {
    if (providerManagesPrice()) return t("wa_price_managed_by_provider");
    const discountedPlan = checkoutPromoPlanParts(plan)?.discounted;
    if (discountedPlan) return priceLabelFn(discountedPlan, method);
    if (selectedCheckoutPromoCode && checkoutPromoPriceText) return checkoutPromoPriceText;
    return priceLabelFn(planWithCheckoutSelection(plan), method);
  }
  function checkoutPromoDiscount() {
    return normalizedCheckoutPromoDiscount(checkoutPromoAppliedCode, checkoutPromoDiscountPercent);
  }
  const selectedCheckoutPromoCode = $derived(
    checkoutPromoMatchesSubscriptionPeriod(
      selectedPlan,
      checkoutPromoMinSubscriptionDays,
      checkoutPromoExactSubscriptionDays
    )
      ? checkoutPromoAppliedCode
      : ""
  );
  function checkoutPromoAffectsPlan(plan: PlanView | null) {
    if (isTrialPaymentPlan(plan)) return false;
    return checkoutPromoAffectsQuotedPlan(
      checkoutPromoDiscount(),
      checkoutPromoMatchesPlan(
        plan,
        checkoutPromoAppliesTo,
        checkoutPromoMinSubscriptionDays,
        checkoutPromoMinTrafficGb,
        checkoutPromoExactSubscriptionDays
      ),
      true
    );
  }
  function discountedCheckoutPlan(plan: PlanView | null) {
    return discountedCheckoutPlanFn(plan, checkoutPromoDiscount());
  }
  function checkoutPromoPlanParts(plan: PlanView | null) {
    const checkoutPlan = planWithCheckoutSelection(plan);
    if (!checkoutPlan || !checkoutPromoAffectsPlan(plan)) return null;
    const discounted = discountedCheckoutPlan(checkoutPlan);
    if (!discounted) return null;
    return {
      base: checkoutPlan,
      discounted,
    };
  }
  const selectedPlanForPayment = $derived(planWithCheckoutSelection(selectedPlan));
  const selectedQuotedPlanForPayment = $derived(checkoutQuotePlan(selectedPlan));
  const paymentMethodAvailabilityPlan = $derived(
    checkoutPromoAffectsPlan(selectedPlan)
      ? discountedCheckoutPlan(selectedPlanForPayment)
      : selectedPlanForPayment
  );
  const balanceFullyCovers = $derived(
    balanceSource
      ? partnerBalanceDiscount > 0 && partnerBalanceDiscount >= checkoutAmount(selectedPlan)
      : // A code can leave nothing to pay, and then there is nothing to take from a balance.
        onlyBalance && Boolean(checkoutPromoAppliedCode) && checkoutAmount(selectedPlan) <= 0
  );
  const effectivePaymentMethod = $derived(balanceFullyCovers ? "balance" : selectedMethod);
  const availablePaymentMethods = $derived(
    methodsForPlan(
      methods,
      paymentMethodAvailabilityPlan,
      balanceFullyCovers ? null : balanceSource
    )
  );
  const promoPaymentMethods = $derived(
    checkoutPromoPaymentMethods(availablePaymentMethods, paymentMethodAvailabilityPlan)
  );
  const promoMethodAvailable = $derived(Boolean(firstAvailableMethod(promoPaymentMethods)));
  const paymentMethods = $derived(
    !balanceFullyCovers && (checkoutPromoInput.trim() || checkoutPromoAppliedCode)
      ? checkoutPromoSelectionMethods(
          availablePaymentMethods,
          paymentMethodAvailabilityPlan,
          selectedMethod,
          checkoutPromoAppliedCode
        )
      : availablePaymentMethods
  );
  const paymentMethodSelected = $derived(
    balanceFullyCovers || methodSelectable(paymentMethods, selectedMethod)
  );

  $effect(() => {
    const definitions = checkoutAddonDefinitions(selectedPlan);
    const supported = (kind: CheckoutAddonKind, value: number | null) =>
      value === null ||
      Boolean(
        definitions[kind]?.options.some(
          (option) =>
            Math.abs(
              Number(kind === "devices" ? option.extra_units || 0 : option.total_units || 0) -
                Number(value)
            ) < 1e-9
        )
      );
    if (!supported("devices", checkoutDeviceCount) && checkoutDeviceCount !== 0) {
      checkoutDeviceCount = 0;
    }
    if (!supported("traffic", checkoutRegularLimitGb)) {
      const defaultRegularLimitGb = Number(definitions.traffic?.base_units || 0) || null;
      if (checkoutRegularLimitGb !== defaultRegularLimitGb)
        checkoutRegularLimitGb = defaultRegularLimitGb;
    }
    if (!supported("premium_traffic", checkoutPremiumLimitGb)) {
      const defaultPremiumLimitGb = Number(definitions.premium_traffic?.base_units || 0) || null;
      if (checkoutPremiumLimitGb !== defaultPremiumLimitGb) {
        checkoutPremiumLimitGb = defaultPremiumLimitGb;
      }
    }
    if (checkoutDeviceCount > 0 && renewHwidDevices) renewHwidDevices = false;
  });

  $effect(() => {
    if (!paymentModalOpen || paymentStep !== "checkout" || !selectedPlan) return;
    if (balanceFullyCovers) return;
    const firstMethod = firstAvailableMethod(paymentMethods);
    if (firstMethod && !methodSelectable(paymentMethods, selectedMethod)) {
      selectedMethod = firstMethod;
    }
  });
  $effect(() => {
    if (!paymentModalOpen || paymentStep !== "checkout" || !selectedPlan || !calculationMethod) {
      quote.reset();
      return;
    }
    if (isTrialPaymentPlan(selectedPlan)) {
      quote.reset();
      return;
    }
    if (checkoutSliderInteracting) {
      quote.idle();
      return;
    }
    return quote.request({
      gift,
      duration_days: selectedPlan.duration_days,
      months: selectedPlan.duration_days ? undefined : selectedPlan.months,
      traffic_gb: selectedPlan.traffic_gb,
      device_count: selectedPlan.device_count,
      tariff_key: selectedPlan.tariff_key,
      sale_mode: selectedPlan.sale_mode,
      method: calculationMethod,
      renew_hwid_devices:
        renewHwidDevices &&
        Boolean(selectedPlan?.hwid_renewal?.available) &&
        checkoutDeviceCount <= 0,
      checkout_addons: checkoutAddonSelection,
      promo_code: selectedCheckoutPromoCode || undefined,
    } as CheckoutQuoteBody);
  });
  $effect(() => {
    const identity = [
      planKeyFn(selectedPlan),
      selectedTariffKey || "legacy",
      checkoutAddonPreset?.deviceTotal ?? "",
      checkoutAddonPreset?.regularLimitGb ?? "",
      checkoutAddonPreset?.premiumLimitGb ?? "",
    ].join(":");
    if (identity !== checkoutPlanIdentity) {
      checkoutPlanIdentity = identity;
      const definitions = checkoutAddonDefinitions(selectedPlan);
      const initial = initialAddonSelection(definitions);
      checkoutDeviceCount = Number(
        checkoutPresetValue(
          "devices",
          checkoutAddonPreset?.deviceTotal ?? null,
          initial.device_count
        ) || 0
      );
      checkoutRegularLimitGb = checkoutPresetValue(
        "traffic",
        checkoutAddonPreset?.regularLimitGb ?? null,
        initial.regular_limit_gb
      );
      checkoutPremiumLimitGb = checkoutPresetValue(
        "premium_traffic",
        checkoutAddonPreset?.premiumLimitGb ?? null,
        initial.premium_limit_gb
      );
      addonsCharged = addonsChargedFromStart(definitions, {
        device_count: checkoutDeviceCount,
        regular_limit_gb: checkoutRegularLimitGb,
        premium_limit_gb: checkoutPremiumLimitGb,
      });
    }
  });
  function showHwidRenewalBlock() {
    return checkoutDeviceCount <= 0 && hwidRenewalAvailableForMethod(selectedPlan);
  }
  const planKey = (plan: PlanView | null) => planKeyFn(plan);
  function planDisplayTitle(plan: PlanView | null) {
    return planDisplayTitleFn(plan, { trafficMode, t });
  }
  function planSubtitle(plan: PlanView | null) {
    return planSubtitleFn(plan, { t, termUnitLabel });
  }
  function checkoutPeriodOption(plan: PlanView): CheckoutPeriodOption {
    const title = planDisplayTitle(plan);
    const subtitle = planSubtitle(plan);
    const checkoutPlan = planWithCheckoutSelection(plan);
    const promoPlans = checkoutPromoPlanParts(plan);
    const unitPlan = promoPlans?.discounted ?? checkoutPlan;
    const unitHint = planUnitHintFn(plan, { trafficMode, selectedMethod: calculationMethod, t });
    const trafficUnit = trafficMode || !isSubscriptionPlan(plan);
    return {
      key: planKey(plan),
      plan,
      title: tariffMode ? subtitle || title : title,
      subtitle: tariffMode ? "" : subtitle,
      checkoutPlan,
      promoPlans,
      unitPricePlan:
        unitHint && unitPlan
          ? checkoutUnitPrice(unitPlan, plan, trafficUnit, methodUsesStars())
          : null,
      unitPriceSuffix: t(trafficUnit ? "wa_per_gb_short" : "wa_per_month_label"),
    };
  }
  function checkoutRenewalOption(): CheckoutRenewalOption | null {
    if (!showHwidRenewalBlock()) return null;
    return hwidRenewalOptionFor(selectedPlan, subscription, calculationMethod, t);
  }
  const hwidRenewalNote = () =>
    showHwidRenewalBlock() ? "" : hwidRenewalUnavailableNote(selectedPlan, subscription, t);
  function checkoutPromoBlock() {
    return (
      !isTrialPaymentPlan(selectedPlan) &&
      checkoutPromoBlockVisible(
        providerManagesPrice(),
        Boolean(checkoutPromoAppliedCode || checkoutPromoStatus || selectedPlan),
        promoMethodAvailable || Boolean(checkoutPromoInput.trim() || checkoutPromoAppliedCode)
      )
    );
  }
  const dialogText = () => ({
    gift,
    trial: isTrialPaymentPlan(selectedPlan),
    singleTariffMode,
    tariffMode,
    trafficMode,
    paymentStep,
    selectedTariff,
    purchaseDescription: subscriptionPurchaseDescription,
    t,
  });
  const paymentTitle = () => checkoutDialogTitle(dialogText());
  const paymentDescription = () => checkoutDialogDescription(dialogText());
  const showSubscriptionPurchaseDescription = () => showCheckoutPurchaseDescription(dialogText());
  const showCompactSubscriptionHeader = () => showCompactCheckoutHeader(dialogText());

  // Checkout templates: the window frame and blocks; logic above stays shared.
  // Their code comes on demand, so it may arrive after this component is there.
  const checkoutLayout = $derived(inline ? null : activeCheckoutLayout());
  const windows = $derived(inline ? null : checkoutWindows());
  const opening = createCheckoutOpening(() => paymentModalOpen && !inline);
  type LayoutState = ReturnType<CheckoutWindows["createCheckoutLayoutState"]>;
  let layoutState = $state.raw<LayoutState | null>(null);
  $effect.pre(() => {
    const create = windows?.createCheckoutLayoutState;
    if (create) layoutState = untrack(() => createLayoutState(create));
  });
  function createLayoutState(create: CheckoutWindows["createCheckoutLayoutState"]): LayoutState {
    return create({
      layout: () => checkoutLayout,
      gift: () => gift,
      open: () => paymentModalOpen,
      plans: () => plans,
      tariffMode: () => tariffMode,
      singleTariffMode: () => singleTariffMode,
      catalog: () => tariffCatalog,
      subscription: () => subscription,
      selectedTariffKey: () => selectedTariffKey,
      selectedPlan: () => selectedPlan,
      planRequested: () => planRequested,
      addonsCharged: () => addonsCharged,
      promoInUse: () =>
        Boolean(checkoutPromoAppliedCode || checkoutPromoInput.trim() || checkoutPromoStatus),
      select: ({ tariffKey, plan, step }) => {
        if (tariffKey !== undefined && tariffKey !== selectedTariffKey) {
          selectedTariffKey = tariffKey;
          renewHwidDevices = true;
        }
        if (plan !== undefined && planKeyFn(plan) !== planKeyFn(selectedPlan)) selectedPlan = plan;
        if (step && step !== paymentStep) paymentStep = step;
      },
    });
  }
  const blockLabel = (block: ResolvedCheckoutBlock | null) =>
    (block && windows?.localizedText(block.label, currentLang)) || "";
  // The store setting belongs to the classic window; a template has its own choice.
  const animateValues = $derived(
    windows && layoutState?.resolved
      ? windows.rollsValues(layoutState.resolved)
      : checkoutAddonValueAnimationEnabled
  );
  // Both add-on views follow it: a hidden limit must never be a charged one.
  const showPremiumAddon = $derived(
    gift ||
      !subscription.tariff_key ||
      subscription.tariff_key !== selectedPlan?.tariff_key ||
      selectedPlan?.shop_premium_enabled !== false
  );
  const addonChoice = $derived(
    offersAddonChoice(checkoutAddonDefinitions(selectedPlan), showPremiumAddon)
  );
  // A gift starts when the recipient activates it: no end date.
  const layoutEndText = $derived(
    (!gift && windows?.checkoutEndDateText(selectedPlan, subscription, quote.value)) || ""
  );
  /** A subscription counted in gigabytes has no term to show. */
  const renewalTerm = () =>
    String(subscription.billing_model || "") === "traffic"
      ? null
      : windows?.checkoutTerm(
          selectedPlan,
          subscription,
          quote.value,
          new Date(),
          layoutState?.periodPlans
        );
  function layoutRecap() {
    if (!selectedPlan || !windows) return null;
    // A store without tariffs sells the plan itself: its term or its gigabytes.
    const title =
      [selectedTariff?.title, planSubtitle(selectedPlan)].filter(Boolean).join(" · ") ||
      planDisplayTitle(selectedPlan) ||
      windows.periodShortLabel(selectedPlan, t, currentLang);
    const price = checkoutPaymentPriceLabel(
      selectedPlan,
      windows.priceMethod(selectedPlan, calculationMethod)
    );
    return { title, detail: "", price };
  }

  let payerEmail = $state("");
  let payerPhone = $state("");

  $effect(() => {
    if (!paymentModalOpen) {
      payerEmail = "";
      payerPhone = "";
    }
  });

  function checkoutAmount(plan: PlanView | null) {
    const quotedAmount = Number(quote.value?.effective_amount);
    if (quote.value && Number.isFinite(quotedAmount) && quotedAmount >= 0) return quotedAmount;
    const quotedPromoAmount = Number(checkoutPromoEffectiveAmount || 0);
    if (checkoutPromoMinSubscriptionDays !== null || checkoutPromoExactSubscriptionDays !== null) {
      return Number(
        checkoutPromoPlanParts(plan)?.discounted.price ?? checkoutQuotePlan(plan)?.price ?? 0
      );
    }
    if (selectedCheckoutPromoCode && quotedPromoAmount > 0) return quotedPromoAmount;
    return Number(checkoutQuotePlan(plan)?.price || 0);
  }

  function selectedMethodMinimum() {
    return methodMinimumAmount(methods, selectedMethod);
  }

  function partnerBalanceEligible() {
    return Boolean(
      selectedPlan && !isTrialPaymentPlan(selectedPlan) && checkoutAmount(selectedPlan) > 0
    );
  }

  const balancePreload = createCheckoutBalancePreload(
    () => api,
    () => paymentModalOpen,
    () => checkoutBalanceLookupPlan(selectedPlan, selectedTariffPlans, plans),
    () => {
      balanceSource = null;
      partnerBalanceDiscount = 0;
    }
  );
  const recurringBalanceSelected = $derived(
    balanceSourceSupportsRenewal(balancePreload.response, balanceSource, selectedPlan, gift)
  );

  function partnerCheckoutPriceParts(plan: PlanView | null) {
    if (!balanceSource || partnerBalanceDiscount <= 0 || !plan) return null;
    return {
      base: checkoutPaymentPriceLabel(plan),
      discounted: formatMoney(
        Math.max(0, checkoutAmount(plan) - partnerBalanceDiscount),
        String(plan.currency || "")
      ),
    };
  }
</script>

{#snippet checkoutTariffCard(block: ResolvedCheckoutBlock | null = null)}
  {const layoutView = $derived(block?.view || "")}
  {#if windows && layoutView === "stepper" && selectedPlan && isSubscriptionPlan(selectedPlan)}
    <windows.CheckoutAddonStepper
      addons={checkoutAddonDefinitions(selectedPlan)}
      selection={checkoutAddonSelection}
      currency={String(selectedPlan.currency || "RUB")}
      method={calculationMethod}
      disabled={checkoutAddonsUnavailableForMethod(selectedPlan)}
      showPremium={showPremiumAddon}
      premiumTitle={String(selectedPlan.premium_title || "")}
      {t}
      onChange={updateCheckoutAddon}
    />
  {:else if selectedPlan && isSubscriptionPlan(selectedPlan)}
    <CheckoutAddonSliders
      addons={checkoutAddonDefinitions(selectedPlan)}
      selection={checkoutAddonSelection}
      plan={selectedPlan}
      tariffTitle={String(
        selectedTariff?.title || selectedPlan.tariff_name || selectedPlan.title || ""
      )}
      tariffDescription={String(selectedTariff?.description || selectedPlan.description || "")}
      method={calculationMethod}
      currency={String(selectedPlan.currency || "RUB")}
      disabled={checkoutAddonsUnavailableForMethod(selectedPlan)}
      {animateValues}
      expandedByDefault={block ? Boolean(block.expanded) : checkoutAddonEditorExpandedByDefault}
      showPremium={showPremiumAddon}
      showSummary={!block || !layoutState?.showsLimits}
      {t}
      onChange={updateCheckoutAddon}
      onInteractionChange={handleCheckoutSliderInteraction}
    />
  {/if}
{/snippet}

{#snippet checkoutPaymentControls(block: ResolvedCheckoutBlock | null = null)}
  <CheckoutPaymentControls
    part={paymentPart(block)}
    methodsView={block?.type === "methods" ? block.view : ""}
    methodsLabel={block?.type === "methods" ? blockLabel(block) : ""}
    promoView={block?.type === "promo" ? block.view : "field"}
    balanceView={block?.type === "balance" ? block.view : "checkbox"}
    {verifyCheckoutEmail}
    {api}
    {paymentModalOpen}
    partnerAmount={checkoutAmount(selectedPlan)}
    partnerCurrency={String(selectedPlan?.currency || "")}
    partnerEligible={partnerBalanceEligible()}
    partnerMinimum={selectedMethodMinimum()}
    prefetchedBalance={balancePreload.response}
    balancePreloadComplete={balancePreload.complete}
    balanceRecurringEligible={balanceRecurringEligible(selectedPlan, gift)}
    bind:balanceAutoRenew
    bind:balanceSource
    bind:partnerBalanceDiscount
    hasMethods={Boolean(paymentMethods.length)}
    {balanceFullyCovers}
    {paymentMethods}
    offeredMethods={methods}
    {selectedMethod}
    failedPaymentMethods={paymentFallback.failedMethods}
    unavailableFallbackMethods={checkoutAddonsSelected()
      ? selectedPlan?.checkout_addons_unavailable_payment_method_ids || []
      : []}
    effectiveMethod={effectivePaymentMethod}
    bind:payerEmail
    bind:payerPhone
    {paymentMethodsDisplayMode}
    {selectPaymentMethod}
    checkoutQuoteError={quote.error}
    showCheckoutPromo={checkoutPromoBlock()}
    {checkoutPromoInput}
    {checkoutPromoAppliedCode}
    {checkoutPromoIsError}
    {checkoutPromoStatus}
    applyCheckoutPromo={applyPromoWithCheckoutAddons}
    {clearCheckoutPromo}
    {setCheckoutPromoInput}
    payDisabled={!selectedPlan ||
      !paymentMethodSelected ||
      payBusy ||
      (windows && layoutState?.resolved ? quote.late : quote.busy) ||
      Boolean(quote.error) ||
      !wataCheckout.wataSubscriptionContactsValid(effectivePaymentMethod, payerEmail, payerPhone) ||
      (!balanceFullyCovers &&
        checkoutAddonsSelected() &&
        checkoutAddonsUnavailableForMethod(selectedPlan))}
    payWaits={quote.busy}
    createPayment={() => createPayment(checkoutPaymentOptions())}
    scheduleBalanceRenewal={subscription?.active &&
    recurringBalanceSelected &&
    subscription.balance_renewal_eligible_tariff_key &&
    selectedPlan?.tariff_key === subscription.balance_renewal_eligible_tariff_key &&
    Number(selectedPlan.duration_days) > 0 &&
    !selectedCheckoutPromoCode &&
    !checkoutAddonsSelected() &&
    !(renewHwidDevices && selectedPlan.hwid_renewal?.available)
      ? () => createPayment({ balanceSource, balanceOnly: true, scheduleBalanceRenewal: true })
      : undefined}
    scheduleBalanceRenewalDisabled={payBusy}
    partnerPrice={partnerCheckoutPriceParts(selectedPlan)}
    promoPrice={checkoutPromoPlanParts(selectedPlan)}
    {selectedPlan}
    quotedPlan={selectedQuotedPlanForPayment}
    providerManagesPrice={methodManagesPrice(methods, selectedPlan, effectivePaymentMethod)}
    fallbackPrice={selectedPlan ? checkoutPaymentPriceLabel(selectedPlan) : ""}
    animated={animateValues}
    priceUpdateIntervalMs={checkoutSliderInteracting ? 420 : 0}
    action={gift ? "gift" : layoutState?.scenario === "renewal" ? "renew" : "pay"}
    {t}
  />
{/snippet}

{#snippet layoutPayment(block: ResolvedCheckoutBlock)}
  {#if block.type === "delivery"}{@render giftDelivery?.(block)}
  {:else}{@render checkoutPaymentControls(block)}{/if}
{/snippet}

{#snippet pendingCard()}
  {#if pendingPayment}
    <PendingPaymentCard
      payment={pendingPayment}
      {payBusy}
      resume={resumePendingPayment}
      cancel={cancelPendingPayment}
      {t}
      {termUnitLabel}
    />
  {/if}
{/snippet}

{#snippet paymentHeader()}
  <CheckoutHeader
    compact={showCompactSubscriptionHeader()}
    showPurchaseDescription={showSubscriptionPurchaseDescription()}
    title={paymentTitle()}
    description={paymentDescription()}
    purchaseDescription={subscriptionPurchaseDescription}
    {inline}
  />
{/snippet}

{#snippet checkoutPeriodOptions(
  periodPlans: PlanView[],
  block: ResolvedCheckoutBlock | null = null
)}
  <CheckoutPeriodOptions
    view={block?.view || "tiles"}
    badgeIndex={(block && windows?.periodBadgeIndex(periodPlans, block.badge)) ?? -1}
    perMonth={block?.per_month ?? true}
    wholeUnits={Boolean(block)}
    untilText={layoutEndText}
    skipSingle={Boolean(block && layoutState?.resolved?.skip_single_choice)}
    options={periodPlans.map(checkoutPeriodOption)}
    selectedKey={planKey(selectedPlan)}
    lang={currentLang}
    caption={blockLabel(block)}
    renewalOption={block ? null : checkoutRenewalOption()}
    renewalUnavailableNote={block ? "" : hwidRenewalNote()}
    bind:renewHwidDevices
    animated={animateValues}
    method={calculationMethod}
    updateIntervalMs={checkoutSliderInteracting ? 420 : 0}
    onSelect={(plan) => (selectedPlan = plan)}
    {t}
  />
{/snippet}

{#snippet hwidRenewal()}
  <HwidRenewalOption
    option={checkoutRenewalOption()}
    unavailableNote={hwidRenewalNote()}
    bind:checked={renewHwidDevices}
    {t}
  />
{/snippet}

{#snippet paymentBody()}
  <div class="payment-dialog-body">
    {#if gift && paymentStep === "checkout"}{@render giftDelivery?.(null)}{/if}
    {@render pendingCard()}
    {#if isTrialPaymentPlan(selectedPlan)}
      <TrialPaymentSummary plan={selectedPlan as PlanView} {t} />
      {@render checkoutPaymentControls()}
    {:else if tariffMode && !singleTariffMode && paymentStep === "tariff"}
      {#if tariffCatalog.length}
        <CheckoutTariffPicker
          tariffs={tariffCatalog}
          {selectedTariffKey}
          metaLabel={(tariff) =>
            tariff.billing_model === "traffic"
              ? t("wa_tariff_model_traffic")
              : t("wa_tariff_model_period")}
          {selectTariff}
          {t}
        />
        <Button
          class="wide bottom-action payment-submit-button"
          onclick={continueWithSelectedTariff}
          disabled={!selectedTariffKey}
        >
          {t("wa_next")}
          <ArrowRight size={17} />
        </Button>
      {:else}
        <EmptyCard>{t("wa_no_tariff_change_options")}</EmptyCard>
      {/if}
    {:else if tariffMode}
      {#if !singleTariffMode && !renewsListedTariff(subscription, tariffCatalog)}
        <button class="back-inline" type="button" onclick={backToTariffList}>
          <ArrowLeft size={16} />
          {t("wa_back_to_tariffs")}
        </button>
      {/if}
      {#if hasMultipleTariffs && selectedTariff}
        <p class="tariff-step-caption">
          {t("wa_selected_tariff", { tariff: selectedTariff.title })}
        </p>
      {/if}
      {#if selectedTariffPlans.length}
        {@render checkoutTariffCard()}
        {@render checkoutPeriodOptions(selectedTariffPlans)}
        {@render checkoutPaymentControls()}
      {:else}
        <EmptyCard>{t("wa_no_tariff_change_options")}</EmptyCard>
      {/if}
    {:else}
      {@render checkoutTariffCard()}
      {@render checkoutPeriodOptions(plans)}
      {@render checkoutPaymentControls()}
    {/if}
  </div>
{/snippet}

{#if inline}
  <section
    class="inline-payment-checkout"
    aria-label={showCompactSubscriptionHeader() ? t("wa_checkout_step_payment") : undefined}
    aria-labelledby={showCompactSubscriptionHeader() ? undefined : "payment-checkout-title"}
  >
    {@render paymentHeader()}
    {@render paymentBody()}
  </section>
{:else if windows && layoutState?.resolved}
  {const view = $derived(layoutState)}
  <windows.CheckoutWindow
    resolved={layoutState.resolved}
    device={view.device}
    open={opening.open && balancePreload.ready}
    onclose={closePaymentModal}
    {t}
    lang={currentLang}
    title={view.scenario === "renewal" ? t("wa_co_title_renewal") : paymentTitle()}
    subtitle={windows.checkoutLayoutSubtitle(selectedPlan, gift, paymentDescription(), t)}
    tariffName={String(selectedTariff?.title || "")}
    validUntil={layoutEndText}
    currentUntil={windows.currentEndDateText(subscription)}
    note={showSubscriptionPurchaseDescription() ? subscriptionPurchaseDescription : ""}
    notice={showSubscriptionPurchaseDescription() && !gift ? subscriptionPurchaseNotice : ""}
    tariffs={view.tariffOptions(t, currentLang, calculationMethod)}
    tariffOrder={tariffCatalog.map((tariff) => tariff.key)}
    tariffChoice={view.tariffChoice}
    {selectedTariffKey}
    onSelectTariff={view.selectTariff}
    limitFacts={limitFactsWithSelection(
      tariffLimitFacts(selectedTariff || selectedPlan, { t }),
      checkoutAddonDefinitions(selectedPlan),
      checkoutAddonSelection
    )}
    limitsTitle={String(selectedTariff?.title || "")}
    periodCount={view.periodPlans.length}
    packages={windows.isTrafficPlan(selectedPlan)}
    hasAddons={view.offersAddons && addonChoice}
    periodsExtra={checkoutRenewalOption() || hwidRenewalNote() ? hwidRenewal : undefined}
    top={pendingCard}
    recap={layoutRecap()}
    barDetail={windows.checkoutBarDetail(selectedPlan, gift, layoutEndText, t)}
    barPrice={Boolean(verifyCheckoutEmail)}
    currentTerm={view.renewsOwnTariff ? renewalTerm() : undefined}
    addons={addonChoice ? checkoutTariffCard : undefined}
    payment={layoutPayment}
  >
    {#snippet periods(block: ResolvedCheckoutBlock)}
      {@render checkoutPeriodOptions(view.periodPlans, block)}
    {/snippet}
  </windows.CheckoutWindow>
{:else}
  <Dialog
    open={opening.open && balancePreload.ready}
    title={paymentTitle()}
    description={paymentDescription()}
    closeLabel={t("wa_close")}
    onclose={closePaymentModal}
    class={`payment-dialog-card webapp-payment-dialog${gift ? " gift-checkout-dialog" : ""}`}
    headerContent={paymentHeader}
  >
    {@render paymentBody()}
  </Dialog>
{/if}
