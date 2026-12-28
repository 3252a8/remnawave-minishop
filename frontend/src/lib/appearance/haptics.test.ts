import { afterEach, describe, expect, it, vi } from "vitest";
import { telegramHapticFeedback, type TelegramHapticFeedback } from "$lib/webapp/telegramSdk.js";
import type { CheckoutHaptics } from "$lib/checkout/layout.js";
import { createCheckoutHaptics } from "./haptics.js";

function fakeFeedback() {
  return {
    impactOccurred: vi.fn(),
    selectionChanged: vi.fn(),
    notificationOccurred: vi.fn(),
  } satisfies TelegramHapticFeedback;
}

afterEach(() => vi.unstubAllGlobals());

describe("checkout haptics", () => {
  it("ticks on a choice and taps on pay with the screen's strength", () => {
    const api = fakeFeedback();
    let level: CheckoutHaptics = "light";
    const haptics = createCheckoutHaptics(
      () => level,
      () => api
    );
    haptics.selection();
    haptics.impact();
    expect(api.selectionChanged).toHaveBeenCalledTimes(1);
    expect(api.impactOccurred).toHaveBeenLastCalledWith("light");
    level = "medium";
    haptics.impact();
    expect(api.impactOccurred).toHaveBeenLastCalledWith("medium");
    level = "heavy";
    haptics.impact();
    expect(api.impactOccurred).toHaveBeenLastCalledWith("heavy");
    haptics.selection();
    expect(api.impactOccurred).toHaveBeenLastCalledWith("light");
    expect(api.selectionChanged).toHaveBeenCalledTimes(1);
    expect(api.notificationOccurred).not.toHaveBeenCalled();
  });

  it.each([["off"], [null], [undefined]] as const)(
    "does nothing when the level is %s (off, classic window, preview)",
    (level) => {
      const api = fakeFeedback();
      const source = vi.fn(() => api);
      const haptics = createCheckoutHaptics(() => level, source);
      haptics.selection();
      haptics.impact();
      expect(api.selectionChanged).not.toHaveBeenCalled();
      expect(api.impactOccurred).not.toHaveBeenCalled();
      expect(source).not.toHaveBeenCalled();
    }
  );

  it("does nothing outside Telegram", () => {
    const haptics = createCheckoutHaptics(
      () => "medium",
      () => null
    );
    expect(() => {
      haptics.selection();
      haptics.impact();
    }).not.toThrow();
  });

  it("never lets a failing client break the payment", () => {
    const haptics = createCheckoutHaptics(
      () => "light",
      () => ({
        impactOccurred: () => {
          throw new Error("WebAppMethodUnsupported");
        },
        selectionChanged: () => {
          throw new Error("WebAppMethodUnsupported");
        },
      })
    );
    expect(() => haptics.selection()).not.toThrow();
    expect(() => haptics.impact()).not.toThrow();
  });
});

describe("telegramHapticFeedback", () => {
  it("is null outside Telegram", () => {
    vi.stubGlobal("window", {});
    expect(telegramHapticFeedback()).toBeNull();
  });

  it("reads the client's haptics", () => {
    const api = fakeFeedback();
    vi.stubGlobal("window", { Telegram: { WebApp: { HapticFeedback: api } } });
    expect(telegramHapticFeedback()).toBe(api);
  });

  it("skips clients older than Bot API 6.1", () => {
    const api = fakeFeedback();
    const isVersionAtLeast = vi.fn((version: string) => version === "6.0");
    vi.stubGlobal("window", {
      Telegram: { WebApp: { HapticFeedback: api, isVersionAtLeast } },
    });
    expect(telegramHapticFeedback()).toBeNull();
    expect(isVersionAtLeast).toHaveBeenCalledWith("6.1");
  });
});
