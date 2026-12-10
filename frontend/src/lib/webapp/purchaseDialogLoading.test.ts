import { describe, expect, it, vi } from "vitest";

import type { ApiClient } from "./publicApi";
import { requestDialogBalance } from "./purchaseDialogLoading.svelte";

function fakeApi(reply: Promise<unknown>) {
  const api = vi.fn((_path: string, _options: RequestInit) => reply);
  return { api: api as unknown as ApiClient["api"], calls: api };
}

describe("requestDialogBalance", () => {
  it("uses a single background request even when the balance is slow", async () => {
    let reply = (_value: unknown) => {};
    const answer = new Promise<unknown>((resolve) => {
      reply = resolve;
    });
    const balance = { ok: true, currency: "RUB", sources: [] };
    const { api, calls } = fakeApi(answer);
    const settle = vi.fn();
    requestDialogBalance(api, settle);
    expect(settle).not.toHaveBeenCalled();
    reply(balance);
    await vi.waitFor(() => expect(settle).toHaveBeenCalledExactlyOnceWith(balance));
    expect(calls).toHaveBeenCalledTimes(1);
    expect(calls).toHaveBeenCalledWith("/balance", expect.objectContaining({ background: true }));
  });

  it("settles to an empty balance on an error response", async () => {
    const settle = vi.fn();
    requestDialogBalance(fakeApi(Promise.resolve({ ok: false })).api, settle);
    await vi.waitFor(() => expect(settle).toHaveBeenCalledExactlyOnceWith(null));
  });

  it("aborts the request and ignores its result when the dialog closes", async () => {
    const { api, calls } = fakeApi(Promise.resolve({ ok: true }));
    const settle = vi.fn();
    const cancel = requestDialogBalance(api, settle);
    cancel();
    await Promise.resolve();
    expect(calls.mock.calls[0][1].signal?.aborted).toBe(true);
    expect(settle).not.toHaveBeenCalled();
  });
});
