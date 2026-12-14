/**
 * How the payment method tiles are laid out. Up to four methods are big tiles;
 * with more, big ones would push the promo code and the sum far down, so they
 * become one-line tiles two in a row.
 */
import { TELEGRAM_STARS_MINI_APP_REQUIRED } from "$lib/webapp/tariffs.js";
import type { PaymentMethod } from "$lib/webapp/types.js";

export const MAX_BIG_TILES = 4;

/** Locked whatever is chosen in this window: Telegram Stars outside Telegram. */
export function lockedForGood(method: PaymentMethod): boolean {
  return Boolean(method.disabled) && method.disabled_reason === TELEGRAM_STARS_MINI_APP_REQUIRED;
}

/**
 * The methods that can be used in this window at all. A minimum amount locks and
 * unlocks a method with every choice; counting only the free ones would change
 * the whole layout under the customer's finger.
 */
export function methodsInReach(methods: readonly PaymentMethod[]): PaymentMethod[] {
  return methods.filter((method) => !lockedForGood(method));
}
