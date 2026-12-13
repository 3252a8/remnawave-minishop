import { afterEach, describe, expect, it, vi } from "vitest";

import { dismissalsRetryDelay, loadHomeBannerDismissals } from "./homeBannerDismissals.svelte";
import type { ApiClient } from "./publicApi";

afterEach(() => {
  vi.useRealTimers();
});

function apiMock(...replies: Array<() => Promise<unknown>>) {
  const request = vi.fn(() => (replies.shift() ?? (() => new Promise(() => {})))());
  return { request, api: request as unknown as ApiClient["api"] };
}

describe("home banner dismissals", () => {
  it("keeps dismissed banners hidden after a failed read and retries", async () => {
    vi.useFakeTimers();
    const { request, api } = apiMock(
      () => Promise.reject(new TypeError("Failed to fetch")),
      () => Promise.reject(Object.assign(new Error("service_unavailable"), { status: 503 })),
      () => Promise.resolve({ ok: true, dismissed: ["announcement:7"] })
    );
    const onLoaded = vi.fn();

    loadHomeBannerDismissals(api, onLoaded);
    await vi.advanceTimersByTimeAsync(0);
    expect(onLoaded).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(dismissalsRetryDelay(0));
    expect(request).toHaveBeenCalledTimes(2);
    expect(onLoaded).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(dismissalsRetryDelay(1));
    expect(request).toHaveBeenCalledTimes(3);
    expect(onLoaded).toHaveBeenCalledWith(["announcement:7"]);
  });

  it("treats a rejected envelope as a failed read", async () => {
    vi.useFakeTimers();
    const { request, api } = apiMock(() => Promise.resolve({ ok: false, error: "auth_required" }));
    const onLoaded = vi.fn();

    loadHomeBannerDismissals(api, onLoaded);
    await vi.advanceTimersByTimeAsync(0);
    expect(onLoaded).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(dismissalsRetryDelay(0));
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("stops retrying once the screen is gone", async () => {
    vi.useFakeTimers();
    const { request, api } = apiMock(() => Promise.reject(new TypeError("Failed to fetch")));

    const stop = loadHomeBannerDismissals(api, vi.fn());
    await vi.advanceTimersByTimeAsync(0);
    stop();
    await vi.advanceTimersByTimeAsync(dismissalsRetryDelay(5));
    expect(request).toHaveBeenCalledTimes(1);
  });

  it("backs off up to a minute", () => {
    expect(dismissalsRetryDelay(0)).toBe(2_000);
    expect(dismissalsRetryDelay(2)).toBe(8_000);
    expect(dismissalsRetryDelay(10)).toBe(60_000);
  });
});
