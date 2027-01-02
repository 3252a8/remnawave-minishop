import { QueryClient } from "@tanstack/svelte-query";
import { describe, expect, it, vi } from "vitest";

import {
  copyPaymentText,
  createPaymentActionState,
  createPaymentsStore,
} from "./paymentsStore.svelte";

describe("payment clipboard", () => {
  it("reports a copied value and exposes the value when copying is unavailable", async () => {
    const onToast = vi.fn();
    const copy = vi.fn().mockResolvedValueOnce(true).mockResolvedValueOnce(false);

    await copyPaymentText(710024, "Copied", onToast, copy);
    await copyPaymentText("provider-ref", "Copied", onToast, copy);

    expect(copy).toHaveBeenNthCalledWith(1, "710024");
    expect(copy).toHaveBeenNthCalledWith(2, "provider-ref");
    expect(onToast).toHaveBeenNthCalledWith(1, "Copied");
    expect(onToast).toHaveBeenNthCalledWith(2, "provider-ref");
  });
});

describe("paymentsStore sorting", () => {
  it("keeps the receipt filter on page changes and clears it independently of search", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true, payments: [], total: 0 });
    const store = createPaymentsStore({ api: api as never });
    store.setReviewReceipts(true);
    store.setPage(2);
    expect(api.mock.calls[1][0]).toContain("receipt=review");
    store.setReviewReceipts(false);
    expect(store.paymentsPage).toBe(0);
    expect(api.mock.calls[2][0]).not.toContain("receipt=");
  });
  it("keeps a normalized search while paging and sorting and resets the page for a new user", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true, payments: [], total: 0 });
    const store = createPaymentsStore({ api: api as never });
    store.setSearch("  alice@example.com  ");
    await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(1));
    store.setPage(2);
    await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(2));
    expect(api.mock.calls[1][0]).toContain(
      "page=2&page_size=25&sort=date_desc&search=alice%40example.com"
    );
    store.setSort("amount_asc");
    await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(3));
    expect(api.mock.calls[2][0]).toContain(
      "page=0&page_size=25&sort=amount_asc&search=alice%40example.com"
    );
    store.setSearch("");
    await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(4));
    expect(api.mock.calls[3][0]).not.toContain("search=");
    expect(store.paymentsPage).toBe(0);
  });

  it("requests the selected server sort and returns to the first page", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      payments: [],
      total: 0,
      page: 0,
      page_size: 25,
    });
    const store = createPaymentsStore({ api: api as never });

    store.setPage(3);
    await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(1));
    store.setSort("amount_asc");

    await vi.waitFor(() =>
      expect(api).toHaveBeenLastCalledWith("/admin/payments?page=0&page_size=25&sort=amount_asc")
    );
    expect(store.paymentsPage).toBe(0);
    expect(store.paymentsSort).toBe("amount_asc");
  });

  it("sends the filters with every page and keeps the totals of the selection", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      payments: [],
      total: 60,
      amounts: { RUB: 300.3 },
      providers: ["stars", "wata"],
      page: 0,
      page_size: 25,
    });
    const store = createPaymentsStore({ api: api as never });
    const lastQuery = () =>
      Object.fromEntries(new URL(api.mock.lastCall?.[0], "http://local").searchParams);

    store.setFilters({ status: "paid", provider: "wata", preset: "custom", from: "2026-03-01" });
    await vi.waitFor(() => expect(store.paymentsTotal).toBe(60));
    expect(store.paymentsAmounts).toEqual({ RUB: 300.3 });
    expect(store.paymentsProviders).toEqual(["stars", "wata"]);

    store.setPage(1);
    expect(lastQuery()).toEqual({
      page: "1",
      page_size: "25",
      sort: "date_desc",
      status: "paid",
      provider: "wata",
      start: new Date(2026, 2, 1).toISOString(),
    });

    store.setReviewReceipts(true);
    store.resetFilters();
    expect(lastQuery()).toEqual({ page: "0", page_size: "25", sort: "date_desc" });
    expect(store.reviewReceipts).toBe(false);
  });
});

describe("paymentsStore actions", () => {
  function serviceError(status: number, error: string): Error {
    return Object.assign(new Error("service_unavailable"), {
      status,
      payload: { ok: false, error },
    });
  }

  it("shows the translated code that a 5xx apply or reverse carries", async () => {
    const onToast = vi.fn();
    const api = vi.fn(async (path: string) => {
      if (path.endsWith("/reverse")) throw serviceError(502, "payment_reversal_panel_failed");
      if (path.endsWith("/finalize")) throw serviceError(503, "payment_fulfillment_unavailable");
      return { ok: true, payment: { payment_id: 5 } };
    });
    const store = createPaymentsStore({ api: api as never, onToast, at: (key) => key });
    await store.openPayment(5, { skipPush: true });

    await expect(store.reversePayment("reason", false)).resolves.toBe(false);
    expect(onToast).toHaveBeenLastCalledWith("error_payment_reversal_panel_failed");
    await expect(store.finalizePayment("reason", false)).resolves.toBe(false);
    expect(onToast).toHaveBeenLastCalledWith("error_payment_fulfillment_unavailable");
    expect(onToast).not.toHaveBeenCalledWith("service_unavailable");
  });

  it("falls back to a translated message for a rejected action without a code", async () => {
    const onToast = vi.fn();
    const api = vi.fn(async (path: string) =>
      path.endsWith("/reverse") ? { ok: false } : { ok: true, payment: { payment_id: 5 } }
    );
    const at = (key: string) => `translated:${key}`;
    const store = createPaymentsStore({ api: api as never, onToast, at });
    await store.openPayment(5, { skipPush: true });

    await expect(store.reversePayment("reason", false)).resolves.toBe(false);
    expect(onToast).toHaveBeenLastCalledWith("translated:payment_reverse_failed");
  });
});

it("ignores an older payment response after switching cards", async () => {
  let finish!: (value: unknown) => void;
  const pending = new Promise((resolve) => {
    finish = resolve;
  });
  const api = vi
    .fn()
    .mockReturnValueOnce(pending)
    .mockResolvedValue({ ok: true, payment: { payment_id: 72 } });
  const store = createPaymentsStore({ api: api as never });
  const first = store.openPayment(71, { skipPush: true });
  await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(1));
  expect(await store.reversePayment("wrong", false)).toBe(false);
  await store.openPayment(72, { skipPush: true });
  finish({ ok: true, payment: { payment_id: 71 } });
  await first;
  expect(store.openedPayment?.payment_id).toBe(72);
  expect(store.paymentDetailLoading).toBe(false);
});

describe("payment mutation cache invalidation and modal action reset", () => {
  it("invalidates detail, list, and user caches on finalize/reverse and skips on failure", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    const keys = [
      ["admin", "payments", "detail", 42],
      ["admin", "payments"],
      ["admin", "users"],
    ];
    let status = "failed";
    const api = vi.fn(async (path: string) => {
      if (path === "/admin/payments/42/finalize") status = "succeeded";
      else if (path === "/admin/payments/42/reverse") status = "reversed";
      else if (path === "/admin/payments/43/finalize") return { ok: false };
      else if (path.startsWith("/admin/payments/"))
        return { ok: true, payment: { payment_id: Number(path.split("/").pop()), status } };
      else return { ok: true, payments: [], total: 0 };
      return { ok: true, payment: { payment_id: 42, status } };
    });
    const store = createPaymentsStore({ api: api as never, queryClient });

    await store.openPayment(42, { skipPush: true });
    for (const [run, expected] of [
      [() => store.finalizePayment("verified", false), "succeeded"],
      [() => store.reversePayment("mistake", true), "reversed"],
    ] as const) {
      invalidateSpy.mockClear();
      expect(await run()).toBe(true);
      for (const queryKey of keys) expect(invalidateSpy).toHaveBeenCalledWith({ queryKey });
      store.closePayment({ skipPush: true });
      await store.openPayment(42, { skipPush: true });
      expect(store.openedPayment?.status).toBe(expected);
    }

    invalidateSpy.mockClear();
    await store.openPayment(43, { skipPush: true });
    expect(await store.finalizePayment("verified", false)).toBe(false);
    expect(invalidateSpy).not.toHaveBeenCalled();
    queryClient.clear();
  });

  it("resets armed finalize/reverse state, reason, and checkboxes on payment switch or close", () => {
    const action = createPaymentActionState();
    const defaults = {
      mode: null,
      reason: "",
      withoutReason: false,
      confirmPromoConflict: false,
      confirmSubscriptionEndChange: false,
      restorePromoUsage: true,
      refundToBalance: true,
    };
    const dirty = {
      reason: "manual override",
      withoutReason: true,
      confirmPromoConflict: true,
      confirmSubscriptionEndChange: true,
      restorePromoUsage: false,
      refundToBalance: false,
    };
    action.syncPaymentId(42);
    action.start("finalize");
    Object.assign(action, dirty);
    action.syncPaymentId(42);
    expect(action.mode).toBe("finalize");
    action.syncPaymentId(99);
    expect(action).toMatchObject(defaults);

    action.start("reverse");
    Object.assign(action, dirty);
    action.reset();
    expect(action).toMatchObject(defaults);
  });
});
