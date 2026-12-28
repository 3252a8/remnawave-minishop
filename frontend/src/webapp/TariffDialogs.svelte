<script lang="ts">
  import { billingDurationDays } from "$lib/webapp/subscriptionPeriods.js";
  import { unitPluralBucket } from "$lib/webapp/plurals.js";
  import { createCheckoutPaymentFallback } from "$lib/webapp/checkoutPaymentFallback.svelte.js";
  import type { PartnerBalancePaymentOptions } from "$lib/webapp/billingActions.js";
  import CheckoutPaymentFallback from "./payment-dialogs/CheckoutPaymentFallback.svelte";
  import { ArrowRight, CheckCircle2 } from "$components/ui/icons.js";

  import Button from "$components/ui/button.svelte";
  import {
    planKey as planKeyFn,
    planUnitHint as planUnitHintFn,
    priceLabel as priceLabelFn,
    actionKey as actionKeyFn,
    firstAvailableMethod,
    methodSelectable,
    methodsForPlan,
  } from "../lib/webapp/tariffs.js";
  import { premiumTitle as premiumTitleFn } from "../lib/webapp/traffic.js";
  import { discountedCheckoutPlan, planSaleModeBase } from "./topupPromoPlan.js";
  import { formatCompactNumber, formatMoney } from "../lib/webapp/formatters.js";
  import { loadPartnerBalanceSnapshot } from "$lib/webapp/partnerBalanceLookup.js";

  import Card from "$components/ui/card.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import TariffChangeDialog from "./payment-dialogs/TariffChangeDialog.svelte";
  import AddonPurchaseDialog from "./payment-dialogs/AddonPurchaseDialog.svelte";
  import { checkoutPaymentPart as paymentPart } from "./payment-dialogs/checkoutDialogText.js";
  import type { CheckoutAddonPackage } from "./checkout/blocks/CheckoutAddonPackages.svelte";
  import type { ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";
  import { tariffChangeActionTitle } from "./payment-dialogs/tariffChangeActionTitle.js";
  import {
    activeCheckoutLayout,
    checkoutWindows,
    createCheckoutOpening,
  } from "./checkout/checkoutTemplate.svelte.js";
  import { createCheckoutHaptics } from "$lib/appearance/haptics.js";
  import { DialogOptionsSkeleton } from "$components/patterns/webapp/index.js";
  import TopupPaymentControls from "./payment-dialogs/TopupPaymentControls.svelte";
  import {
    createDialogBalance,
    profileBalanceCovers,
    rememberDialogHeight,
  } from "$lib/webapp/purchaseDialogLoading.svelte.js";
  import { withSubscriptionDaysMethod } from "$lib/webapp/subscriptionDays.js";
  import PartnerBalanceDiscount from "./payment-dialogs/PartnerBalanceDiscount.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import type {
    BalanceView,
    BillingOptionsResponse,
    DeviceTopupOptions,
    PaymentMethodView,
    PlanView,
    SubscriptionView,
    TariffChangeAction,
    TariffChangeOptions,
    TariffChangeTarget,
    StringAction,
    Translate,
    VoidAction,
  } from "$lib/webapp/types.js";

  type CheckoutPlan = PlanView | TariffChangeAction;
  type BalancePaymentAction = (options?: PartnerBalancePaymentOptions) => unknown;

  let {
    api,
    profileBalance = null,
    tariffOrder = [],
    currentLang = "ru",
    applyTariffChange = () => {},
    changeConfirmOpen = $bindable(false),
    changeModalOpen = $bindable(false),
    changeOptions = null,
    closeDeviceTopupModal = () => {},
    closeTariffChangeConfirm = () => {},
    closeTariffChangeModal = () => {},
    closeTopupModal = () => {},
    checkoutPromoAppliedCode = "",
    checkoutPromoInput = "",
    checkoutPromoIsError = false,
    checkoutPromoPriceText = "",
    checkoutPromoEffectiveAmount = 0,
    checkoutPromoStatus = "",
    checkoutPromoDiscountPercent = 0,
    checkoutPromoAppliesTo = "all",
    checkoutPromoMinSubscriptionDays = null,
    checkoutPromoMinTrafficGb = null,
    checkoutPromoTrafficMultiplier = 1,
    applyCheckoutPromo = () => {},
    clearCheckoutPromo = () => {},
    setCheckoutPromoInput = () => {},
    createDeviceTopupPayment = () => {},
    createTopupPayment = () => {},
    deviceTopupModalOpen = $bindable(false),
    deviceTopupOptions = null,
    methods = [],
    paymentMethodsDisplayMode = "dropdown",
    openTariffChangeConfirm = () => {},
    payBusy = false,
    selectedChangeAction = $bindable(null),
    selectedChangeTarget = $bindable(null),
    selectedDeviceTopupPlan = $bindable(null),
    selectedMethod = $bindable(""),
    selectedTopupPlan = $bindable(null),
    singleTariffMode = false,
    tariffActionBusy = false,
    topupModalOpen = $bindable(false),
    topupOptions = null,
    topupKind = "regular",
    subscription = {},
    trafficMode = false,
    t = (key) => key,
  }: {
    api: ApiClient["api"];
    /** The balance the profile came with: decides whether a balance placeholder is drawn. */
    profileBalance?: BalanceView | null;
    /** Keys of the store's tariffs in its order. */
    tariffOrder?: readonly string[];
    currentLang?: string;
    applyTariffChange?: BalancePaymentAction;
    changeConfirmOpen?: boolean;
    changeModalOpen?: boolean;
    changeOptions?: TariffChangeOptions | null;
    closeDeviceTopupModal?: VoidAction;
    closeTariffChangeConfirm?: VoidAction;
    closeTariffChangeModal?: VoidAction;
    closeTopupModal?: VoidAction;
    checkoutPromoAppliedCode?: string;
    checkoutPromoInput?: string;
    checkoutPromoIsError?: boolean;
    checkoutPromoPriceText?: string;
    checkoutPromoEffectiveAmount?: number;
    checkoutPromoStatus?: string;
    checkoutPromoDiscountPercent?: number;
    checkoutPromoAppliesTo?: string;
    checkoutPromoMinSubscriptionDays?: number | null;
    checkoutPromoMinTrafficGb?: number | null;
    checkoutPromoTrafficMultiplier?: number;
    applyCheckoutPromo?: VoidAction;
    clearCheckoutPromo?: VoidAction;
    setCheckoutPromoInput?: StringAction;
    createDeviceTopupPayment?: BalancePaymentAction;
    createTopupPayment?: BalancePaymentAction;
    deviceTopupModalOpen?: boolean;
    deviceTopupOptions?: DeviceTopupOptions | null;
    methods?: PaymentMethodView[];
    paymentMethodsDisplayMode?: "dropdown" | "buttons" | string;
    openTariffChangeConfirm?: VoidAction;
    payBusy?: boolean;
    selectedChangeAction?: TariffChangeAction | null;
    selectedChangeTarget?: TariffChangeTarget | null;
    selectedDeviceTopupPlan?: PlanView | null;
    selectedMethod?: string;
    selectedTopupPlan?: PlanView | null;
    singleTariffMode?: boolean;
    tariffActionBusy?: boolean;
    topupModalOpen?: boolean;
    topupOptions?: BillingOptionsResponse | null;
    topupKind?: string;
    subscription?: SubscriptionView;
    trafficMode?: boolean;
    t?: Translate;
  } = $props();

  const paymentFallback = createCheckoutPaymentFallback(
    () => topupModalOpen || deviceTopupModalOpen || changeModalOpen,
    () =>
      topupModalOpen
        ? `traffic:${topupKind}:${planKey(selectedTopupPlan)}`
        : deviceTopupModalOpen
          ? `devices:${planKey(selectedDeviceTopupPlan)}`
          : `change:${selectedChangeTarget?.tariff_key}:${actionKey(selectedChangeAction)}`
  );

  // A template never writes "0 ₽" for what costs only Stars; classic keeps its text.
  function shownMethod(plan: CheckoutPlan | null) {
    return template ? template.windows.priceMethod(plan, selectedMethod) : selectedMethod;
  }
  function priceLabel(plan: CheckoutPlan | null) {
    return priceLabelFn(plan, shownMethod(plan));
  }
  function checkoutPlanPriceLabel(plan: CheckoutPlan | null) {
    const promoPrice = checkoutPromoPriceParts(plan);
    if (promoPrice) return promoPrice.discounted;
    if (checkoutPromoAppliedCode && checkoutPromoPriceText) return checkoutPromoPriceText;
    return priceLabel(plan);
  }
  function checkoutPromoDiscount() {
    const value = Number(checkoutPromoDiscountPercent || 0);
    if (!checkoutPromoAppliedCode || !Number.isFinite(value) || value <= 0) return 0;
    return Math.min(100, value);
  }
  function checkoutPromoScopeMatches(plan: CheckoutPlan | null) {
    const scope = String(checkoutPromoAppliesTo || "all").toLowerCase();
    const base = planSaleModeBase(plan);
    return scope === "all" || scope === base;
  }
  function checkoutPromoThresholdMatches(plan: CheckoutPlan | null) {
    const base = planSaleModeBase(plan);
    const minDays = Number(checkoutPromoMinSubscriptionDays || 0);
    const minTrafficGb = Number(checkoutPromoMinTrafficGb || 0);
    if (base === "subscription" && minDays > 0) {
      return Number(billingDurationDays(plan) || 0) >= minDays;
    }
    if ((base === "traffic" || base === "traffic_topup") && minTrafficGb > 0) {
      return Number(plan?.traffic_gb || plan?.months || 0) >= minTrafficGb;
    }
    return true;
  }
  function checkoutPromoAffectsPlan(plan: CheckoutPlan | null) {
    return (
      checkoutPromoDiscount() > 0 &&
      checkoutPromoScopeMatches(plan) &&
      checkoutPromoThresholdMatches(plan)
    );
  }
  /** An applied code may add traffic on top of the package. */
  function checkoutPromoTraffic(plan: CheckoutPlan | null) {
    const affects =
      checkoutPromoAppliedCode &&
      checkoutPromoScopeMatches(plan) &&
      checkoutPromoThresholdMatches(plan);
    return affects ? Math.max(1, Number(checkoutPromoTrafficMultiplier || 1)) : 1;
  }
  function checkoutPromoPriceParts(plan: CheckoutPlan | null) {
    if ((topupModalOpen && topupDaysSelected) || (deviceTopupModalOpen && deviceDaysSelected))
      return null;
    if (!checkoutPromoAffectsPlan(plan)) return null;
    return {
      base: priceLabel(plan),
      discounted: priceLabel(discountedCheckoutPlan(plan, checkoutPromoDiscount())),
    };
  }
  // The total of a wide window shows the same prices as the button of the other windows.
  function checkoutPromoPlans(plan: PlanView | null) {
    const discounted = checkoutPromoAffectsPlan(plan)
      ? discountedCheckoutPlan(plan, checkoutPromoDiscount())
      : null;
    return plan && discounted ? { base: plan, discounted } : null;
  }
  function checkoutQuotedPrice(plan: PlanView | null) {
    const shown = checkoutPlanPriceLabel(plan);
    return checkoutPromoPlans(plan) || shown === priceLabel(plan) ? "" : shown;
  }
  function planKey(plan: CheckoutPlan | null) {
    return planKeyFn(plan);
  }
  function planUnitHint(plan: CheckoutPlan | null) {
    return planUnitHintFn(plan, { trafficMode, selectedMethod: shownMethod(plan), t });
  }
  function actionKey(action: TariffChangeAction | null) {
    return actionKeyFn(action);
  }

  let changeBalanceSource = $state<"user" | "partner" | null>(null);
  let topupBalanceSource = $state<"user" | "partner" | null>(null);
  let deviceBalanceSource = $state<"user" | "partner" | null>(null);
  let deviceDaysSelected = $state(false);
  let topupDaysSelected = $state(false);
  const changePaymentMethods = $derived(
    methodsForPlan(methods, selectedChangeAction, changeBalanceSource)
  );
  const topupPaymentMethods = $derived(
    methodsForPlan(methods, selectedTopupPlan, topupBalanceSource)
  );
  const devicePaymentMethods = $derived(
    methodsForPlan(methods, selectedDeviceTopupPlan, deviceBalanceSource)
  );
  const changePaymentMethodSelected = $derived(
    methodSelectable(changePaymentMethods, selectedMethod)
  );

  $effect(() => {
    if (!changeModalOpen || selectedChangeAction?.kind !== "payment") return;
    const firstMethod = firstAvailableMethod(changePaymentMethods);
    if (firstMethod && !methodSelectable(changePaymentMethods, selectedMethod)) {
      selectedMethod = firstMethod;
    }
  });
  $effect(() => {
    if (!topupModalOpen || !selectedTopupPlan) return;
    const firstMethod = firstAvailableMethod(topupPaymentMethods);
    if (firstMethod && !methodSelectable(topupPaymentMethods, selectedMethod)) {
      selectedMethod = firstMethod;
    }
  });
  $effect(() => {
    if (!deviceTopupModalOpen || !selectedDeviceTopupPlan) return;
    const firstMethod = firstAvailableMethod(devicePaymentMethods);
    if (firstMethod && !methodSelectable(devicePaymentMethods, selectedMethod)) {
      selectedMethod = firstMethod;
    }
  });
  $effect(() => {
    const currencies = new Set(
      [selectedChangeAction, selectedTopupPlan, selectedDeviceTopupPlan]
        .map((plan) => String(plan?.currency || "").toUpperCase())
        .filter(Boolean)
    );
    for (const currency of currencies) {
      void loadPartnerBalanceSnapshot(api, currency).catch(() => {});
    }
  });

  function changeActionTitle(action: TariffChangeAction | null) {
    return tariffChangeActionTitle(action, priceLabel(action), t);
  }

  function tariffChangeSummary() {
    if (!selectedChangeTarget || !selectedChangeAction) return [];
    const rows = [
      t("wa_tariff_change_confirm_target", { tariff: selectedChangeTarget.title }),
      t("wa_tariff_change_confirm_action", { action: changeActionTitle(selectedChangeAction) }),
    ];
    const mode = String(selectedChangeAction.mode || "");
    if (mode === "recalc_days") {
      rows.push(
        t("wa_tariff_change_confirm_recalc", { days: Number(selectedChangeAction.days_after || 0) })
      );
    } else if (mode === "convert_days_to_gb") {
      rows.push(
        t("wa_tariff_change_confirm_convert", {
          gb: formatCompactNumber(selectedChangeAction.converted_gb || 0),
        })
      );
    } else if (selectedChangeAction.kind === "payment") {
      rows.push(t("wa_tariff_change_confirm_payment", { price: priceLabel(selectedChangeAction) }));
    }
    return rows;
  }

  function topupCarryoverNotes() {
    const plans = topupOptions?.plans || [];
    if (!plans.length) return [];
    return [
      t(
        "wa_topup_carryover",
        {},
        "Purchased traffic does not expire: monthly allowance is spent first, then the purchased balance."
      ),
    ];
  }

  function deviceTopupModalDescription() {
    if (!deviceTopupOptions) return "";
    return deviceTopupOptions?.tariff_name
      ? t("wa_device_topup_for_tariff", { tariff: deviceTopupOptions.tariff_name })
      : "";
  }

  function deviceTopupPlanTitle(plan: PlanView) {
    const count = Number(plan?.device_count || plan?.months || 0);
    return t(`wa_hwid_devices_package_${unitPluralBucket(count, currentLang)}`, { count });
  }

  function deviceTopupPlanBonus(plan: PlanView) {
    const bonusGb = Number(plan?.traffic_bonus_gb || 0);
    if (!(bonusGb > 0)) return "";
    return t("wa_hwid_devices_traffic_bonus", { gb: formatCompactNumber(bonusGb) });
  }

  function deviceTopupPlanHint(plan: PlanView) {
    if (deviceDaysSelected) return t("wa_subscription_days_devices_package_hint");
    return plan?.valid_until_text
      ? t("wa_hwid_devices_active_until", { date: plan.valid_until_text })
      : plan?.subtitle || deviceTopupOptions?.tariff_name || "";
  }

  // A top-up package as a checkout template's add-on block shows it.
  function addonPackage(
    plan: PlanView,
    title: string,
    hint: string | undefined,
    bonus: string,
    value = "",
    until = ""
  ): CheckoutAddonPackage {
    const promo = checkoutPromoPriceParts(plan);
    return {
      key: String(planKey(plan)),
      title,
      value: value || title,
      hint: String(hint || ""),
      bonus,
      price: promo ? promo.discounted : priceLabel(plan),
      basePrice: promo ? promo.base : "",
      unit: template?.windows.isTrafficPlan(plan) ? planUnitHint(plan) : "",
      until,
    };
  }
  // The core writes "29.12.2026 16:49": a pay bar has room for the day.
  function deviceTopupPlanUntil(plan: PlanView) {
    if (deviceDaysSelected) return "";
    return String(plan?.valid_until_text || "").replace(/\s+\d{1,2}:\d{2}.*$/, "");
  }
  // Checkout template: tariff change and top-ups are drawn from its blocks.
  const template = $derived.by(() => {
    const windows = checkoutWindows();
    const layout = activeCheckoutLayout();
    return windows && layout ? { windows, layout } : null;
  });
  const changeOpening = createCheckoutOpening(() => changeModalOpen);
  const blockLabel = (block: ResolvedCheckoutBlock | null) =>
    (block && template?.windows.localizedText(block.label, currentLang)) || "";
  // The confirmation of a tariff change takes the look and the taps of its screen.
  const changeScreen = $derived(
    template ? template.windows.resolveCheckoutScenario(template.layout, "tariff_change") : null
  );
  const changeCard = $derived.by(() => {
    if (!template || !changeScreen) return null;
    const { checkoutCardAttributes, checkoutDialogVariant, currentCheckoutDevice } =
      template.windows;
    const device = currentCheckoutDevice();
    const screen = checkoutDialogVariant(changeScreen, device);
    // A question needs no screen of its own.
    const variant = screen === "page" ? "center" : screen;
    return {
      variant,
      attributes: {
        ...checkoutCardAttributes(changeScreen, device),
        // A question with two buttons: no columns and no light behind it.
        "data-window": variant,
        "data-backdrop": "none",
      },
    };
  });
  const changeHaptics = createCheckoutHaptics(() => changeScreen?.haptics);
  const addonRolls = $derived(
    template
      ? template.windows.rollsValues(
          template.windows.resolveCheckoutScenario(template.layout, "addon")
        )
      : false
  );

  function tariffChangeModalDescription() {
    if (!changeOptions) return "";
    return changeOptions?.current
      ? t("wa_current_tariff", { tariff: changeOptions.current.title })
      : "";
  }

  function isPremiumTopupContext() {
    if (selectedTopupPlan?.sale_mode === "premium_topup") return true;
    if (topupOptions?.topup_kind) return topupOptions.topup_kind === "premium";
    return topupKind === "premium";
  }

  function topupModalDescription() {
    if (!topupOptions) return "";
    if (isPremiumTopupContext())
      return topupOptions?.tariff_name
        ? t("wa_topup_for_tariff", { tariff: topupOptions.tariff_name })
        : "";
    if (singleTariffMode) return "";
    return topupOptions?.tariff_name
      ? t("wa_topup_for_tariff", { tariff: topupOptions.tariff_name })
      : "";
  }

  function topupModalTitle() {
    if (isPremiumTopupContext())
      return premiumTitleFn({ ...subscription, ...(topupOptions || {}) }, t);
    return t("wa_topup_traffic");
  }

  const topupPromo = $derived({
    visible: true,
    input: checkoutPromoInput,
    code: checkoutPromoAppliedCode,
    isError: checkoutPromoIsError,
    status: checkoutPromoStatus,
    apply: applyCheckoutPromo,
    clear: clearCheckoutPromo,
    change: setCheckoutPromoInput,
  });

  const promoInUse = $derived(
    Boolean(checkoutPromoAppliedCode || checkoutPromoInput.trim() || checkoutPromoStatus)
  );

  let changePartnerBalanceDiscount = $state(0);
  let topupPartnerBalanceDiscount = $state(0);
  let devicePartnerBalanceDiscount = $state(0);

  // Start loading the optional balance together with the purchase options.
  // The options and external payment controls can render while it is pending.
  const topupBalance = createDialogBalance(
    () => api,
    () => topupModalOpen
  );
  const deviceBalance = createDialogBalance(
    () => api,
    () => deviceTopupModalOpen
  );
  const changeHeight = rememberDialogHeight();
  const topupHeight = rememberDialogHeight();
  const deviceHeight = rememberDialogHeight();

  function checkoutAmount(plan: CheckoutPlan | null) {
    const quotedPromoAmount = Number(checkoutPromoEffectiveAmount || 0);
    if (checkoutPromoAppliedCode && quotedPromoAmount > 0) return quotedPromoAmount;
    return Number(plan?.price || 0);
  }

  function selectedMethodMinimum() {
    const method = methods.find(
      (item) => String(item.id || "").toLowerCase() === String(selectedMethod || "").toLowerCase()
    );
    return Math.max(
      0,
      Number(method?.minimum_amount || method?.min_amount || method?.shop_min_amount || 0)
    );
  }

  function providerManagesPrice(plan: CheckoutPlan | null) {
    const normalizedMethod = String(selectedMethod || "").toLowerCase();
    if (
      plan?.externally_managed_price_method_ids?.some(
        (methodId) => String(methodId).toLowerCase() === normalizedMethod
      )
    ) {
      return true;
    }
    return Boolean(
      methods.find((method) => String(method.id || "").toLowerCase() === normalizedMethod)
        ?.price_managed_externally
    );
  }

  function partnerBalanceEligible(plan: CheckoutPlan | null) {
    return Boolean(
      plan &&
      selectedMethod &&
      checkoutAmount(plan) > 0 &&
      !String(selectedMethod).toLowerCase().includes("stars") &&
      !providerManagesPrice(plan)
    );
  }

  function partnerCheckoutPriceParts(
    plan: CheckoutPlan | null,
    selected: boolean,
    discount: number
  ) {
    if (!selected || discount <= 0 || !plan) return null;
    return {
      base: checkoutPlanPriceLabel(plan),
      discounted: formatMoney(
        Math.max(0, checkoutAmount(plan) - discount),
        String(plan.currency || "")
      ),
    };
  }
</script>

{#snippet paymentFailure(paymentMethods: PaymentMethodView[])}
  <CheckoutPaymentFallback
    methods={paymentMethods}
    failedMethods={paymentFallback.failedMethods}
    {selectedMethod}
    disabled={payBusy}
    onSelect={(id) => (selectedMethod = id)}
    {t}
  />
{/snippet}

{#if template}
  <template.windows.TariffChangeWindow
    layout={template.layout}
    open={changeOpening.open}
    options={changeOptions}
    bind:selectedTarget={selectedChangeTarget}
    bind:selectedAction={selectedChangeAction}
    methods={changePaymentMethods}
    {selectedMethod}
    methodSelected={changePaymentMethodSelected}
    busy={tariffActionBusy || payBusy}
    title={t("wa_change_tariff")}
    subtitle={changeOptions?.current
      ? t("wa_co_change_now", { tariff: changeOptions.current.title })
      : ""}
    endDate={template.windows.currentEndDateText(subscription)}
    {tariffOrder}
    {t}
    lang={currentLang}
    actionTitle={changeActionTitle}
    onSelectMethod={(id) => (selectedMethod = id)}
    onContinue={openTariffChangeConfirm}
    onclose={closeTariffChangeModal}
  >
    {#snippet loading()}
      <DialogOptionsSkeleton
        label={t("wa_tariff_options_loading")}
        actions={2}
        rows={2}
        methods={0}
        showMeta={false}
      />
    {/snippet}
  </template.windows.TariffChangeWindow>
{:else}
  <TariffChangeDialog
    open={changeOpening.open}
    description={tariffChangeModalDescription()}
    options={changeOptions}
    bind:selectedTarget={selectedChangeTarget}
    bind:selectedAction={selectedChangeAction}
    methods={changePaymentMethods}
    bind:selectedMethod
    methodSelected={changePaymentMethodSelected}
    methodsDisplayMode={paymentMethodsDisplayMode}
    busy={tariffActionBusy || payBusy}
    height={changeHeight}
    actionTitle={changeActionTitle}
    onContinue={openTariffChangeConfirm}
    onclose={closeTariffChangeModal}
    {t}
  />
{/if}

<Dialog
  open={changeConfirmOpen}
  title={t("wa_tariff_change_confirm_title")}
  description={t("wa_tariff_change_confirm_desc")}
  closeLabel={t("wa_close")}
  onclose={closeTariffChangeConfirm}
  class={`payment-dialog-card webapp-tariff-change-confirm-dialog${changeScreen ? " checkout" : ""}`}
  cardAttributes={changeCard?.attributes}
  variant={changeCard?.variant}
  motion={changeScreen?.motion}
  showCloseButton={false}
>
  <div class="payment-dialog-body">
    <Card class="confirm-summary-card">
      {#each tariffChangeSummary() as row, index (index)}
        <p>{row}</p>
      {/each}
    </Card>
    {#if selectedChangeAction?.kind === "payment"}
      {@render paymentFailure(changePaymentMethods)}
      <PartnerBalanceDiscount
        {api}
        open={changeConfirmOpen}
        amount={checkoutAmount(selectedChangeAction)}
        currency={String(selectedChangeAction.currency || "")}
        eligible={partnerBalanceEligible(selectedChangeAction)}
        minimumExternalAmount={selectedMethodMinimum()}
        bind:source={changeBalanceSource}
        bind:discount={changePartnerBalanceDiscount}
        {t}
      />
    {/if}
    <Button
      class="wide bottom-action payment-submit-button"
      onclick={() => {
        changeHaptics.impact();
        applyTariffChange({
          balanceSource: changeBalanceSource,
          onProviderUnavailable: paymentFallback.onUnavailable(),
        });
      }}
      disabled={tariffActionBusy ||
        payBusy ||
        (selectedChangeAction?.kind === "payment" && !changePaymentMethodSelected)}
    >
      {selectedChangeAction?.kind === "payment"
        ? t("wa_confirm_and_pay")
        : t("wa_confirm_and_apply")}
      {#if partnerCheckoutPriceParts(selectedChangeAction, Boolean(changeBalanceSource), changePartnerBalanceDiscount)}
        {const changeBalancePrice = $derived(
          partnerCheckoutPriceParts(
            selectedChangeAction,
            Boolean(changeBalanceSource),
            changePartnerBalanceDiscount
          )
        )}
        <span class="promo-price-pair">
          <s>{changeBalancePrice?.base}</s>
          <b>{changeBalancePrice?.discounted}</b>
        </span>
      {/if}
      <ArrowRight size={17} />
    </Button>
    <Button
      variant="secondary"
      class="wide"
      onclick={closeTariffChangeConfirm}
      disabled={tariffActionBusy || payBusy}
    >
      {t("wa_cancel")}
    </Button>
  </div>
</Dialog>

<AddonPurchaseDialog
  open={topupModalOpen}
  title={topupModalTitle()}
  description={topupModalDescription()}
  onclose={closeTopupModal}
  className="webapp-topup-dialog"
  lang={currentLang}
  loading={!topupOptions}
  emptyText={t("wa_no_topup_options")}
  skeletonNote
  height={topupHeight}
  plans={topupOptions?.plans || []}
  selectedPlan={selectedTopupPlan}
  onSelectPlan={(plan) => (selectedTopupPlan = plan)}
  busy={payBusy}
  {promoInUse}
  packageLabel={isPremiumTopupContext() ? topupModalTitle() : t("wa_co_addon_traffic")}
  packageOf={(plan) =>
    addonPackage(
      plan,
      String(plan.title || ""),
      singleTariffMode && plan.sale_mode !== "premium_topup"
        ? ""
        : plan.subtitle || topupOptions?.tariff_name,
      ""
    )}
  {tariffOrder}
  tariffKey={String(topupOptions?.tariff_key || subscription.tariff_key || "")}
  tariffName={singleTariffMode
    ? ""
    : String(topupOptions?.tariff_name || subscription.tariff_name || "")}
  limit={template?.windows.trafficAddonLimit(isPremiumTopupContext(), topupOptions, subscription)}
  limitName={isPremiumTopupContext() ? topupModalTitle() : ""}
  trafficMultiplier={checkoutPromoTraffic(selectedTopupPlan)}
  {t}
>
  {#snippet optionContent(plan: PlanView)}
    {const promoPrice = $derived(checkoutPromoPriceParts(plan))}
    <span class="option-row-main">
      <strong>{plan.title}</strong>
      {#if !singleTariffMode || plan.sale_mode === "premium_topup"}
        <small>{plan.subtitle || topupOptions?.tariff_name}</small>
      {/if}
    </span>
    <span class="option-row-meta">
      {#if promoPrice}
        <span class="promo-price-pair">
          <s>{promoPrice.base}</s>
          <b>{promoPrice.discounted}</b>
        </span>
      {:else}
        <em>{priceLabel(plan)}</em>
      {/if}
      {#if planUnitHint(plan)}
        <small>{planUnitHint(plan)}</small>
      {/if}
    </span>
  {/snippet}
  {#snippet after()}
    {const carryoverNotes = $derived(topupCarryoverNotes())}
    {#if carryoverNotes.length}
      <div class="topup-carryover-note">
        {#each carryoverNotes as note, index (index)}
          <p>{note}</p>
        {/each}
      </div>
    {/if}
  {/snippet}
  {#snippet controls(block: ResolvedCheckoutBlock | null)}
    <TopupPaymentControls
      part={paymentPart(block)}
      view={block?.view || ""}
      methodsLabel={block?.type === "methods" ? blockLabel(block) : ""}
      {api}
      open={topupModalOpen}
      plan={selectedTopupPlan}
      prefetchedBalance={topupBalance.response}
      balancePreloadPending={topupBalance.pending &&
        profileBalanceCovers(profileBalance, selectedTopupPlan?.currency)}
      methods={withSubscriptionDaysMethod(topupPaymentMethods, selectedTopupPlan, t)}
      bind:selectedMethod
      {currentLang}
      {t}
      devices={false}
      busy={payBusy}
      displayMode={paymentMethodsDisplayMode}
      createPayment={createTopupPayment}
      failedMethods={paymentFallback.failedMethods}
      onProviderUnavailable={paymentFallback.onUnavailable()}
      priceLabel={selectedTopupPlan ? checkoutPlanPriceLabel(selectedTopupPlan) : ""}
      priceParts={partnerCheckoutPriceParts(
        selectedTopupPlan,
        Boolean(topupBalanceSource),
        topupPartnerBalanceDiscount
      )}
      promoPrice={checkoutPromoPlans(selectedTopupPlan)}
      quotedPrice={checkoutQuotedPrice(selectedTopupPlan)}
      animated={addonRolls}
      promo={topupPromo}
      partnerAmount={checkoutAmount(selectedTopupPlan)}
      partnerCurrency={String(selectedTopupPlan?.currency || "")}
      partnerEligible={partnerBalanceEligible(selectedTopupPlan)}
      partnerMinimum={selectedMethodMinimum()}
      bind:balanceSource={topupBalanceSource}
      bind:partnerDiscount={topupPartnerBalanceDiscount}
      bind:daysSelected={topupDaysSelected}
    />
  {/snippet}
</AddonPurchaseDialog>

<AddonPurchaseDialog
  open={deviceTopupModalOpen}
  title={t("wa_buy_hwid_devices")}
  description={deviceTopupModalDescription()}
  onclose={closeDeviceTopupModal}
  className="webapp-device-topup-dialog"
  lang={currentLang}
  loading={!deviceTopupOptions}
  emptyText={t("wa_no_hwid_device_options")}
  height={deviceHeight}
  plans={deviceTopupOptions?.plans || []}
  selectedPlan={selectedDeviceTopupPlan}
  onSelectPlan={(plan) => (selectedDeviceTopupPlan = plan)}
  busy={payBusy}
  {promoInUse}
  packageLabel={t("wa_co_addon_devices")}
  packageOf={(plan) =>
    addonPackage(
      plan,
      deviceTopupPlanTitle(plan),
      deviceTopupPlanHint(plan),
      deviceTopupPlanBonus(plan),
      `+${Number(plan?.device_count || plan?.months || 0)}`,
      deviceTopupPlanUntil(plan)
    )}
  {tariffOrder}
  tariffKey={String(deviceTopupOptions?.tariff_key || subscription.tariff_key || "")}
  tariffName={String(deviceTopupOptions?.tariff_name || "")}
  limit={template?.windows.deviceAddonLimit(deviceTopupOptions)}
  {t}
>
  {#snippet before()}
    {#if Number(deviceTopupOptions?.extra_hwid_devices || 0) > 0 && deviceTopupOptions?.extra_hwid_devices_valid_until_text}
      <div class="topup-carryover-note">
        <p>
          {t("wa_hwid_devices_valid_until", {
            count: Number(deviceTopupOptions.extra_hwid_devices || 0),
            date: deviceTopupOptions.extra_hwid_devices_valid_until_text,
          })}
        </p>
      </div>
    {/if}
  {/snippet}
  {#snippet optionContent(plan: PlanView)}
    {const promoPrice = $derived(checkoutPromoPriceParts(plan))}
    <span class="option-row-main">
      <strong>{deviceTopupPlanTitle(plan)}</strong>
      <small>{deviceTopupPlanHint(plan)}</small>
      {#if deviceTopupPlanBonus(plan)}
        <small class="hwid-traffic-bonus">{deviceTopupPlanBonus(plan)}</small>
      {/if}
    </span>
    <span class="option-row-meta">
      {#if promoPrice}
        <span class="promo-price-pair">
          <s>{promoPrice.base}</s>
          <b>{promoPrice.discounted}</b>
        </span>
      {:else}
        <em>{priceLabel(plan)}</em>
      {/if}
      {#if planKey(selectedDeviceTopupPlan) === planKey(plan)}
        <CheckCircle2 size={18} />
      {/if}
    </span>
  {/snippet}
  {#snippet controls(block: ResolvedCheckoutBlock | null)}
    <TopupPaymentControls
      part={paymentPart(block)}
      view={block?.view || ""}
      methodsLabel={block?.type === "methods" ? blockLabel(block) : ""}
      {api}
      open={deviceTopupModalOpen}
      plan={selectedDeviceTopupPlan}
      prefetchedBalance={deviceBalance.response}
      balancePreloadPending={deviceBalance.pending &&
        profileBalanceCovers(profileBalance, selectedDeviceTopupPlan?.currency)}
      methods={withSubscriptionDaysMethod(devicePaymentMethods, selectedDeviceTopupPlan, t)}
      bind:selectedMethod
      {currentLang}
      {t}
      devices={true}
      busy={payBusy}
      displayMode={paymentMethodsDisplayMode}
      createPayment={createDeviceTopupPayment}
      failedMethods={paymentFallback.failedMethods}
      onProviderUnavailable={paymentFallback.onUnavailable()}
      priceLabel={selectedDeviceTopupPlan ? checkoutPlanPriceLabel(selectedDeviceTopupPlan) : ""}
      priceParts={partnerCheckoutPriceParts(
        selectedDeviceTopupPlan,
        Boolean(deviceBalanceSource),
        devicePartnerBalanceDiscount
      )}
      promoPrice={checkoutPromoPlans(selectedDeviceTopupPlan)}
      quotedPrice={checkoutQuotedPrice(selectedDeviceTopupPlan)}
      animated={addonRolls}
      promo={topupPromo}
      partnerAmount={checkoutAmount(selectedDeviceTopupPlan)}
      partnerCurrency={String(selectedDeviceTopupPlan?.currency || "")}
      partnerEligible={partnerBalanceEligible(selectedDeviceTopupPlan)}
      partnerMinimum={selectedMethodMinimum()}
      bind:balanceSource={deviceBalanceSource}
      bind:partnerDiscount={devicePartnerBalanceDiscount}
      bind:daysSelected={deviceDaysSelected}
    />
  {/snippet}
</AddonPurchaseDialog>
