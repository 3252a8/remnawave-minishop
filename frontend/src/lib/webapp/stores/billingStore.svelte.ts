import { ownTariffKey, renewsListedTariff } from "../subscriptionSources.js";
import { legacyMonthsToDays } from "../subscriptionPeriods.js";
import { formatPromoEffectSummary } from "../promoEffectSummary.js";
import { paymentOutcome } from "../../paymentStatus.js";
import { createPaymentPolling, startCheckoutPolling, type PaymentPolling } from "../paymentPolling";
import type { LoadDataOptions } from "../dataClient";
import {
  asBillingRecord as asRecord,
  billingRecordArray as arrayRecords,
  billingStringField as stringField,
  DEVICE_TOPUP_UNAVAILABLE_KEYS,
  unwrapBilling,
  type BillingRecord,
  type BillingState,
  type BillingStore,
} from "./billingStoreSupport";
export type { BillingState, BillingStore } from "./billingStoreSupport";
import type {
  BillingActions,
  CheckoutPromoOptions,
  PartnerBalancePaymentOptions,
} from "../billingActions";
import { billingErrorMessage, TrialCaptchaCancelled } from "../billingActions";
import { requestErrorMessage } from "../requestErrors";
import { paymentProviderUnavailable } from "../paymentFallback.js";
import { createTopupPaymentAction } from "../billingTopupPayment.js";
import type { CheckoutAddonSelection } from "../tariffs";
import type { CheckoutAddonPreset } from "../deeplinks.js";
import {
  createPendingPaymentCancellation,
  createPaymentResponseHandler,
  createPendingPaymentResume,
} from "../billingPaymentResume.js";
import { emptyCheckoutPromoQuote, suggestedCheckoutPromoPatch } from "../billingPromoSuggestion.js";
import { firstAvailableMethod, methodSelectable, type PaymentMethod } from "../tariffs";
import {
  checkoutPromoMatchesSubscriptionPeriod,
  checkoutPromoSelectionMethods,
} from "../checkoutPromoPolicy.js";
import {
  checkoutPromoPlan,
  checkoutPromoPriceText,
  checkoutPromoQuoteBody,
  checkoutPromoQuoteKey,
} from "../checkoutPromoQuote.js";
import {
  openTelegramInvoice as openTelegramInvoiceUrl,
  type TelegramWebApp,
} from "../telegramInvoice";
import type {
  PendingPaymentView,
  PlanView,
  SubscriptionView,
  TariffChangeTarget,
  TariffView,
  TermUnitLabel,
  WebappRecord,
} from "../types";
export function createBillingStore({
  billing,
  getMethods = () => [],
  loadData,
  t,
  termUnitLabel,
  showToast,
  openExternalLink,
  onSubscriptionActivationPending = null,
  onSubscriptionActivated = null,
  onPaymentCanceled = null,
  onPaymentReview = null,
  tg,
  getTg = null,
  telegramSdk = null,
}: {
  billing: BillingActions & { paymentPolling?: PaymentPolling };
  getMethods?: () => PaymentMethod[];
  loadData: (options?: LoadDataOptions & Record<string, unknown>) => Promise<unknown>;
  t: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  termUnitLabel: TermUnitLabel;
  showToast: (message: string) => void;
  openExternalLink: (url: string) => void;
  onSubscriptionActivationPending?: ((context: Record<string, unknown>) => void) | null;
  onSubscriptionActivated?: ((context: Record<string, unknown>) => Promise<void> | void) | null;
  onPaymentCanceled?: ((paymentId: string | number) => void) | null;
  onPaymentReview?: (() => void) | null;
  tg?: TelegramWebApp | null;
  getTg?: (() => TelegramWebApp | null) | null;
  telegramSdk?: {
    hasLaunchParams?: () => boolean;
    refresh?: () => TelegramWebApp | null;
    ensureForAction?: () => Promise<TelegramWebApp | null>;
  } | null;
}) {
  const handlePaymentResponse = createPaymentResponseHandler({
    afterOpened: () => loadData({ fresh: true, preserveView: true }),
    notifyOpened: (resumed) =>
      showToast(t(resumed ? "wa_pending_payment_opened" : "wa_payment_created")),
    openExternalLink,
    openQaPaymentLink: (url) => window.location.assign(url),
    openTelegramInvoice,
    startPaymentStatusPolling,
  });
  const resumePendingPayment = createPendingPaymentResume({
    closeModal: () => updateState((s) => ({ ...s, paymentModalOpen: false })),
    getPaymentStartedWithActiveSubscription: () => state.paymentStartedWithActiveSubscription,
    handlePaymentResponse,
    isBusy: () => state.payBusy,
    onError: (error) => showToast(billingErrorMessage(error, t)),
    rememberPending: rememberSubscriptionActivationPending,
    setBusy: (payBusy) => updateState((s) => ({ ...s, payBusy })),
  });
  const cancelPendingPayment = createPendingPaymentCancellation({
    afterCanceled: applyCanceledPaymentPromo,
    cancelPayment: async (id) => {
      const check = paymentPolling(id);
      const response = await billing.cancelPayment(id);
      if (response.ok && check.current()) {
        paymentPolling.cancel(id);
        onPaymentCanceled?.(id);
      }
      return response;
    },
    isBusy: () => state.payBusy,
    notifyCanceled: () => showToast(t("wa_pending_payment_canceled")),
    onError: (error) => {
      const code = stringField(asRecord(error).error);
      showToast(
        t(
          code === "payment_cancel_unavailable"
            ? "wa_pending_payment_cancel_unavailable"
            : "wa_pending_payment_cancel_failed"
        )
      );
    },
    setBusy: (payBusy) => updateState((s) => ({ ...s, payBusy })),
  });

  const topupPaymentDeps = {
    billing,
    getState: (): BillingState => state,
    updateState,
    checkoutPromoCode,
    handlePaymentResponse,
    showToast,
    t,
  };
  const createTopupPayment = createTopupPaymentAction(false, topupPaymentDeps);
  const createDeviceTopupPayment = createTopupPaymentAction(true, topupPaymentDeps);

  const state = $state<BillingStore>({
    paymentModalOpen: false,
    paymentStep: "tariff",
    selectedTariffKey: "",
    selectedPlan: null,
    selectedMethod: "",
    renewHwidDevices: true,
    paymentStartedWithActiveSubscription: false,
    topupModalOpen: false,
    topupKind: "regular",
    deviceTopupModalOpen: false,
    changeModalOpen: false,
    topupOptions: null,
    deviceTopupOptions: null,
    changeOptions: null,
    selectedTopupPlan: null,
    selectedDeviceTopupPlan: null,
    selectedChangeTarget: null,
    selectedChangeAction: null,
    changeConfirmOpen: false,
    tariffActionBusy: false,
    payBusy: false,
    checkoutPromoInput: "",
    checkoutPromoAutoApply: false,
    checkoutPromoSuggested: false,
    checkoutPromoAppliedCode: "",
    checkoutPromoStatus: "",
    checkoutPromoIsError: false,
    checkoutPromoPriceText: "",
    ...emptyCheckoutPromoQuote(),
    checkoutAddonPreset: null,
    paymentPlanRequested: false,
    update: updateState,
    openPaymentModal,
    closePaymentModal,
    selectTariff,
    continueWithSelectedTariff,
    backToTariffList,
    createPayment,
    resumePendingPayment,
    cancelPendingPayment,
    setCheckoutPromoInput,
    applyCheckoutPromo,
    clearCheckoutPromo,
    openTopupModal,
    closeTopupModal,
    loadTopupOptions,
    createTopupPayment,
    openTariffChangeModal,
    closeTariffChangeModal,
    openTariffChangeConfirm,
    closeTariffChangeConfirm,
    loadTariffChangeOptions,
    applyTariffChange,
    createTariffChangePayment,
    openDeviceTopupModal,
    closeDeviceTopupModal,
    loadDeviceTopupOptions,
    createDeviceTopupPayment,
  });

  function updateState(updater: (snapshot: BillingState) => BillingState): void {
    const next = updater(state);
    if (next === state) return;
    Object.assign(state, next);
  }

  let topupOptionsRequestId = 0;
  const paymentPolling = billing.paymentPolling ?? createPaymentPolling();
  let stopPaymentPolling: (() => void) | undefined;
  let checkoutPromoRequestId = 0;
  let checkoutAddonsForQuote: CheckoutAddonSelection | undefined;
  let checkoutQuoteMethod = $state<string | undefined>(undefined);
  let lastCheckoutQuoteKey = "";

  function setCheckoutPromoInput(value: string): void {
    checkoutPromoRequestId += 1;
    state.checkoutPromoInput = value;
    state.checkoutPromoAutoApply = false;
    state.checkoutPromoSuggested = false;
    state.checkoutPromoStatus = "";
    state.checkoutPromoIsError = false;
    if (String(value || "").trim() !== String(state.checkoutPromoAppliedCode || "").trim()) {
      state.checkoutPromoAppliedCode = "";
      state.checkoutPromoPriceText = "";
      Object.assign(state, emptyCheckoutPromoQuote());
    }
    ensureCheckoutPromoMethod();
  }

  function optionalNumber(value: unknown): number | null {
    if (value == null || value === "") return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function checkoutPromoCode(): string | null {
    if (
      state.paymentModalOpen &&
      !checkoutPromoMatchesSubscriptionPeriod(
        state.selectedPlan,
        state.checkoutPromoMinSubscriptionDays,
        state.checkoutPromoExactSubscriptionDays
      )
    ) {
      return null;
    }
    const code = String(state.checkoutPromoAppliedCode || "").trim();
    return code || null;
  }

  function checkoutQuoteState(): BillingState {
    return state.paymentModalOpen && checkoutQuoteMethod
      ? { ...state, selectedMethod: checkoutQuoteMethod }
      : state;
  }

  function checkoutQuoteBody(options: CheckoutPromoOptions = {}) {
    return checkoutPromoQuoteBody(
      checkoutQuoteState(),
      billing,
      options.checkoutAddons || checkoutAddonsForQuote
    );
  }

  function checkoutQuoteKey(): string {
    return checkoutPromoQuoteKey(checkoutQuoteState(), checkoutAddonsForQuote);
  }

  $effect(() => {
    const key = checkoutQuoteKey();
    if (!key) {
      lastCheckoutQuoteKey = "";
      return;
    }
    if (key === lastCheckoutQuoteKey) return;
    const shouldRefresh = state.checkoutPromoAutoApply || lastCheckoutQuoteKey !== "";
    lastCheckoutQuoteKey = key;
    if (shouldRefresh) void applyCheckoutPromo();
  });

  function ensureCheckoutPromoMethod(): void {
    if (state.paymentModalOpen && checkoutQuoteMethod === "balance") return;
    if (!state.checkoutPromoInput.trim()) return;
    const plan = checkoutPromoPlan(state);
    if (!plan) return;
    const methods = checkoutPromoSelectionMethods(
      getMethods(),
      plan,
      state.selectedMethod,
      state.checkoutPromoAppliedCode
    );
    if (methodSelectable(methods, state.selectedMethod)) return;
    const firstMethod = firstAvailableMethod(methods);
    if (firstMethod) state.selectedMethod = firstMethod;
  }

  async function applyCheckoutPromo(options: CheckoutPromoOptions = {}): Promise<void> {
    if (options.paymentMethod !== undefined) {
      checkoutQuoteMethod = options.paymentMethod === "balance" ? "balance" : undefined;
    }
    if (options.checkoutAddons) checkoutAddonsForQuote = options.checkoutAddons;
    if (options.updateContextOnly && !state.checkoutPromoAppliedCode) return;
    if (options.updateContextOnly && !checkoutPromoPlan(state)) {
      // The window is closed: the code stays, without the price it had for the balance.
      Object.assign(state, { checkoutPromoPriceText: "", checkoutPromoEffectiveAmount: 0 });
      return;
    }
    ensureCheckoutPromoMethod();
    const body = checkoutQuoteBody(options);
    if (!body) {
      updateState((s) => ({
        ...s,
        checkoutPromoIsError: true,
        checkoutPromoStatus: t("wa_promo_select_plan_first", {}, "Choose a plan first"),
        checkoutPromoPriceText: "",
        ...emptyCheckoutPromoQuote(),
      }));
      return;
    }
    const attemptedCode = stringField(body.promo_code);
    lastCheckoutQuoteKey = checkoutQuoteKey();
    const requestId = ++checkoutPromoRequestId;
    try {
      const response = await billing.quotePromo(body);
      if (requestId !== checkoutPromoRequestId) return;
      const payload = unwrapBilling(response);
      const periodMismatch = payload.period_mismatch === true && state.paymentModalOpen;
      if (!payload.valid && !periodMismatch) {
        updateState((s) => ({
          ...s,
          checkoutPromoInput: attemptedCode,
          checkoutPromoAutoApply: false,
          checkoutPromoAppliedCode: "",
          checkoutPromoIsError: true,
          checkoutPromoStatus:
            payload.reason_key === "promo_code_not_applicable"
              ? t("wa_promo_not_applicable")
              : payload.reason_key === "promo_code_new_customers_only"
                ? t("wa_promo_new_customers_only")
                : stringField(payload.reason) ||
                  t("wa_promo_activation_failed", {}, "Code does not apply here"),
          checkoutPromoPriceText: "",
          ...emptyCheckoutPromoQuote(),
        }));
        return;
      }
      const appliedCode = stringField(payload.code || body.promo_code);
      updateState((s) => ({
        ...s,
        checkoutPromoInput: appliedCode,
        checkoutPromoAutoApply: false,
        checkoutPromoAppliedCode: appliedCode,
        checkoutPromoIsError: false,
        checkoutPromoStatus: formatPromoEffectSummary(payload, { t, termUnitLabel }),
        checkoutPromoPriceText: periodMismatch
          ? ""
          : checkoutPromoPriceText(payload, stringField(body.method)),
        checkoutPromoEffectiveAmount: periodMismatch
          ? 0
          : Math.max(0, Number(payload.effective_amount || 0)),
        checkoutPromoDiscountPercent: Math.max(0, Number(payload.discount_percent || 0)),
        checkoutPromoAppliesTo: stringField(payload.applies_to) || "all",
        checkoutPromoMinSubscriptionDays:
          optionalNumber(payload.min_subscription_days) ??
          legacyMonthsToDays(payload.min_subscription_months),
        checkoutPromoExactSubscriptionDays: optionalNumber(payload.exact_subscription_days),
        checkoutPromoMinTrafficGb: optionalNumber(payload.min_traffic_gb),
        checkoutPromoTrafficMultiplier: optionalNumber(payload.traffic_multiplier) || 1,
      }));
    } catch (error: unknown) {
      if (requestId !== checkoutPromoRequestId) return;
      updateState((s) => ({
        ...s,
        checkoutPromoInput: attemptedCode,
        checkoutPromoAutoApply: false,
        checkoutPromoAppliedCode: "",
        checkoutPromoIsError: true,
        checkoutPromoStatus: requestErrorMessage(error, t, {
          fallbackKey: "wa_promo_activation_failed",
        }),
        checkoutPromoPriceText: "",
        ...emptyCheckoutPromoQuote(),
      }));
    }
  }

  function clearCheckoutPromo(): void {
    checkoutAddonsForQuote = undefined;
    checkoutPromoRequestId += 1;
    updateState((s) => ({
      ...s,
      checkoutPromoInput: "",
      checkoutPromoSuggested: false,
      checkoutPromoAutoApply: false,
      checkoutPromoAppliedCode: "",
      checkoutPromoStatus: "",
      checkoutPromoIsError: false,
      checkoutPromoPriceText: "",
      ...emptyCheckoutPromoQuote(),
    }));
  }

  async function applyCanceledPaymentPromo(payment: PendingPaymentView): Promise<void> {
    const code = String(payment.promo_code || "").trim();
    checkoutPromoRequestId += 1;
    lastCheckoutQuoteKey = "";
    updateState((s) => ({
      ...s,
      checkoutPromoInput: code,
      checkoutPromoSuggested: false,
      checkoutPromoAutoApply: true,
      checkoutPromoAppliedCode: "",
      checkoutPromoStatus: "",
      checkoutPromoIsError: false,
      checkoutPromoPriceText: "",
      ...emptyCheckoutPromoQuote(),
    }));
    const quoteReady = Boolean(checkoutQuoteBody());
    if (quoteReady) lastCheckoutQuoteKey = checkoutQuoteKey();
    await loadData({ fresh: true, preserveView: true });
    if (quoteReady) await applyCheckoutPromo();
  }

  function isSubscriptionSale(plan: PlanView | null) {
    const saleMode = String(plan?.sale_mode || "subscription").toLowerCase();
    return ![
      "traffic",
      "traffic_package",
      "topup",
      "premium_topup",
      "hwid_devices",
      "hwid_devices_renewal",
    ].includes(saleMode);
  }

  function paymentSuccessContext(s: BillingState, response: BillingRecord = {}) {
    return {
      paymentId: response.payment_id || "",
      initialSubscriptionPayment:
        !s.paymentStartedWithActiveSubscription && isSubscriptionSale(s.selectedPlan),
      renewalSubscriptionPayment:
        s.paymentStartedWithActiveSubscription && isSubscriptionSale(s.selectedPlan),
    };
  }

  async function handlePaymentSuccess(successContext: BillingRecord = {}) {
    const paymentId = String(successContext.paymentId || "");
    const check = paymentId ? paymentPolling(paymentId) : null;
    if (check?.succeeded) return;
    if (check) check.succeeded = true;
    showToast(t("wa_payment_success", {}, "Payment successful"));
    await loadData({ fresh: true });
    if (
      (!check || check.current()) &&
      successContext.initialSubscriptionPayment &&
      typeof onSubscriptionActivated === "function"
    ) {
      await onSubscriptionActivated({ source: "payment", ...successContext });
    }
  }

  function rememberSubscriptionActivationPending(successContext: BillingRecord = {}) {
    if (
      !successContext.initialSubscriptionPayment ||
      typeof onSubscriptionActivationPending !== "function"
    ) {
      return;
    }
    try {
      onSubscriptionActivationPending({ source: "payment", ...successContext });
    } catch (_error) {
      void _error;
    }
  }

  function notifyPaymentPlansViewed(
    tariffMode: boolean,
    singleTariffMode: boolean,
    tariffCatalog: TariffView[],
    subscription: SubscriptionView,
    plans: PlanView[],
    options: WebappRecord = {}
  ): void {
    const catalog = tariffCatalog || [];
    const planList = plans || [];
    const preferredTariffKey = String(options?.preferredTariffKey || "").trim();
    const preferredTariff = preferredTariffKey
      ? catalog.find((tariff) => tariff.key === preferredTariffKey)
      : null;
    const fallbackTariff =
      catalog.find((tariff) => tariff.is_default) ||
      catalog.find((tariff) => tariff.key === "standard") ||
      catalog[0] ||
      null;
    let tariffKey = "";

    if (tariffMode) {
      if (preferredTariff?.key) {
        tariffKey = String(preferredTariff.key);
      } else if (
        subscription?.active &&
        subscription?.tariff_key &&
        catalog.some((tariff) => tariff.key === subscription.tariff_key)
      ) {
        tariffKey = String(subscription.tariff_key);
      } else if (options?.selectDefaultTariff && fallbackTariff?.key) {
        tariffKey = String(fallbackTariff.key);
      } else if (singleTariffMode && catalog[0]?.key) {
        tariffKey = String(catalog[0].key);
      }
    }

    const plansCount = tariffKey
      ? planList.filter((plan) => plan?.tariff_key === tariffKey).length || 1
      : tariffMode
        ? catalog.length || planList.length
        : planList.length;

    void billing
      .notifyPlansViewed({
        plans_count: Math.max(0, plansCount),
        tariff_key: tariffKey || null,
      })
      .catch((_error) => {
        void _error;
      });
  }

  function openPaymentModal(
    tariffMode: boolean,
    singleTariffMode: boolean,
    tariffCatalog: TariffView[],
    subscription: SubscriptionView,
    plans: PlanView[],
    defaultMethod = "",
    options: WebappRecord = {}
  ) {
    notifyPaymentPlansViewed(
      tariffMode,
      singleTariffMode,
      tariffCatalog,
      subscription,
      plans,
      options
    );
    updateState((s) => {
      let step: string;
      let plan = s.selectedPlan;
      let tariffKey = s.selectedTariffKey;
      const catalog = tariffCatalog || [];
      const planList = plans || [];
      const preferredPlanId = String(options?.preferredPlanId || "").trim();
      const preferredMonths = optionalNumber(options?.preferredMonths);
      const preferredTariffKey = String(options?.preferredTariffKey || "").trim();
      const preferredPlan = planList.find((candidate) => {
        const exactId = preferredPlanId && String(candidate?.id || "") === preferredPlanId;
        const matchingTariff =
          preferredTariffKey && String(candidate?.tariff_key || "") === preferredTariffKey;
        const matchingMonths =
          preferredMonths == null || Number(candidate?.months || 0) === preferredMonths;
        return exactId || (matchingTariff && matchingMonths);
      });
      const preferredTariff = preferredTariffKey
        ? catalog.find((tariff) => tariff.key === preferredTariffKey)
        : null;
      const fallbackTariff =
        catalog.find((tariff) => tariff.is_default) ||
        catalog.find((tariff) => tariff.key === "standard") ||
        catalog[0] ||
        null;
      const deeplinkTariff =
        preferredTariff || (options?.selectDefaultTariff ? fallbackTariff : null);
      const activeTariffKey = ownTariffKey(subscription);

      if (tariffMode) {
        if (preferredPlan) {
          tariffKey = String(preferredPlan.tariff_key || preferredTariffKey);
          plan = preferredPlan;
          step = "checkout";
        } else if (
          !preferredTariffKey &&
          subscription?.active &&
          activeTariffKey &&
          catalog.some((t) => t.key === activeTariffKey)
        ) {
          tariffKey = activeTariffKey;
          plan = planList.find((p) => p?.tariff_key === tariffKey) || null;
          step = "checkout";
        } else if (deeplinkTariff?.key) {
          tariffKey = String(deeplinkTariff.key);
          plan = planList.find((p) => p?.tariff_key === tariffKey) || null;
          step = options?.preferCheckout && plan ? "checkout" : "tariff";
        } else if (singleTariffMode && catalog[0]?.key) {
          tariffKey = String(catalog[0].key);
          plan = planList.find((p) => p?.tariff_key === tariffKey) || null;
          step = "checkout";
        } else if (
          subscription?.active &&
          activeTariffKey &&
          catalog.some((t) => t.key === activeTariffKey)
        ) {
          tariffKey = activeTariffKey;
          plan = planList.find((p) => p?.tariff_key === tariffKey) || null;
          step = "checkout";
        } else {
          step = "tariff";
          tariffKey = "";
          plan = null;
        }
      } else {
        step = "checkout";
        if (preferredPlan) plan = preferredPlan;
      }
      return {
        ...s,
        paymentModalOpen: true,
        paymentStep: step,
        selectedTariffKey: tariffKey,
        selectedPlan: plan,
        selectedMethod: s.selectedMethod || defaultMethod,
        renewHwidDevices: true,
        paymentStartedWithActiveSubscription: Boolean(subscription?.active),
        // A link that names a period (or a plan) is a choice; a tariff alone is not.
        paymentPlanRequested: Boolean(
          preferredPlan &&
          (preferredMonths != null || String(preferredPlan.id || "") === preferredPlanId)
        ),
        checkoutAddonPreset:
          options?.checkoutAddonPreset && typeof options.checkoutAddonPreset === "object"
            ? (options.checkoutAddonPreset as CheckoutAddonPreset)
            : null,
        ...suggestedCheckoutPromoPatch(s, options),
      };
    });
    if (state.checkoutPromoAutoApply && checkoutQuoteBody()) {
      lastCheckoutQuoteKey = checkoutQuoteKey();
      void applyCheckoutPromo();
    }
  }

  function closePaymentModal() {
    updateState((s) => ({ ...s, paymentModalOpen: false }));
  }

  function selectTariff(tariff: TariffView, plans: PlanView[] = []) {
    const key = String(tariff?.key || "").trim();
    if (!key) return;
    updateState((s) => ({
      ...s,
      selectedTariffKey: key,
      selectedPlan: plans.find((plan) => plan?.tariff_key === key) || null,
      renewHwidDevices: true,
    }));
  }

  function continueWithSelectedTariff(selectedTariffPlans: PlanView[] = []) {
    updateState((s) => {
      if (!s.selectedTariffKey) return s;
      return {
        ...s,
        selectedPlan: s.selectedPlan || selectedTariffPlans[0] || null,
        paymentStep: "checkout",
        renewHwidDevices: true,
      };
    });
  }

  function backToTariffList(subscription: SubscriptionView, tariffCatalog: TariffView[] = []) {
    if (renewsListedTariff(subscription, tariffCatalog)) return;
    updateState((s) => ({ ...s, paymentStep: "tariff" }));
  }

  function openTopupModal(kind = "regular", defaultMethod = "") {
    const normalizedKind = kind === "premium" ? "premium" : "regular";
    updateState((s) => ({
      ...s,
      topupKind: normalizedKind,
      topupModalOpen: true,
      topupOptions: s.topupOptions?.topup_kind === normalizedKind ? s.topupOptions : null,
      selectedTopupPlan: s.topupOptions?.topup_kind === normalizedKind ? s.selectedTopupPlan : null,
      selectedMethod: s.selectedMethod || defaultMethod,
    }));
    loadTopupOptions(normalizedKind);
  }

  function closeTopupModal() {
    updateState((s) => ({ ...s, topupModalOpen: false }));
  }

  function openDeviceTopupModal(defaultMethod = "") {
    updateState((s) => ({
      ...s,
      deviceTopupModalOpen: true,
      deviceTopupOptions: null,
      selectedDeviceTopupPlan: null,
      selectedMethod: s.selectedMethod || defaultMethod,
    }));
    loadDeviceTopupOptions();
  }

  function closeDeviceTopupModal() {
    updateState((s) => ({ ...s, deviceTopupModalOpen: false }));
  }

  function openTariffChangeModal(defaultMethod = "") {
    updateState((s) => ({
      ...s,
      changeModalOpen: true,
      selectedMethod: s.selectedMethod || defaultMethod,
    }));
    loadTariffChangeOptions();
  }

  function closeTariffChangeModal() {
    updateState((s) => ({ ...s, changeModalOpen: false }));
  }

  function openTariffChangeConfirm() {
    const s = state;
    if (!s.selectedChangeTarget || !s.selectedChangeAction) return;
    updateState((s) => ({ ...s, changeConfirmOpen: true }));
  }

  function closeTariffChangeConfirm() {
    updateState((s) => ({ ...s, changeConfirmOpen: false }));
  }

  async function openTelegramInvoice(url: string, successContext: BillingRecord = {}) {
    const check = successContext.paymentId
      ? paymentPolling(String(successContext.paymentId))
      : null;
    let paid = false;
    const opened = await openTelegramInvoiceUrl({
      getTg,
      onFailed: () => {
        if (!check || check.current()) showToast(t("wa_payment_create_failed"));
      },
      onPaid: () => {
        // Telegram can acknowledge a charge before the shop has fulfilled it.
        // Let the status endpoint confirm the grant before refreshing the profile.
        if (!check) return handlePaymentSuccess(successContext);
        paid = true;
      },
      onUnavailable: () =>
        showToast(
          t(
            "wa_payment_stars_telegram_required",
            {},
            "Open Minishop from the bot in Telegram to pay with Stars"
          )
        ),
      telegramSdk,
      tg,
      url,
    });
    if (check && !check.current()) return false;
    return paid ? ("paid" as const) : opened;
  }

  function startPaymentStatusPolling(
    paymentId: string | number | undefined,
    successContext: BillingRecord = {}
  ) {
    if (!paymentId || !billing.fetchPaymentStatus) return;
    stopPaymentPolling?.();
    const check = paymentPolling(paymentId);
    if (check.succeeded) return;
    let finalizationNotified = false;
    stopPaymentPolling = startCheckoutPolling(
      check,
      () => billing.fetchPaymentStatus(paymentId),
      async (status) => {
        if (!status?.ok) return false;
        const outcome = paymentOutcome(unwrapBilling(status));
        if (outcome === "review") {
          stopPaymentPolling?.();
          onPaymentReview?.();
          showToast(t("wa_payment_pending_review"));
          await loadData({ fresh: true, preserveView: true });
          return true;
        } else if (outcome === "finalizing" && !finalizationNotified) {
          showToast(t("wa_payment_pending_finalization"));
          finalizationNotified = true;
        } else if (outcome === "fulfilled") {
          await handlePaymentSuccess({ ...successContext, paymentId });
          return true;
        } else if (outcome === "failed") {
          showToast(t("wa_payment_create_failed"));
          return true;
        }
        return false;
      }
    );
  }

  async function createPayment(options: PartnerBalancePaymentOptions = {}) {
    const s = state;
    const method = options.balanceOnly ? "balance" : s.selectedMethod;
    if (!s.selectedPlan || !method || s.payBusy) return;
    updateState((s) => ({ ...s, payBusy: true }));
    try {
      if (options.scheduleBalanceRenewal) {
        const plan = s.selectedPlan;
        if (!options.balanceSource || !plan.tariff_key || !Number(plan.duration_days)) return;
        const result = await billing.postAutoRenew(true, false, {
          source: options.balanceSource,
          tariff_key: plan.tariff_key,
          duration_days: Number(plan.duration_days),
        });
        if (!result.ok) throw result;
        updateState((s) => ({ ...s, paymentModalOpen: false }));
        showToast(t("wa_auto_renew_enabled"));
        await loadData({ fresh: true, preserveView: true });
        return;
      }
      const response = await billing.postPayment(
        billing.planPaymentBody(s.selectedPlan, method, {
          renewHwidDevices: s.renewHwidDevices && Boolean(s.selectedPlan?.hwid_renewal?.available),
          promoCode: checkoutPromoCode(),
          balanceSource: options.balanceSource,
          balanceAutoRenew: options.balanceAutoRenew,
          usePartnerBalance: options.usePartnerBalance,
          checkoutAddons: options.checkoutAddons,
          payerEmail: options.payerEmail,
          payerPhone: options.payerPhone,
        })
      );
      const successContext = paymentSuccessContext(s, response);
      rememberSubscriptionActivationPending(successContext);
      await handlePaymentResponse(response, successContext, () => {
        updateState((s) => ({ ...s, paymentModalOpen: false }));
      });
    } catch (error: unknown) {
      if (paymentProviderUnavailable(error) && options.onProviderUnavailable)
        options.onProviderUnavailable(method);
      else if (!(error instanceof TrialCaptchaCancelled)) showToast(billingErrorMessage(error, t));
    } finally {
      updateState((s) => ({ ...s, payBusy: false }));
    }
  }

  async function loadTopupOptions(kind: string) {
    const s = state;
    if (s.topupOptions?.topup_kind === kind) return;
    const requestId = ++topupOptionsRequestId;
    updateState((s) => ({
      ...s,
      tariffActionBusy: true,
      topupOptions: null,
      selectedTopupPlan: null,
    }));
    try {
      const response = await billing.fetchTopupOptions(kind);
      if (requestId !== topupOptionsRequestId || kind !== state.topupKind) return;
      if (!response?.ok) throw response;
      const payload = unwrapBilling(response);
      updateState((s) => ({
        ...s,
        topupOptions: payload,
        selectedTopupPlan: arrayRecords<PlanView>(payload.plans)[0] || null,
      }));
    } catch (error: unknown) {
      if (requestId !== topupOptionsRequestId || kind !== state.topupKind) return;
      showToast(requestErrorMessage(error, t, { fallbackKey: "wa_tariff_options_failed" }));
      updateState((s) => ({ ...s, topupModalOpen: false }));
    } finally {
      if (requestId === topupOptionsRequestId) {
        updateState((s) => ({ ...s, tariffActionBusy: false }));
      }
    }
  }

  async function loadTariffChangeOptions() {
    const s = state;
    if (s.changeOptions || s.tariffActionBusy) return;
    updateState((s) => ({ ...s, tariffActionBusy: true }));
    try {
      const response = await billing.fetchTariffChangeOptions();
      if (!response?.ok) throw response;
      const payload = unwrapBilling(response);
      const targets = arrayRecords<TariffChangeTarget>(payload.targets);
      const firstTarget = targets[0] || null;
      updateState((s) => ({
        ...s,
        changeOptions: payload,
        selectedChangeTarget: firstTarget,
        selectedChangeAction: firstTarget?.actions?.[0] || null,
      }));
    } catch (error: unknown) {
      showToast(requestErrorMessage(error, t, { fallbackKey: "wa_tariff_options_failed" }));
      updateState((s) => ({ ...s, changeModalOpen: false }));
    } finally {
      updateState((s) => ({ ...s, tariffActionBusy: false }));
    }
  }

  async function applyTariffChange(options: PartnerBalancePaymentOptions = {}) {
    const s = state;
    if (!s.selectedChangeTarget || !s.selectedChangeAction || s.tariffActionBusy) return;
    if (s.selectedChangeAction.kind === "payment") {
      await createTariffChangePayment(options);
      return;
    }
    updateState((s) => ({ ...s, tariffActionBusy: true }));
    try {
      const response = await billing.postTariffChange({
        tariff_key: stringField(s.selectedChangeTarget.tariff_key),
        mode: stringField(s.selectedChangeAction.mode),
      });
      if (!response?.ok) throw response;
      unwrapBilling(response);
      showToast(t("wa_tariff_change_applied"));
      updateState((s) => ({
        ...s,
        changeConfirmOpen: false,
        changeModalOpen: false,
        changeOptions: null,
      }));
      await loadData();
    } catch (error: unknown) {
      showToast(
        requestErrorMessage(error, t, {
          fallbackKey: "wa_tariff_change_failed",
          codeKeys: { tariff_change_grants_no_traffic: "wa_tariff_change_grants_no_traffic" },
        })
      );
    } finally {
      updateState((s) => ({ ...s, tariffActionBusy: false }));
    }
  }

  async function createTariffChangePayment(options: PartnerBalancePaymentOptions = {}) {
    const s = state;
    if (!s.selectedChangeTarget || !s.selectedChangeAction || !s.selectedMethod || s.payBusy)
      return;
    updateState((s) => ({ ...s, payBusy: true }));
    try {
      const body = billing.changePaymentBody(
        s.selectedChangeAction,
        s.selectedChangeTarget,
        s.selectedMethod,
        options.usePartnerBalance,
        options.balanceSource
      );
      const response =
        s.selectedChangeAction.mode === "buy_package" ||
        s.selectedChangeAction.mode === "buy_period"
          ? await billing.postPayment(body)
          : await billing.postTariffChangePayment(body);
      await handlePaymentResponse(response, {}, () => {
        updateState((s) => ({ ...s, changeConfirmOpen: false, changeModalOpen: false }));
      });
    } catch (error: unknown) {
      if (paymentProviderUnavailable(error) && options.onProviderUnavailable)
        options.onProviderUnavailable(s.selectedMethod);
      else showToast(billingErrorMessage(error, t));
    } finally {
      updateState((s) => ({ ...s, payBusy: false }));
    }
  }

  async function loadDeviceTopupOptions() {
    const s = state;
    if (s.deviceTopupOptions || s.tariffActionBusy) return;
    updateState((s) => ({ ...s, tariffActionBusy: true }));
    try {
      const response = await billing.fetchDeviceTopupOptions();
      if (!response?.ok) throw response;
      const payload = unwrapBilling(response);
      updateState((s) => ({
        ...s,
        deviceTopupOptions: payload,
        selectedDeviceTopupPlan: arrayRecords<PlanView>(payload.plans)[0] || null,
      }));
    } catch (error: unknown) {
      showToast(
        requestErrorMessage(error, t, {
          fallbackKey: "wa_device_topup_options_failed",
          codeKeys: DEVICE_TOPUP_UNAVAILABLE_KEYS,
        })
      );
      updateState((s) => ({ ...s, deviceTopupModalOpen: false }));
    } finally {
      updateState((s) => ({ ...s, tariffActionBusy: false }));
    }
  }

  return state;
}
