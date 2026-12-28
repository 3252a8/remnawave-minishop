/**
 * Whether an element is drawn. `checkVisibility()` is missing in Safari before 17.4 (the last
 * iOS of an iPhone X is 16) and in old WebViews: there an element without a box is not drawn.
 */
export function isDrawn(node: Element, options?: CheckVisibilityOptions): boolean {
  return node.checkVisibility?.(options) ?? node.getClientRects().length > 0;
}
