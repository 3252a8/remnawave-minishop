import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createScreenHold, SCREEN_HOLD_MS } from "./screenHold.svelte";

describe("screen hold", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("switches at once to a screen that can be drawn", () => {
    const hold = createScreenHold("home");
    hold.request("settings", true);
    expect(hold.current).toBe("settings");
  });

  it("keeps the previous screen until the next one is ready", () => {
    const hold = createScreenHold("home");
    hold.request("support", false);
    vi.advanceTimersByTime(SCREEN_HOLD_MS - 1);
    expect(hold.current).toBe("home");

    hold.request("support", true);
    expect(hold.current).toBe("support");
    vi.advanceTimersByTime(SCREEN_HOLD_MS);
    expect(hold.current).toBe("support");
  });

  it("hands over to the loading screen once the hold runs out", () => {
    const hold = createScreenHold("home");
    hold.request("support", false);
    // A repeated request for the same screen does not restart the hold.
    vi.advanceTimersByTime(SCREEN_HOLD_MS / 2);
    hold.request("support", false);
    vi.advanceTimersByTime(SCREEN_HOLD_MS / 2);
    expect(hold.current).toBe("support");
  });

  it("follows the latest request and drops an abandoned one", () => {
    const hold = createScreenHold("home");
    hold.request("support", false);
    hold.request("home", true);
    vi.advanceTimersByTime(SCREEN_HOLD_MS);
    expect(hold.current).toBe("home");

    hold.request("status", false);
    hold.request("invite", false);
    vi.advanceTimersByTime(SCREEN_HOLD_MS - 1);
    expect(hold.current).toBe("home");
    vi.advanceTimersByTime(1);
    expect(hold.current).toBe("invite");
  });

  it("starts on a screen that is still loading when there is nothing to keep", () => {
    const hold = createScreenHold("support");
    hold.request("support", false);
    expect(hold.current).toBe("support");
  });

  it("stops a pending switch when disposed", () => {
    const hold = createScreenHold("home");
    hold.request("support", false);
    hold.dispose();
    vi.advanceTimersByTime(SCREEN_HOLD_MS);
    expect(hold.current).toBe("home");
  });
});
