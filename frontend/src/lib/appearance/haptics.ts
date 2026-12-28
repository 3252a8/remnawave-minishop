/**
 * Telegram haptics of a templated checkout window: a light tick when the
 * customer changes a choice (tariff, period, method, strategy, add-on or
 * amount) and a tap on "Next" and "Pay", as strong as the screen's setting.
 *
 * It does nothing when the screen's haptics are "off", outside Telegram, in
 * the classic window (no template: no level) and in the editor preview,
 * which passes "off". A failing call never reaches the payment.
 */
import { getContext, setContext } from "svelte";
import { telegramHapticFeedback, type TelegramHapticFeedback } from "$lib/webapp/telegramSdk.js";
import type { CheckoutHaptics } from "$lib/checkout/layout.js";

export type CheckoutHapticsFeedback = {
  /** The customer changed a choice. */
  selection(): void;
  /** The customer moves on: "Next" or "Pay". */
  impact(): void;
};

type FeedbackSource = () => TelegramHapticFeedback | null;

const NONE: CheckoutHapticsFeedback = { selection() {}, impact() {} };

/**
 * Feedback for one screen. `level` is read on every call, so a window can
 * pass its resolved setting once and follow later changes.
 */
export function createCheckoutHaptics(
  level: () => CheckoutHaptics | null | undefined,
  source: FeedbackSource = telegramHapticFeedback
): CheckoutHapticsFeedback {
  function feedback(): {
    strength: Exclude<CheckoutHaptics, "off">;
    api: TelegramHapticFeedback;
  } | null {
    const strength = level();
    if (!strength || strength === "off") return null;
    const api = source();
    return api ? { strength, api } : null;
  }
  return {
    selection() {
      const current = feedback();
      try {
        // The client's own tick has one strength, too faint for the strongest level.
        if (current?.strength === "heavy") current.api.impactOccurred?.("light");
        else current?.api.selectionChanged?.();
      } catch {
        // Haptics are a courtesy: never let them break a choice.
      }
    },
    impact() {
      const current = feedback();
      try {
        current?.api.impactOccurred?.(current.strength);
      } catch {
        // Haptics are a courtesy: never let them break a payment.
      }
    },
  };
}

const CONTEXT = Symbol("checkout-haptics");

/** A templated window shares its feedback with the blocks drawn inside it. */
export function provideCheckoutHaptics(haptics: CheckoutHapticsFeedback): void {
  setContext(CONTEXT, haptics);
}

/** The feedback of the window this block is drawn in; none outside a template. */
export function checkoutHaptics(): CheckoutHapticsFeedback {
  return getContext<CheckoutHapticsFeedback | undefined>(CONTEXT) || NONE;
}
