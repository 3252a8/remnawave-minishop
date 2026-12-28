/**
 * The bar of a term (parts/term-bar.css): how much of it the filled part takes.
 * Ten years already paid for would leave nothing to see of one more month, and a
 * few days left nothing of the other side: both keep a tenth of the bar, the rest is
 * shared as it is. `share` is 0 to 1. It has no imports: the home screen draws the
 * bar without the code of the checkout windows.
 */
export function termBarShare({ share }: { share: number }): number {
  return share > 0 ? 0.1 + 0.8 * share : 0;
}
