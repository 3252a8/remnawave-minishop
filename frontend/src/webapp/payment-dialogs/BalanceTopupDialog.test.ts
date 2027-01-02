import { afterEach, describe, expect, it, vi } from "vitest";
import { createBalanceTopupPaymentFlow } from "./BalanceTopupDialog.svelte";

afterEach(() => vi.useRealTimers());

function setup(status: Record<string, unknown> = { ok: true, status: "pending" }) {
  vi.useFakeTimers();
  const deps = {
    fetchPaymentStatus: vi.fn().mockResolvedValue(status),
    t: (key: string) => key,
    openExternalLink: vi.fn(),
    openQaPaymentLink: vi.fn(),
    loadData: vi.fn().mockResolvedValue(undefined),
    showToast: vi.fn(),
    onClearPending: vi.fn(),
    onNotice: vi.fn(),
    onError: vi.fn(),
    onClose: vi.fn(),
  };
  return { ...deps, onPending: vi.fn(), flow: createBalanceTopupPaymentFlow(deps) };
}

const pending = (id: number, url = `https://pay.example.test/${id}`) => ({
  ok: true,
  status: "pending",
  payment_id: id,
  payment_url: url,
});

describe("BalanceTopupDialog payment flow", () => {
  it("shows toast, refreshes balance, and closes on immediate fulfilled outcome", async () => {
    const ctx = setup();
    ctx.loadData.mockRejectedValueOnce(new Error("offline"));
    await ctx.flow.handleResponse({ ok: true, status: "succeeded", payment_id: 11 }, ctx.onPending);
    expect(ctx.showToast).toHaveBeenCalledWith("wa_payment_success");
    expect(ctx.loadData).toHaveBeenCalledOnce();
    expect(ctx.onClose).toHaveBeenCalledOnce();
    expect(ctx.fetchPaymentStatus).not.toHaveBeenCalled();
  });

  it("polls pending payment through finalizing to fulfilled before closing", async () => {
    const ctx = setup();
    ctx.fetchPaymentStatus
      .mockResolvedValueOnce({ ok: true, status: "succeeded_pending_finalization" })
      .mockResolvedValueOnce({ ok: true, status: "succeeded" });
    await ctx.flow.handleResponse(pending(42), ctx.onPending);
    expect(ctx.openExternalLink).toHaveBeenCalledWith("https://pay.example.test/42", "payment");
    expect(ctx.onPending).toHaveBeenCalledWith("https://pay.example.test/42", "42");
    await vi.advanceTimersByTimeAsync(1500);
    expect(ctx.onNotice).toHaveBeenCalledWith("wa_payment_pending_finalization");
    expect(ctx.onClose).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(2000);
    expect(ctx.fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(ctx.showToast).toHaveBeenCalledWith("wa_payment_success");
    expect(ctx.loadData).toHaveBeenCalledOnce();
    expect(ctx.onClose).toHaveBeenCalledOnce();
  });

  it("routes QA links and stops polling on review, failed, or destroy", async () => {
    const review = setup({ ok: true, status: "succeeded_pending_review" });
    await review.flow.handleResponse(pending(77, "/?qa_payment_id=77"), review.onPending);
    expect(review.openQaPaymentLink).toHaveBeenCalledWith("/?qa_payment_id=77");
    expect(review.openExternalLink).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1500);
    expect(review.onNotice).toHaveBeenCalledWith("wa_payment_pending_review");
    expect(review.loadData).toHaveBeenCalledOnce();

    const failed = setup({ ok: true, status: "failed" });
    await failed.flow.handleResponse(pending(88), failed.onPending);
    await vi.advanceTimersByTimeAsync(1500);
    expect(failed.onError).toHaveBeenCalledWith("wa_balance_topup_failed");
    expect(failed.onClose).not.toHaveBeenCalled();

    const stopped = setup();
    await stopped.flow.handleResponse(pending(99), stopped.onPending);
    stopped.flow.destroy();
    await vi.advanceTimersByTimeAsync(5000);
    expect(stopped.fetchPaymentStatus).not.toHaveBeenCalled();
  });
});
