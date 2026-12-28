/**
 * What the blocks of a templated window may need to know about the window
 * itself. A component drawn inside it reads it with `checkoutFrame()`; a host
 * that draws its blocks in its own snippets stands outside of the window, so
 * the `payment` snippet gets the same frame as its second argument. Elsewhere
 * nothing is wide.
 */
import { getContext, setContext } from "svelte";
import type { CheckoutDensity } from "$lib/checkout/layout.js";

export type CheckoutFrame = {
  /** Drawn by a template's window, whose rows glide to their places. */
  readonly inWindow?: boolean;
  /**
   * Two columns: the order has a column of its own. Its summary says the sum in
   * a `CheckoutTotal` line, and the button under it only names the action.
   */
  readonly wide: boolean;
  /** How much air the owner gives the window: cards of tariffs are as wide as it allows. */
  readonly density?: CheckoutDensity;
  /**
   * The pay button holds its price apart from its words ("Renew ... 190 ₽"), so
   * the words are the action alone.
   */
  readonly priceApart?: boolean;
  /** A picture stands behind the window. */
  readonly pictured?: boolean;
  /** The day the purchase lasts until, where the total has room to say it. */
  readonly totalUntil?: string;
  /** The name and the numbers of what is bought stand on a plate, not on the picture. */
  readonly plate?: boolean;
  /** Cells of a strip are tiles apart from each other: each says what it is in full. */
  readonly glass?: boolean;
};

const CONTEXT = Symbol("checkout-frame");
const PLAIN: CheckoutFrame = { wide: false };

export function provideCheckoutFrame(frame: CheckoutFrame): void {
  setContext(CONTEXT, frame);
}

export function checkoutFrame(): CheckoutFrame {
  return getContext<CheckoutFrame | undefined>(CONTEXT) || PLAIN;
}
