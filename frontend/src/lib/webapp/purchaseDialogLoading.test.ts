import { afterEach, describe, expect, it, vi } from "vitest";

import type { ApiClient } from "./publicApi";
import { DIALOG_BALANCE_WAIT_MS, requestDialogBalance } from "./purchaseDialogLoading.svelte";

function fakeApi(reply: Promise<unknown>) {
  const api = vi.fn(() => reply);
  return { api: api as unknown as ApiClient["api"], calls: api };
}

afterEach(() => {
  vi.useRealTimers();
});

describe("requestDialogBalance", () => {
  it("hands the balance to the dialog", async () => {
    const balance = { ok: true, currency: "RUB", sources: [] };
    const { api, calls } = fakeApi(Promise.resolve(balance));
    const settle = vi.fn();
    requestDialogBalance(api, settle);
    await vi.waitFor(() => expect(settle).toHaveBeenCalledWith(balance));
    expect(calls).toHaveBeenCalledWith("/balance");
  });

  it("leaves a failed balance to the balance block", async () => {
    const settle = vi.fn();
    requestDialogBalance(fakeApi(Promise.reject(new Error("503"))).api, settle);
    await vi.waitFor(() => expect(settle).toHaveBeenCalledWith(undefined));
  });

  it("stops waiting for a slow balance and ignores its late answer", async () => {
    vi.useFakeTimers();
    let answer: (value: unknown) => void = () => undefined;
    const settle = vi.fn();
    requestDialogBalance(fakeApi(new Promise((resolve) => (answer = resolve))).api, settle);
    await vi.advanceTimersByTimeAsync(DIALOG_BALANCE_WAIT_MS);
    expect(settle).toHaveBeenCalledExactlyOnceWith(undefined);
    answer({ ok: true });
    await vi.advanceTimersByTimeAsync(0);
    expect(settle).toHaveBeenCalledOnce();
  });

  it("settles nothing after the dialog closed", async () => {
    const settle = vi.fn();
    const cancel = requestDialogBalance(fakeApi(Promise.resolve({ ok: true })).api, settle);
    cancel();
    await Promise.resolve();
    await Promise.resolve();
    expect(settle).not.toHaveBeenCalled();
  });
});
