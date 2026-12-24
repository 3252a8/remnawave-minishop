/**
 * The two columns of a wide window: what is chosen on the left, the order and
 * its payment on the right, each in the owner's order.
 */
import type { CheckoutBlockType } from "$lib/checkout/layout.js";
import type { ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";

/** The blocks of paying: the note of a gift or a notice goes before the first of them. */
export const PAYMENT_BLOCKS: ReadonlySet<CheckoutBlockType> = new Set([
  "promo",
  "balance",
  "methods",
  "summary",
]);

/** Text without a place of its own: it goes with the block after it. */
const LOOSE_BLOCKS: ReadonlySet<CheckoutBlockType> = new Set(["description", "text", "divider"]);

export type CheckoutColumns = {
  choices: ResolvedCheckoutBlock[];
  order: ResolvedCheckoutBlock[];
  /** Text between the last payment block and a pinned button: it reads better under the button. */
  after: ResolvedCheckoutBlock[];
};

/** The blocks that say what is bought: they stand over the picture of a split window. */
const LEAD_BLOCKS: ReadonlySet<CheckoutBlockType> = new Set(["tariffs"]);

/**
 * The halves of a split window: what is bought over its picture, everything else
 * in the order. Ways to pay drawn as a strip end its choices, under the rows
 * (glass tiles stand where the owner put them); the store's description is read last.
 * A half with neither a picture nor such words (`empty`) takes the first choice.
 */
export function splitColumns(
  blocks: readonly ResolvedCheckoutBlock[],
  pinned: ResolvedCheckoutBlock | undefined,
  { glass = false, empty = false }: { glass?: boolean; empty?: boolean } = {}
): CheckoutColumns {
  const rest = blocks.filter((block) => block !== pinned);
  const last = (block: ResolvedCheckoutBlock) =>
    !glass && block.type === "methods" && block.view === "strip";
  const about = (block: ResolvedCheckoutBlock) => block.type === "description";
  const order = rest.filter(
    (block) => !LEAD_BLOCKS.has(block.type) && !last(block) && !about(block)
  );
  const choices = rest.filter((block) => LEAD_BLOCKS.has(block.type));
  if (empty && !choices.length && order[0] && !PAYMENT_BLOCKS.has(order[0].type)) {
    choices.push(...order.splice(0, 1));
  }
  return {
    choices,
    order: [...order, ...rest.filter(last), ...rest.filter(about)],
    after: [],
  };
}

export function checkoutColumns(
  blocks: readonly ResolvedCheckoutBlock[],
  pinned: ResolvedCheckoutBlock | undefined
): CheckoutColumns {
  const choices: ResolvedCheckoutBlock[] = [];
  const order: ResolvedCheckoutBlock[] = [];
  const after: ResolvedCheckoutBlock[] = [];
  let loose: ResolvedCheckoutBlock[] = [];
  for (const block of blocks) {
    if (LOOSE_BLOCKS.has(block.type)) {
      loose.push(block);
      continue;
    }
    if (block === pinned) after.push(...loose);
    else (PAYMENT_BLOCKS.has(block.type) ? order : choices).push(...loose, block);
    loose = [];
  }
  return { choices, order, after: [...after, ...loose] };
}
