import { afterEach, describe, expect, it, vi } from "vitest";

import type { ApiClient } from "./publicApi";
import { prefetchedOr, startCustomerStartupPrefetch } from "./startupPrefetch";

function fakeClient(responses: Record<string, Promise<unknown>>) {
  const api = vi.fn(
    (path: string, _options: { signal: AbortSignal }) =>
      responses[path] ?? Promise.reject(new Error(path))
  );
  return { client: { api } as unknown as ApiClient, api };
}

const RUNTIME = "/api/extensions/runtime";
const EFFECTS = "/theme-effects";

afterEach(() => {
  vi.useRealTimers();
});

describe("startCustomerStartupPrefetch", () => {
  it("starts the plugin list and the theme check together", () => {
    const { client, api } = fakeClient({});
    startCustomerStartupPrefetch(client, { themeEffects: true });
    expect(api.mock.calls.map(([path]) => path)).toEqual([RUNTIME, EFFECTS]);
  });

  it("leaves the theme check to /me when an administrator may not run effects", async () => {
    const { client, api } = fakeClient({});
    startCustomerStartupPrefetch(client, { themeEffects: false })("42");
    expect(api.mock.calls.map(([path]) => path)).toEqual([RUNTIME]);
    await expect(
      prefetchedOr("theme-effects", "42", new AbortController().signal, async () => "own")
    ).resolves.toBe("own");
  });

  it("hands the response to the account /me returned, once", async () => {
    const { client } = fakeClient({ [RUNTIME]: Promise.resolve({ ok: true, plugins: ["a"] }) });
    startCustomerStartupPrefetch(client, { themeEffects: true })("42");
    const request = vi.fn(async () => ({ ok: true, plugins: ["fresh"] }));
    const signal = new AbortController().signal;

    await expect(prefetchedOr("extensions-runtime", "42", signal, request)).resolves.toEqual({
      ok: true,
      plugins: ["a"],
    });
    expect(request).not.toHaveBeenCalled();
    await expect(prefetchedOr("extensions-runtime", "42", signal, request)).resolves.toEqual({
      ok: true,
      plugins: ["fresh"],
    });
  });

  it("never serves another account or an unassigned prefetch", async () => {
    const { client } = fakeClient({ [EFFECTS]: Promise.resolve({ ok: true, effect: null }) });
    const assign = startCustomerStartupPrefetch(client, { themeEffects: true });
    const request = vi.fn(async () => "own");
    const signal = new AbortController().signal;

    await expect(prefetchedOr("theme-effects", "42", signal, request)).resolves.toBe("own");
    startCustomerStartupPrefetch(client, { themeEffects: true })("7");
    assign("42");
    await expect(prefetchedOr("theme-effects", "42", signal, request)).resolves.toBe("own");
  });

  it("re-checks when the consumer comes too late", async () => {
    vi.useFakeTimers();
    const { client } = fakeClient({ [RUNTIME]: Promise.resolve("old") });
    startCustomerStartupPrefetch(client, { themeEffects: true })("42");
    vi.advanceTimersByTime(16_000);
    await expect(
      prefetchedOr("extensions-runtime", "42", new AbortController().signal, async () => "new")
    ).resolves.toBe("new");
  });

  it("falls back to its own request when the prefetch failed", async () => {
    const { client } = fakeClient({ [RUNTIME]: Promise.reject(new Error("503")) });
    startCustomerStartupPrefetch(client, { themeEffects: true })("42");
    await expect(
      prefetchedOr("extensions-runtime", "42", new AbortController().signal, async () => "retry")
    ).resolves.toBe("retry");
  });

  it("retries an unsuccessful response envelope", async () => {
    const { client } = fakeClient({
      [RUNTIME]: Promise.resolve({ ok: false, error: "access_denied" }),
    });
    startCustomerStartupPrefetch(client, { themeEffects: false })("42");
    await expect(
      prefetchedOr("extensions-runtime", "42", new AbortController().signal, async () => "retry")
    ).resolves.toBe("retry");
  });

  it("drops a prefetched result after the session changes for the same account", async () => {
    const { client } = fakeClient({ [RUNTIME]: Promise.resolve({ ok: true }) });
    let session = "first";
    startCustomerStartupPrefetch(client, {
      themeEffects: false,
      sessionKey: () => session,
    })("42");
    session = "second";
    await expect(
      prefetchedOr("extensions-runtime", "42", new AbortController().signal, async () => "new")
    ).resolves.toBe("new");
  });

  it("gives up a hanging prefetch with the consumer's abort", async () => {
    const { client, api } = fakeClient({ [RUNTIME]: new Promise(() => undefined) });
    startCustomerStartupPrefetch(client, { themeEffects: true })("42");
    const controller = new AbortController();
    const request = vi.fn(async () => "never");
    const pending = prefetchedOr("extensions-runtime", "42", controller.signal, request);
    controller.abort(new DOMException("timeout", "AbortError"));
    await expect(pending).rejects.toThrow("timeout");
    expect(request).not.toHaveBeenCalled();
    expect(api.mock.calls[0][1].signal.aborted).toBe(true);
  });
});
