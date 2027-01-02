import { render } from "svelte/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  clearGiftPendingPayment,
  isTerminalUnpaidPaymentStatus,
  wrapGiftAwareFetchPaymentStatus,
} from "$lib/webapp/appFactories.js";
import { giftState, type GiftView } from "$lib/webapp/gifts.svelte.js";
import { createPaymentPolling, startCheckoutPolling } from "$lib/webapp/paymentPolling.js";
import type { BillingStore } from "$lib/webapp/stores/billingStore.js";
import type { PendingPaymentView, Translate } from "$lib/webapp/types.js";
import GiftBox from "./GiftBox.svelte";
import GiftFeature, { closeGiftDialog, syncGiftPendingPayment } from "./GiftFeature.svelte";

const t: Translate = (key) => key;
const gift = (id: number) =>
  ({ gift_id: id, payment_id: id, status: "ready", tariff_title: "Premium" }) as GiftView;
const pending = (id: number, sale_mode = "subscription|gift") =>
  ({ payment_id: id, sale_mode, payment_url: "https://pay.test/i" }) as PendingPaymentView;

afterEach(() => {
  vi.useRealTimers();
  Object.assign(giftState, {
    token: "",
    open: false,
    enabled: false,
    gifts: [],
    pending: null,
    receiptId: 0,
  });
});

describe("gift pending unlock", () => {
  it("clears pending on expiry or non-gift payment and resets receiptId on close", () => {
    giftState.receiptId = 42;
    syncGiftPendingPayment(giftState, pending(42));
    syncGiftPendingPayment(giftState, null);
    expect([giftState.pending, giftState.receiptId]).toEqual([null, 0]);

    Object.assign(giftState, { open: true, receiptId: 43 });
    syncGiftPendingPayment(giftState, pending(43));
    syncGiftPendingPayment(giftState, pending(99, "subscription"));
    expect([giftState.pending, giftState.receiptId]).toEqual([null, 43]);
    closeGiftDialog(giftState, false);
    expect([giftState.open, giftState.receiptId]).toEqual([false, 0]);
  });

  it("stops polling immediately and clears gift lock on expired/pre_cancelled status", async () => {
    vi.useFakeTimers();
    Object.assign(giftState, { pending: pending(42), receiptId: 42 });
    const rawFetch = vi.fn().mockResolvedValue({ ok: true, status: "expired" });
    const refresh = vi.fn().mockResolvedValue(undefined);
    const polling = createPaymentPolling();
    const fetchStatus = wrapGiftAwareFetchPaymentStatus(rawFetch, polling, refresh);
    startCheckoutPolling(
      polling(42),
      () => fetchStatus(42),
      async () => false
    );
    await vi.advanceTimersByTimeAsync(10_000);
    expect(rawFetch).toHaveBeenCalledTimes(1);
    expect(refresh).toHaveBeenCalledOnce();
    expect([giftState.pending, giftState.receiptId]).toEqual([null, 0]);
    expect(isTerminalUnpaidPaymentStatus({ status: "pre_cancelled" })).toBe(true);
    clearGiftPendingPayment(99);
    expect(giftState.receiptId).toBe(0);
  });

  it("keeps GiftEntry visible without pending and unblocks GiftBox once delivered", () => {
    Object.assign(giftState, { open: true, enabled: true, gifts: [gift(10)], receiptId: 42 });
    const billing = { payBusy: false, resumePendingPayment: vi.fn() } as unknown as BillingStore;
    const dialogHtml = render(GiftFeature, {
      props: {
        api: vi.fn(),
        billing,
        loggedIn: true,
        methods: [],
        pendingPayment: null,
        t,
        termUnitLabel: () => "d",
      },
    }).body;
    expect(dialogHtml).toContain("gift-entry");
    expect(dialogHtml).not.toContain("wa_gift_payment_reopen");

    giftState.pending = pending(42);
    const boxHtml = render(GiftBox, {
      props: { gifts: [gift(42)], copyText: vi.fn(), language: "en", t },
    }).body;
    expect(boxHtml).toContain("Premium");
    expect(boxHtml).not.toContain("wa_gift_payment_pending");
  });
});
