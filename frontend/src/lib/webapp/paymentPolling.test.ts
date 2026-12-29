import { afterEach, describe, expect, it, vi } from "vitest";

import { createActivationWatcher } from "./activationWatcher";
import { createPaymentPolling } from "./paymentPolling";
import { buildPaymentStatusPath, createApiClient } from "./publicApi";
import { makeBillingStore } from "./stores/billingStoreTestSupport";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function setup() {
  vi.useFakeTimers();
  vi.stubGlobal("window", globalThis);
  const fetchPaymentStatus = vi.fn().mockResolvedValue({ ok: true, status: "pending" });
  let account = "42";
  let pending = true;
  const paymentPolling = createPaymentPolling(() => account);
  const clearPending = vi.fn(() => {
    pending = false;
  });
  const onSubscriptionActivated = vi.fn(() => clearPending());
  const { store, billing, deps } = makeBillingStore({
    billing: { fetchPaymentStatus, paymentPolling },
    onSubscriptionActivated,
    onPaymentCanceled: (id: string | number) => watcher.cancel(id),
    onPaymentReview: clearPending,
  });
  const showDialog = vi.fn(async () => true);
  const watcher = createActivationWatcher({
    activationHandoff: {
      clearPending,
      hasPending: () => pending,
      read: () => ({ pending: { paymentId: "17" } }),
    },
    billing,
    canRefreshOnResume: () => true,
    getData: () => ({}),
    loadData: deps.loadData,
    maybeShowActivationSuccessDialog: showDialog,
    shouldWatch: () => true,
  });
  const open = () =>
    store.resumePendingPayment({
      payment_url: "https://example.test/pay",
      payment_id: 17,
      sale_mode: "subscription",
    } as Parameters<typeof store.resumePendingPayment>[0]);
  return {
    watcher,
    paymentPolling,
    cancel: (paymentId: number, ok = true) => {
      billing.cancelPayment.mockResolvedValueOnce({ ok });
      return store.cancelPendingPayment({
        payment_id: paymentId,
        promo_code: "SAVE",
      } as Parameters<typeof store.cancelPendingPayment>[0]);
    },
    fetchPaymentStatus,
    open,
    clearPending,
    showDialog,
    onSubscriptionActivated,
    deps,
    switchUser: () => {
      account = "7";
    },
  };
}

describe("payment polling", () => {
  it("drops the old session's response before the profile changes and restores the handoff on login", async () => {
    const {
      watcher,
      paymentPolling,
      fetchPaymentStatus,
      open,
      onSubscriptionActivated,
      showDialog,
    } = setup();
    let finish!: (payload: unknown) => void;
    fetchPaymentStatus
      .mockReturnValueOnce(
        new Promise((resolve) => {
          finish = resolve;
        })
      )
      .mockResolvedValueOnce({ ok: true, status: "succeeded" });
    await open();
    watcher.start();
    await vi.advanceTimersByTimeAsync(1500);
    watcher.stop();
    paymentPolling.reset();
    finish({ ok: true, status: "succeeded" });
    await vi.advanceTimersByTimeAsync(3000);
    expect(onSubscriptionActivated).not.toHaveBeenCalled();
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    watcher.start();
    await vi.advanceTimersByTimeAsync(2000);
    expect(showDialog).toHaveBeenCalledOnce();
  });

  it.each([false, true])(
    "handles a paid Telegram top-up exactly once (devices=%s)",
    async (devices) => {
      vi.useFakeTimers();
      vi.stubGlobal("window", globalThis);
      const { store, billing, deps } = makeBillingStore({
        tg: { openInvoice: (_url: string, callback: (status: string) => void) => callback("paid") },
      });
      billing.postPayment.mockResolvedValue({
        ok: true,
        action: "open_invoice",
        payment_id: 17,
        payment_url: "https://t.me/$invoice",
      });
      billing.fetchPaymentStatus
        .mockResolvedValueOnce({ ok: true, status: "succeeded_pending_finalization" })
        .mockResolvedValue({ ok: true, status: "succeeded" });
      store.update((state) => ({
        ...state,
        selectedMethod: "stars",
        selectedTopupPlan: { id: "traffic", traffic_gb: 10 },
        selectedDeviceTopupPlan: { id: "devices", device_count: 1 },
      }));
      if (devices) await store.createDeviceTopupPayment();
      else await store.createTopupPayment();
      await vi.advanceTimersByTimeAsync(2000);
      expect(billing.fetchPaymentStatus).toHaveBeenCalledWith(17);
      expect(deps.loadData).not.toHaveBeenCalled();
      expect(deps.showToast).not.toHaveBeenCalledWith("wa_payment_success");
      await vi.advanceTimersByTimeAsync(5000);
      expect(billing.fetchPaymentStatus).toHaveBeenCalledTimes(2);
      expect(deps.loadData).toHaveBeenCalledOnce();
      expect(
        deps.showToast.mock.calls.filter(([key]) => key === "wa_payment_success")
      ).toHaveLength(1);
    }
  );

  it.each([
    [17, true, true],
    [17, false, false],
    [18, true, false],
  ] as const)(
    "cancels only the matching confirmed invoice (id=%i, ok=%s)",
    async (id, ok, stopped) => {
      const { watcher, cancel, open, clearPending, fetchPaymentStatus, onSubscriptionActivated } =
        setup();
      let finish!: (payload: unknown) => void;
      fetchPaymentStatus.mockReturnValueOnce(
        new Promise((resolve) => {
          finish = resolve;
        })
      );
      await open();
      watcher.start();
      await vi.advanceTimersByTimeAsync(1500);
      await cancel(id, ok);
      expect(clearPending).toHaveBeenCalledTimes(stopped ? 1 : 0);
      finish({ ok: true, status: "succeeded" });
      await vi.advanceTimersByTimeAsync(5000);
      expect(onSubscriptionActivated).toHaveBeenCalledTimes(stopped ? 0 : 1);
      expect(fetchPaymentStatus).toHaveBeenCalledOnce();
      expect(vi.getTimerCount()).toBe(0);
    }
  );

  it("uses one request per interval with checkout and the stored handoff both active", async () => {
    const { watcher, fetchPaymentStatus, open } = setup();
    await open();
    watcher.start();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(30);
  });

  it("checks on return, even before the first tick, with one completion and profile reload", async () => {
    const { watcher, fetchPaymentStatus, open, onSubscriptionActivated, showDialog, deps } =
      setup();
    await open();
    deps.loadData.mockClear();
    watcher.start();
    fetchPaymentStatus
      .mockResolvedValueOnce({ ok: true, status: "succeeded_pending_finalization" })
      .mockResolvedValueOnce({ ok: true, status: "succeeded" });
    await watcher.refreshOnResume();
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(1999);
    await watcher.refreshOnResume();
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(onSubscriptionActivated).toHaveBeenCalledOnce();
    expect(showDialog).not.toHaveBeenCalled();
    expect(deps.loadData).toHaveBeenCalledOnce();
    await open();
    await vi.advanceTimersByTimeAsync(5000);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(onSubscriptionActivated).toHaveBeenCalledOnce();
  });

  it("bounds completed history and never carries success over to another account", () => {
    let owner = "one";
    const check = createPaymentPolling(() => owner);
    const first = check(1);
    first.succeeded = true;
    for (let id = 2; id <= 50; id += 1) check(id).succeeded = true;
    expect(first.current()).toBe(false);
    expect(check("50").succeeded).toBe(true);
    owner = "two";
    expect(check(50).succeeded).toBe(false);
  });

  it("lets a restored handoff resume after a 429 without another request during retry_after", async () => {
    const { watcher, fetchPaymentStatus, showDialog } = setup();
    fetchPaymentStatus
      .mockRejectedValueOnce(
        Object.assign(new Error(), {
          status: 429,
          payload: { retry_after: 12 },
        })
      )
      .mockResolvedValueOnce({ ok: true, status: "succeeded" });
    await watcher.refreshOnResume();
    await vi.advanceTimersByTimeAsync(5000);
    await watcher.refreshOnResume();
    await vi.advanceTimersByTimeAsync(6999);
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(showDialog).toHaveBeenCalledOnce();
  });

  it("honors a header-only Retry-After despite closing and reopening the same invoice", async () => {
    const { watcher, fetchPaymentStatus, open, clearPending } = setup();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("", {
          status: 503,
          headers: { "Retry-After": "9" },
        })
      )
    );
    fetchPaymentStatus
      .mockImplementationOnce(() => createApiClient().api(buildPaymentStatusPath(17)))
      .mockResolvedValueOnce({ ok: true, status: "succeeded_pending_review" });
    await open();
    await watcher.refreshOnResume();
    await vi.advanceTimersByTimeAsync(3000);
    await open();
    await watcher.refreshOnResume();
    await vi.advanceTimersByTimeAsync(5999);
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(clearPending).toHaveBeenCalledOnce();
  });

  it("resumes a restored handoff hidden during a check and discards the stale result", async () => {
    const { watcher, fetchPaymentStatus, showDialog, clearPending } = setup();
    let finish!: (payload: unknown) => void;
    fetchPaymentStatus
      .mockReturnValueOnce(
        new Promise((resolve) => {
          finish = resolve;
        })
      )
      .mockResolvedValueOnce({ ok: true, status: "succeeded" });
    watcher.start();
    await vi.advanceTimersByTimeAsync(2000);
    watcher.stop();
    await watcher.refreshOnResume();
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    finish({ ok: true, status: "succeeded_pending_review" });
    await vi.advanceTimersByTimeAsync(2000);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(clearPending).not.toHaveBeenCalled();
    expect(showDialog).toHaveBeenCalledOnce();
  });

  it("ignores an old account's in-flight result and immediately checks for the next one", async () => {
    const { fetchPaymentStatus, open, switchUser, onSubscriptionActivated } = setup();
    let finish!: (payload: unknown) => void;
    fetchPaymentStatus.mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve;
      })
    );
    await open();
    await vi.advanceTimersByTimeAsync(5000);
    expect(fetchPaymentStatus).toHaveBeenCalledOnce();
    switchUser();
    finish({ ok: true, status: "succeeded" });
    await vi.advanceTimersByTimeAsync(0);
    expect(onSubscriptionActivated).not.toHaveBeenCalled();
    await open();
    await vi.advanceTimersByTimeAsync(1500);
    expect(fetchPaymentStatus).toHaveBeenCalledTimes(2);
  });
});
