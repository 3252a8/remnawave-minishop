import {
  buildDeviceTopupOptionsPath,
  buildPaymentCancelPath,
  buildPaymentStatusPath,
  buildPaymentsPath,
  buildPlansViewedPath,
  buildSubscriptionPromoQuotePath,
  buildSubscriptionQuotePath,
  buildSubscriptionAutoRenewPath,
  buildSubscriptionReissuePath,
  buildTariffChangeOptionsPath,
  buildTariffChangePath,
  buildTariffChangePaymentPath,
  buildTariffTopupOptionsPath,
} from "./publicApi";
import type {
  WebappBillingAction,
  WebappBillingPlan,
  WebappBillingTarget,
  WebappRecord,
} from "./domainTypes";
import { failedRequestEnvelope, isNetworkFailure } from "./requestErrors";
import type {
  ApiClient,
  DeviceTopupOptionsResponse,
  PaymentCreateResponse,
  PaymentCancelResponse,
  PaymentStatusResponse,
  PlansViewedResponse,
  PostPayload,
  PromoQuoteResponse,
  SubscriptionAutoRenewResponse,
  SubscriptionReissueResponse,
  SubscriptionQuoteResponse,
  TariffChangeOptionsResponse,
  TariffChangePaymentResponse,
  TariffChangeResponse,
  TariffTopupOptionsResponse,
} from "./publicApi";
import type { CheckoutAddonSelection } from "./tariffs";
import { SUBSCRIPTION_DAYS_METHOD, subscriptionDaysQuote } from "./subscriptionDays.js";

type BillingApi = ApiClient["api"];
type BillingPlan = WebappBillingPlan;
type BillingAction = WebappBillingAction;
type BillingTarget = WebappBillingTarget;

export function billingErrorMessage(
  error: unknown,
  t: (key: string) => string,
  fallbackKey = "wa_payment_create_failed"
): string {
  // A rejected 4xx envelope is thrown as is; 5xx and 429 replies arrive as an Error that keeps
  // the envelope in `payload`. Transport failures ("Failed to fetch", "api_request_timeout")
  // have no envelope, so their technical text never reaches the user.
  if (isNetworkFailure(error)) return t("wa_network_error");
  const failure: WebappRecord = failedRequestEnvelope(error);
  if (failure.error === "checkout_email_required") return t("wa_checkout_email_prompt");
  if (failure.error === "subscription_suspended") return t("wa_subscription_suspended");
  if (failure.error === "tariff_switch_required") return t("wa_tariff_switch_required");
  if (failure.error === "entitlement_context_changed")
    return t("wa_purchase_subscription_mismatch");
  if (failure.error === "balance_renewal_cycle_started")
    return t("wa_balance_renewal_cycle_started");
  if (failure.error === "promo_code_new_customers_only") return t("wa_promo_new_customers_only");
  if (
    ["balance_insufficient", "insufficient_user_balance", "insufficient_partner_balance"].includes(
      String(failure.error || "")
    )
  ) {
    return t("wa_balance_quote_changed");
  }
  return fallbackKey === "wa_payment_create_failed" &&
    typeof failure.message === "string" &&
    failure.message
    ? failure.message
    : t(fallbackKey);
}

export type PartnerBalancePaymentOptions = {
  paymentMethod?: string;
  balanceOnly?: boolean;
  balanceSource?: "user" | "partner" | null;
  balanceAutoRenew?: boolean;
  scheduleBalanceRenewal?: boolean;
  usePartnerBalance?: boolean;
  checkoutAddons?: CheckoutAddonSelection;
  payerEmail?: string;
  payerPhone?: string;
  onProviderUnavailable?: (method: string) => void;
};

export type CheckoutPromoOptions = {
  checkoutAddons?: CheckoutAddonSelection;
  paymentMethod?: string;
  updateContextOnly?: boolean;
};

export type BillingActions = {
  fetchTopupOptions(kind: string): Promise<TariffTopupOptionsResponse>;
  fetchDeviceTopupOptions(): Promise<DeviceTopupOptionsResponse>;
  fetchTariffChangeOptions(): Promise<TariffChangeOptionsResponse>;
  notifyPlansViewed(body: PostPayload<"/api/plans/viewed">): Promise<PlansViewedResponse>;
  postPayment(body: PostPayload<"/api/payments">): Promise<PaymentCreateResponse>;
  cancelPayment(paymentId: string | number): Promise<PaymentCancelResponse>;
  fetchPaymentStatus(paymentId: string | number): Promise<PaymentStatusResponse>;
  quotePromo(body: PostPayload<"/api/subscription/quote-promo">): Promise<PromoQuoteResponse>;
  quoteSubscription(
    body: PostPayload<"/api/subscription/quote">
  ): Promise<SubscriptionQuoteResponse>;
  postTariffChange(body: PostPayload<"/api/tariffs/change">): Promise<TariffChangeResponse>;
  postTariffChangePayment(
    body: PostPayload<"/api/tariffs/change-payment">
  ): Promise<TariffChangePaymentResponse>;
  postAutoRenew(
    enabled: boolean,
    creatorCancellationConfirmed?: boolean,
    balanceRenewal?: PostPayload<"/api/subscription/auto-renew">["balance_renewal"]
  ): Promise<SubscriptionAutoRenewResponse>;
  postSubscriptionReissue(): Promise<SubscriptionReissueResponse>;
  planPaymentBody(
    plan: BillingPlan,
    method: string,
    options?: {
      renewHwidDevices?: boolean;
      promoCode?: string | null;
      balanceSource?: "user" | "partner" | null;
      balanceAutoRenew?: boolean;
      usePartnerBalance?: boolean;
      checkoutAddons?: CheckoutAddonSelection;
      payerEmail?: string;
      payerPhone?: string;
    }
  ): PostPayload<"/api/payments">;
  topupPaymentBody(
    plan: BillingPlan,
    method: string,
    fallbackTariffKey?: string | null,
    promoCode?: string | null,
    usePartnerBalance?: boolean,
    balanceSource?: "user" | "partner" | null
  ): PostPayload<"/api/payments">;
  deviceTopupPaymentBody(
    plan: BillingPlan,
    method: string,
    fallbackTariffKey?: string | null,
    promoCode?: string | null,
    usePartnerBalance?: boolean,
    balanceSource?: "user" | "partner" | null
  ): PostPayload<"/api/payments">;
  changePaymentBody(
    action: BillingAction,
    target: BillingTarget,
    method: string,
    usePartnerBalance?: boolean,
    balanceSource?: "user" | "partner" | null
  ): PostPayload<"/api/tariffs/change-payment">;
};

export class TrialCaptchaCancelled extends Error {}

export function createBillingActions({
  api,
  ensureTrialCaptcha = async () => true,
}: {
  api: BillingApi;
  ensureTrialCaptcha?: () => Promise<boolean>;
}): BillingActions {
  async function fetchTopupOptions(kind: string): Promise<TariffTopupOptionsResponse> {
    return api(buildTariffTopupOptionsPath(kind));
  }

  async function fetchDeviceTopupOptions(): Promise<DeviceTopupOptionsResponse> {
    return api(buildDeviceTopupOptionsPath());
  }

  async function fetchTariffChangeOptions(): Promise<TariffChangeOptionsResponse> {
    return api(buildTariffChangeOptionsPath());
  }

  async function notifyPlansViewed(
    body: PostPayload<"/api/plans/viewed">
  ): Promise<PlansViewedResponse> {
    return api(buildPlansViewedPath(), { method: "POST", body: JSON.stringify(body) });
  }

  async function postPayment(body: PostPayload<"/api/payments">): Promise<PaymentCreateResponse> {
    if (body.sale_mode === "trial" && !(await ensureTrialCaptcha()))
      throw new TrialCaptchaCancelled();
    return api(buildPaymentsPath(), { method: "POST", body: JSON.stringify(body) });
  }

  async function cancelPayment(paymentId: string | number): Promise<PaymentCancelResponse> {
    return api(buildPaymentCancelPath(paymentId), { method: "POST" });
  }

  async function fetchPaymentStatus(paymentId: string | number): Promise<PaymentStatusResponse> {
    return api(buildPaymentStatusPath(paymentId));
  }

  async function quotePromo(
    body: PostPayload<"/api/subscription/quote-promo">
  ): Promise<PromoQuoteResponse> {
    return api(buildSubscriptionPromoQuotePath(), { method: "POST", body: JSON.stringify(body) });
  }

  async function quoteSubscription(
    body: PostPayload<"/api/subscription/quote">
  ): Promise<SubscriptionQuoteResponse> {
    return api(buildSubscriptionQuotePath(), { method: "POST", body: JSON.stringify(body) });
  }

  async function postTariffChange(
    body: PostPayload<"/api/tariffs/change">
  ): Promise<TariffChangeResponse> {
    return api(buildTariffChangePath(), { method: "POST", body: JSON.stringify(body) });
  }

  async function postTariffChangePayment(
    body: PostPayload<"/api/tariffs/change-payment">
  ): Promise<TariffChangePaymentResponse> {
    return api(buildTariffChangePaymentPath(), { method: "POST", body: JSON.stringify(body) });
  }

  async function postAutoRenew(
    enabled: boolean,
    creatorCancellationConfirmed = false,
    balanceRenewal?: PostPayload<"/api/subscription/auto-renew">["balance_renewal"]
  ): Promise<SubscriptionAutoRenewResponse> {
    return api(buildSubscriptionAutoRenewPath(), {
      method: "POST",
      body: JSON.stringify({
        enabled: Boolean(enabled),
        ...(creatorCancellationConfirmed ? { creator_cancellation_confirmed: true } : {}),
        ...(balanceRenewal ? { balance_renewal: balanceRenewal } : {}),
      }),
    });
  }

  async function postSubscriptionReissue(): Promise<SubscriptionReissueResponse> {
    return api(buildSubscriptionReissuePath(), {
      method: "POST",
      body: JSON.stringify({}),
    });
  }

  function setOptionalString(body: WebappRecord, key: string, value: unknown) {
    if (value !== null && typeof value !== "undefined" && String(value)) {
      body[key] = String(value);
    }
  }

  function planPaymentBody(
    plan: BillingPlan,
    method: string,
    options: {
      renewHwidDevices?: boolean;
      promoCode?: string | null;
      balanceSource?: "user" | "partner" | null;
      balanceAutoRenew?: boolean;
      usePartnerBalance?: boolean;
      checkoutAddons?: CheckoutAddonSelection;
      payerEmail?: string;
      payerPhone?: string;
    } = {}
  ): PostPayload<"/api/payments"> {
    const hasDeviceCheckoutAddon = Number(options.checkoutAddons?.device_count || 0) > 0;
    const body: WebappRecord = {
      months: plan.duration_days != null ? undefined : plan.months,
      duration_days: plan.duration_days,
      traffic_gb: plan.traffic_gb,
      device_count: plan.device_count,
      renew_hwid_devices: Boolean(options.renewHwidDevices) && !hasDeviceCheckoutAddon,
      balance_source: options.balanceSource || (options.usePartnerBalance ? "partner" : null),
      balance_auto_renew: Boolean(options.balanceAutoRenew),
      use_partner_balance: Boolean(options.usePartnerBalance),
      method,
    };
    setOptionalString(body, "tariff_key", plan.tariff_key);
    setOptionalString(body, "sale_mode", plan.sale_mode);
    setOptionalString(body, "promo_code", options.promoCode);
    if (options.checkoutAddons) {
      body.checkout_addons = options.checkoutAddons;
    }
    setOptionalString(body, "payer_email", options.payerEmail);
    setOptionalString(body, "payer_phone", options.payerPhone);
    return body as PostPayload<"/api/payments">;
  }

  function topupPaymentBody(
    plan: BillingPlan,
    method: string,
    fallbackTariffKey?: string | null,
    promoCode?: string | null,
    usePartnerBalance?: boolean,
    balanceSource?: "user" | "partner" | null
  ): PostPayload<"/api/payments"> {
    const body: WebappRecord = {
      months: plan.duration_days != null ? undefined : plan.months,
      duration_days: plan.duration_days,
      traffic_gb: plan.traffic_gb,
      sale_mode: String(plan.sale_mode || "topup"),
      balance_source: balanceSource || (usePartnerBalance ? "partner" : null),
      use_partner_balance: Boolean(usePartnerBalance),
      method,
    };
    setOptionalString(body, "tariff_key", plan.tariff_key || fallbackTariffKey);
    if (method === SUBSCRIPTION_DAYS_METHOD) {
      delete body.balance_source;
      delete body.use_partner_balance;
      body.quote_token = subscriptionDaysQuote(plan)?.quote_token;
      return body as PostPayload<"/api/payments">;
    }
    setOptionalString(body, "promo_code", promoCode);
    return body as PostPayload<"/api/payments">;
  }

  function deviceTopupPaymentBody(
    plan: BillingPlan,
    method: string,
    fallbackTariffKey?: string | null,
    promoCode?: string | null,
    usePartnerBalance?: boolean,
    balanceSource?: "user" | "partner" | null
  ): PostPayload<"/api/payments"> {
    const body: WebappRecord = {
      months: plan.device_count || plan.months,
      device_count: plan.device_count || plan.months,
      sale_mode: String(plan.sale_mode || "hwid_devices"),
      balance_source: balanceSource || (usePartnerBalance ? "partner" : null),
      use_partner_balance: Boolean(usePartnerBalance),
      method,
    };
    setOptionalString(body, "tariff_key", plan.tariff_key || fallbackTariffKey);
    if (method === SUBSCRIPTION_DAYS_METHOD) {
      delete body.balance_source;
      delete body.use_partner_balance;
      body.quote_token = subscriptionDaysQuote(plan)?.quote_token;
      return body as PostPayload<"/api/payments">;
    }
    setOptionalString(body, "promo_code", promoCode);
    return body as PostPayload<"/api/payments">;
  }

  function changePaymentBody(
    action: BillingAction,
    target: BillingTarget,
    method: string,
    usePartnerBalance?: boolean,
    balanceSource?: "user" | "partner" | null
  ): PostPayload<"/api/tariffs/change-payment"> {
    const withTarget = (body: WebappRecord): PostPayload<"/api/tariffs/change-payment"> => {
      setOptionalString(body, "tariff_key", target.tariff_key);
      return body as PostPayload<"/api/tariffs/change-payment">;
    };

    if (action.mode === "buy_package") {
      return withTarget({
        traffic_gb: action.traffic_gb,
        months: action.traffic_gb,
        sale_mode: "topup",
        balance_source: balanceSource || (usePartnerBalance ? "partner" : null),
        use_partner_balance: Boolean(usePartnerBalance),
        method,
      });
    }
    if (action.mode === "buy_period") {
      return withTarget({
        months: action.duration_days != null ? undefined : action.months,
        duration_days: action.duration_days,
        balance_source: balanceSource || (usePartnerBalance ? "partner" : null),
        use_partner_balance: Boolean(usePartnerBalance),
        method,
      });
    }
    return withTarget({
      method,
      balance_source: balanceSource || (usePartnerBalance ? "partner" : null),
      use_partner_balance: Boolean(usePartnerBalance),
    });
  }

  return {
    fetchTopupOptions,
    fetchDeviceTopupOptions,
    fetchTariffChangeOptions,
    notifyPlansViewed,
    postPayment,
    cancelPayment,
    quotePromo,
    quoteSubscription,
    fetchPaymentStatus,
    postTariffChange,
    postTariffChangePayment,
    postAutoRenew,
    postSubscriptionReissue,
    planPaymentBody,
    topupPaymentBody,
    deviceTopupPaymentBody,
    changePaymentBody,
  };
}
