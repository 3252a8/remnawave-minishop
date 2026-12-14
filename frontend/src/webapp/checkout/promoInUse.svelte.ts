/**
 * Whether a purchase window must show its promo code row although the template
 * left it out. A code that is applied, typed or failed changes the price, so it
 * stays visible until the window closes: clearing the field to type another
 * code must not take the field away.
 */
export function createPromoInUse(open: () => boolean, inUse: () => boolean) {
  let kept = $state(false);
  $effect(() => {
    if (!open()) kept = false;
    else if (inUse()) kept = true;
  });
  return {
    get visible() {
      return open() && (kept || inUse());
    },
  };
}
