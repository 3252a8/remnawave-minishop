import { withRoutePrefix } from "../../webapp/routes.js";
import { copyTextToClipboard } from "../../webapp/clipboard.js";
import {
  buildAdminPaymentFinalizePath,
  buildAdminPaymentPath,
  buildAdminPaymentReversePath,
  buildAdminPaymentsPath,
  type PostPayload,
  unwrap,
  type ApiClient,
  type GetResponse,
} from "../../webapp/publicApi";
import type { components } from "../../api/openapi.generated";
import { adminErrorMessage, adminLoadErrorMessage } from "../errors.js";
import { createAdminPerfSpan } from "../adminPerfMarks";
import { periodRange, type PeriodFilter } from "../periodFilter";
import { defineRawStateProperty } from "./rawStateProperty";
import {
  fetchAdminQuery,
  invalidateAdminQuery,
  type AdminQueryClient,
  type AdminQueryKey,
} from "./adminQueryCache";

const PAYMENTS_PAGE_SIZE = 25;
const PAYMENTS_QUERY_KEY = ["admin", "payments"] as const;
const PAYMENT_DETAIL_QUERY_KEY = ["admin", "payments", "detail"] as const;
const USERS_QUERY_KEY = ["admin", "users"] as const;

export type PaymentActionMode = "finalize" | "reverse" | null;

export class PaymentActionState {
  mode = $state<PaymentActionMode>(null);
  reason = $state("");
  withoutReason = $state(false);
  confirmPromoConflict = $state(false);
  confirmSubscriptionEndChange = $state(false);
  restorePromoUsage = $state(true);
  refundToBalance = $state(true);
  #trackedPaymentId: number | null = null;

  reset = (): void => {
    this.mode = null;
    this.reason = "";
    this.withoutReason = false;
    this.confirmPromoConflict = false;
    this.confirmSubscriptionEndChange = false;
    this.restorePromoUsage = true;
    this.refundToBalance = true;
  };

  start = (mode: Exclude<PaymentActionMode, null>): void => {
    this.reset();
    this.mode = mode;
  };

  syncPaymentId = (paymentId: number | null): void => {
    if (paymentId === this.#trackedPaymentId) return;
    this.#trackedPaymentId = paymentId;
    this.reset();
  };
}

export function createPaymentActionState(): PaymentActionState {
  return new PaymentActionState();
}

type AdminErrorResponse = { ok?: false; error?: string; message?: string; detail?: string };
type AdminApi = ApiClient["api"];
type ToastFn = (message: string) => void;
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type PaymentsListResponse = GetResponse<"/api/admin/payments">;
type PaymentDetailResponse = GetResponse<"/api/admin/payments/{payment_id}">;
export type PaymentOut = components["schemas"]["PaymentOut"];
export type PaymentDetailOut = components["schemas"]["PaymentDetailOut"];
export type AdminPayment = Partial<PaymentOut> &
  Partial<PaymentDetailOut> & {
    payment_id: number;
  };
export type PaymentsFilters = PeriodFilter & { status: string; provider: string };
export const EMPTY_PAYMENTS_FILTERS: PaymentsFilters = {
  status: "",
  provider: "",
  preset: "",
  from: "",
  until: "",
};
type PaymentsState = {
  payments: PaymentOut[];
  paymentsTotal: number;
  paymentsPage: number;
  paymentsSort: string;
  paymentsSearch: string;
  paymentsFilters: PaymentsFilters;
  /** Money of the whole selection by currency; only paid rows while no status is chosen. */
  paymentsAmounts: Record<string, number>;
  /** Every provider that has payments, for the filter. */
  paymentsProviders: string[];
  reviewReceipts: boolean;
  paymentsLoading: boolean;
  openedPaymentId: number | null;
  openedPayment: AdminPayment | null;
  paymentDetailLoading: boolean;
  paymentActionBusy: boolean;
};
type PaymentOpenOptions = { skipPush?: boolean };
type PaymentsStoreOptions = {
  api: AdminApi;
  onToast?: ToastFn;
  at?: TranslateFn;
  routePrefix?: string;
  queryClient?: AdminQueryClient | null;
};

export async function copyPaymentText(
  text: unknown,
  successMessage: string,
  onToast: ToastFn,
  copy: (value: string) => Promise<boolean> = copyTextToClipboard
): Promise<void> {
  if (text === null || text === undefined || text === "") return;
  const value = String(text);
  let copied: boolean;
  try {
    copied = await copy(value);
  } catch {
    copied = false;
  }
  onToast(copied ? successMessage : value);
}
export type PaymentsStore = PaymentsState & {
  setActive: (section: string) => void;
  loadPayments: (options?: { refresh?: boolean }) => Promise<void>;
  setPage: (page: number) => void;
  setSort: (sort: string) => void;
  setSearch: (search: string) => void;
  setFilters: (filters: Partial<PaymentsFilters>) => void;
  resetFilters: () => void;
  setReviewReceipts: (value: boolean) => void;
  openPayment: (
    paymentOrId: AdminPayment | PaymentOut | number | string,
    opts?: PaymentOpenOptions
  ) => Promise<void>;
  closePayment: (opts?: PaymentOpenOptions) => void;
  finalizePayment: (
    reason: string,
    confirmPromoConflict: boolean,
    confirmSubscriptionEndChange?: boolean
  ) => Promise<boolean>;
  reversePayment: (
    reason: string,
    restorePromoUsage: boolean,
    refundToBalance?: boolean,
    withoutReason?: boolean
  ) => Promise<boolean>;
  copyToClipboard: (text: unknown, successMessage?: string) => void;
};

function isOkResponse<T extends { ok: true }>(response: T | AdminErrorResponse): response is T {
  return response.ok === true;
}

function hasPaymentId(value: unknown): value is AdminPayment | PaymentOut {
  return Boolean(value && typeof value === "object" && "payment_id" in value);
}

class AdminPaymentsError extends Error {
  payload: unknown;

  constructor(message: string, payload: unknown) {
    super(message);
    this.payload = payload;
  }
}

export function createPaymentsStore({
  api,
  onToast = () => {},
  at = (key, _params, fallback) => fallback || key,
  routePrefix = "",
  queryClient = null,
}: PaymentsStoreOptions): PaymentsStore {
  let payments = $state.raw<PaymentOut[]>([]);
  const state = $state<Omit<PaymentsState, "payments">>({
    paymentsTotal: 0,
    paymentsPage: 0,
    paymentsSort: "date_desc",
    paymentsSearch: "",
    paymentsFilters: EMPTY_PAYMENTS_FILTERS,
    paymentsAmounts: {},
    paymentsProviders: [],
    reviewReceipts: false,
    paymentsLoading: false,
    openedPaymentId: null,
    openedPayment: null,
    paymentDetailLoading: false,
    paymentActionBusy: false,
  });
  const store = Object.create(state) as PaymentsStore;
  defineRawStateProperty(store, "payments", {
    get: () => payments,
    set: (value) => {
      payments = value;
    },
  });

  let active = "stats";
  let paymentsRequestSeq = 0;

  function setActive(section: string): void {
    active = section;
  }

  function pushPaymentPath(paymentId: number | null): void {
    if (typeof window === "undefined" || window.location.protocol === "file:") return;
    if (active !== "payments") return;
    const target = withRoutePrefix(
      paymentId ? buildAdminPaymentPath(paymentId) : buildAdminPaymentsPath(),
      routePrefix
    );
    if (window.location.pathname === target) return;
    window.history.pushState(null, "", `${target}${window.location.search}${window.location.hash}`);
  }

  function listParams(): Record<string, string> {
    const { status, provider, ...period } = state.paymentsFilters;
    return {
      page: String(state.paymentsPage),
      page_size: String(PAYMENTS_PAGE_SIZE),
      sort: state.paymentsSort,
      ...(state.paymentsSearch ? { search: state.paymentsSearch } : {}),
      ...(status ? { status } : {}),
      ...(provider ? { provider } : {}),
      ...periodRange(period),
      ...(state.reviewReceipts ? { receipt: "review" } : {}),
    };
  }

  async function requestPayments(params: Record<string, string>): Promise<PaymentsListResponse> {
    const data = await api(buildAdminPaymentsPath(new URLSearchParams(params)));
    if (!isOkResponse(data)) {
      throw new AdminPaymentsError(adminLoadErrorMessage(data, at), data);
    }
    return data;
  }

  function paymentDetailQueryKey(paymentId: number): AdminQueryKey {
    return [
      PAYMENT_DETAIL_QUERY_KEY[0],
      PAYMENT_DETAIL_QUERY_KEY[1],
      PAYMENT_DETAIL_QUERY_KEY[2],
      paymentId,
    ];
  }

  function invalidatePaymentMutationQueries(paymentId: number): void {
    invalidateAdminQuery(queryClient, paymentDetailQueryKey(paymentId));
    invalidateAdminQuery(queryClient, PAYMENTS_QUERY_KEY);
    invalidateAdminQuery(queryClient, USERS_QUERY_KEY);
  }

  function paymentLoadFailedText(): string {
    return at("payment_load_failed", {}, "Failed to load payment");
  }

  async function requestPaymentDetail(paymentId: number): Promise<PaymentDetailResponse> {
    const res = await api(buildAdminPaymentPath(paymentId));
    if (!isOkResponse(res)) {
      throw new AdminPaymentsError(adminLoadErrorMessage(res, at, paymentLoadFailedText()), res);
    }
    return res;
  }

  async function loadPayments({ refresh = false }: { refresh?: boolean } = {}): Promise<void> {
    const requestSeq = ++paymentsRequestSeq;
    state.paymentsLoading = true;
    const params = listParams();
    const perf = createAdminPerfSpan("payments");

    try {
      const data = await fetchAdminQuery({
        queryClient,
        queryKey: [...PAYMENTS_QUERY_KEY, params],
        queryFn: () => requestPayments(params),
        refresh,
      });
      perf.apiResponse();
      const result = unwrap(data);
      if (requestSeq === paymentsRequestSeq) {
        payments = result.payments || [];
        state.paymentsTotal = result.total || 0;
        state.paymentsAmounts = result.amounts || {};
        state.paymentsProviders = result.providers || [];
        perf.stateAssign();
        void perf.renderSettled();
      }
    } catch (error) {
      if (requestSeq !== paymentsRequestSeq) return;
      onToast(adminLoadErrorMessage(error, at));
    } finally {
      if (requestSeq === paymentsRequestSeq) state.paymentsLoading = false;
    }
  }

  function setPage(page: number): void {
    state.paymentsPage = page;
    void loadPayments();
  }

  function setSort(sort: string): void {
    state.paymentsSort = sort;
    state.paymentsPage = 0;
    void loadPayments();
  }

  function setSearch(search: string): void {
    state.paymentsSearch = search.trim();
    state.paymentsPage = 0;
    void loadPayments();
  }

  function setFilters(filters: Partial<PaymentsFilters>): void {
    state.paymentsFilters = { ...state.paymentsFilters, ...filters };
    setPage(0);
  }

  function resetFilters(): void {
    state.reviewReceipts = false;
    setFilters(EMPTY_PAYMENTS_FILTERS);
  }

  let paymentDetailRequestSeq = 0;
  async function openPayment(
    paymentOrId: AdminPayment | PaymentOut | number | string,
    opts: PaymentOpenOptions = {}
  ): Promise<void> {
    const paymentId = hasPaymentId(paymentOrId)
      ? Number(paymentOrId.payment_id)
      : Number(paymentOrId);
    if (!Number.isFinite(paymentId) || paymentId <= 0) return;

    const seq = ++paymentDetailRequestSeq;
    const current = () => seq === paymentDetailRequestSeq && state.openedPaymentId === paymentId;
    state.openedPaymentId = paymentId;
    state.openedPayment = hasPaymentId(paymentOrId)
      ? { ...paymentOrId }
      : state.openedPayment?.payment_id === paymentId
        ? state.openedPayment
        : null;
    state.paymentDetailLoading = true;
    if (!opts.skipPush) pushPaymentPath(paymentId);

    try {
      const res = await fetchAdminQuery({
        queryClient,
        queryKey: paymentDetailQueryKey(paymentId),
        queryFn: () => requestPaymentDetail(paymentId),
      });
      if (!current()) return;
      if (isOkResponse(res)) {
        const result = unwrap(res);
        state.openedPayment = result.payment || state.openedPayment;
      } else {
        onToast(adminLoadErrorMessage(res, at, paymentLoadFailedText()));
        state.openedPaymentId = null;
        state.openedPayment = null;
        if (!opts.skipPush) pushPaymentPath(null);
      }
    } catch (error) {
      if (!current()) return;
      onToast(adminLoadErrorMessage(error, at, paymentLoadFailedText()));
      state.openedPaymentId = null;
      state.openedPayment = null;
      if (!opts.skipPush) pushPaymentPath(null);
    } finally {
      if (current()) state.paymentDetailLoading = false;
    }
  }

  function closePayment(opts: PaymentOpenOptions = {}): void {
    paymentDetailRequestSeq++;
    const wasOpen = Boolean(state.openedPaymentId);
    state.openedPaymentId = null;
    state.openedPayment = null;
    state.paymentDetailLoading = false;
    if (wasOpen && !opts.skipPush) pushPaymentPath(null);
  }

  function acceptActionPayment(payment: PaymentDetailOut): void {
    if (state.openedPaymentId === payment.payment_id) state.openedPayment = payment;
    payments = payments.map((row) =>
      row.payment_id === payment.payment_id ? { ...row, ...payment } : row
    );
  }

  async function finalizePayment(
    reason: string,
    confirmPromoConflict: boolean,
    confirmSubscriptionEndChange = false
  ): Promise<boolean> {
    const paymentId = state.openedPaymentId;
    const seq = paymentDetailRequestSeq;
    if (
      !paymentId ||
      state.openedPayment?.payment_id !== paymentId ||
      state.paymentActionBusy ||
      state.paymentDetailLoading
    )
      return false;
    state.paymentActionBusy = true;
    try {
      const response = await api(buildAdminPaymentFinalizePath(paymentId), {
        method: "POST",
        body: JSON.stringify({
          reason,
          confirm_promo_conflict: confirmPromoConflict,
          confirm_subscription_end_change: confirmSubscriptionEndChange,
        } satisfies PostPayload<"/api/admin/payments/{payment_id}/finalize">),
      });
      if (seq !== paymentDetailRequestSeq) {
        if (isOkResponse(response)) invalidatePaymentMutationQueries(paymentId);
        void loadPayments({ refresh: true });
        return false;
      }
      if (!isOkResponse(response)) {
        onToast(
          adminErrorMessage(
            response,
            at,
            at("error_payment_manual_finalize_failed", {}, "Failed to apply payment")
          )
        );
        return false;
      }
      const result = unwrap(response);
      acceptActionPayment(result.payment);
      invalidatePaymentMutationQueries(paymentId);
      onToast(at("payment_manual_finalize_success", {}, "Payment applied"));
      void loadPayments({ refresh: true });
      return true;
    } catch (error) {
      if (seq !== paymentDetailRequestSeq) return false;
      // 502/503 codes (panel sync, fulfillment unavailable) arrive inside the thrown error.
      onToast(
        adminErrorMessage(
          error,
          at,
          at("error_payment_manual_finalize_failed", {}, "Failed to apply payment")
        )
      );
      return false;
    } finally {
      state.paymentActionBusy = false;
    }
  }

  async function reversePayment(
    reason: string,
    restorePromoUsage: boolean,
    refundToBalance: boolean = true,
    withoutReason: boolean = false
  ): Promise<boolean> {
    const paymentId = state.openedPaymentId;
    const seq = paymentDetailRequestSeq;
    if (
      !paymentId ||
      state.openedPayment?.payment_id !== paymentId ||
      state.paymentActionBusy ||
      state.paymentDetailLoading
    )
      return false;
    state.paymentActionBusy = true;
    try {
      const response = await api(buildAdminPaymentReversePath(paymentId), {
        method: "POST",
        body: JSON.stringify({
          reason,
          without_reason: withoutReason,
          restore_promo_usage: restorePromoUsage,
          refund_to_balance: refundToBalance,
        } satisfies PostPayload<"/api/admin/payments/{payment_id}/reverse">),
      });
      if (seq !== paymentDetailRequestSeq) {
        if (isOkResponse(response)) invalidatePaymentMutationQueries(paymentId);
        void loadPayments({ refresh: true });
        return false;
      }
      if (!isOkResponse(response)) {
        onToast(
          adminErrorMessage(
            response,
            at,
            at("payment_reverse_failed", {}, "Failed to reverse payment")
          )
        );
        return false;
      }
      const result = unwrap(response);
      acceptActionPayment(result.payment);
      invalidatePaymentMutationQueries(paymentId);
      onToast(at("payment_reverse_success", {}, "Payment reversed"));
      void loadPayments({ refresh: true });
      return true;
    } catch (error) {
      if (seq !== paymentDetailRequestSeq) return false;
      // 502/503 codes (panel sync, fulfillment unavailable) arrive inside the thrown error.
      onToast(
        adminErrorMessage(error, at, at("payment_reverse_failed", {}, "Failed to reverse payment"))
      );
      return false;
    } finally {
      state.paymentActionBusy = false;
    }
  }

  function copyToClipboard(text: unknown, successMessage = at("copied", {}, "Copied")): void {
    void copyPaymentText(text, successMessage, onToast);
  }

  return Object.assign(store, {
    setActive,
    loadPayments,
    setPage,
    setSort,
    setSearch,
    setFilters,
    resetFilters,
    setReviewReceipts(value: boolean) {
      state.reviewReceipts = value;
      setPage(0);
    },
    openPayment,
    closePayment,
    finalizePayment,
    reversePayment,
    copyToClipboard,
  });
}
