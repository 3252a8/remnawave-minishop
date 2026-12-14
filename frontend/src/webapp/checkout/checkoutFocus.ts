/**
 * The block the editor's preview points at. The preview provides it to the window
 * it draws, whichever of the purchase windows that is: the window goes to the step
 * with the block and marks it with `data-focused`. The Mini App provides nothing.
 */
import { getContext, setContext } from "svelte";
import type { CheckoutBlockType } from "$lib/checkout/layout.js";

export type CheckoutFocus = {
  type: CheckoutBlockType;
  /** Which of the blocks of this type in the order they are drawn, from 0. */
  index?: number;
  /** A new one points at the same block once more. */
  stamp: number;
};

const CONTEXT = Symbol("checkout-focus");
const nothing = () => null;

export function provideCheckoutFocus(focus: () => CheckoutFocus | null): void {
  setContext(CONTEXT, focus);
}

export function checkoutFocus(): () => CheckoutFocus | null {
  return getContext<(() => CheckoutFocus | null) | undefined>(CONTEXT) || nothing;
}

/** The block itself, among the blocks of the whole window in the order they are drawn. */
export function focusedBlock<Block extends { type: CheckoutBlockType }>(
  blocks: readonly Block[],
  focus: CheckoutFocus | null
): Block | undefined {
  if (!focus) return undefined;
  return blocks.filter((block) => block.type === focus.type)[focus.index ?? 0];
}
