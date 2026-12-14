/**
 * A row that commits the customer to paying later (the automatic renewal) and a list
 * opened to choose from must not open under the pinned button unseen: the window scrolls
 * to them. Attached to what opens; outside of a templated window it does nothing.
 */
import { prefersReducedMotion } from "svelte/motion";

/** The row slides open, so its full height is known a little later. */
const OPENED = 260;
/** Clear of the fade at the lower edge, and of the next row that peeks out. */
const AIR = 40;
/** What is taller than the window is read from its top, under the line that opened it. */
const OPENER = 60;

export function revealInCheckout(row: HTMLElement): (() => void) | undefined {
  const scroller = row.closest<HTMLElement>(
    '.co-window[data-window="split"] .co-order, .co-window .scroll-area__viewport'
  );
  if (!scroller) return;
  const timer = setTimeout(() => {
    const pinned = scroller.querySelector<HTMLElement>(".co-order-pay");
    const edge = scroller.getBoundingClientRect().bottom - (pinned?.offsetHeight || 0) - AIR;
    const box = row.getBoundingClientRect();
    const toTop = box.top - scroller.getBoundingClientRect().top - OPENER;
    const below = Math.min(box.bottom - edge, toTop);
    if (below <= 0) return;
    scroller.scrollBy({
      top: below,
      behavior: prefersReducedMotion.current ? "instant" : "smooth",
    });
  }, OPENED);
  return () => clearTimeout(timer);
}
