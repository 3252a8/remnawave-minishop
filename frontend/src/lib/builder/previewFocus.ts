import { prefersReducedMotion } from "svelte/motion";

const AIR = 16;
/** The outline is drawn around the block: without it in view the block looks cut off. */
const OUTLINE = 6;

/** Where to scroll so that the block is in view: centred, or from its top when it is taller. */
export function scrollTopFor(
  block: { top: number; height: number },
  view: { top: number; height: number }
): number {
  const bottom = block.top + block.height + OUTLINE;
  if (block.top - OUTLINE >= view.top && bottom <= view.top + view.height) return view.top;
  if (block.height + 2 * AIR > view.height) return Math.max(0, block.top - AIR);
  return Math.max(0, block.top - (view.height - block.height) / 2);
}

function scrollerOf(block: HTMLElement, screen: HTMLElement): HTMLElement | null {
  for (let node = block.parentElement; node && node !== screen; node = node.parentElement) {
    const scrolls = /auto|scroll/.test(getComputedStyle(node).overflowY);
    if (scrolls && node.scrollHeight > node.clientHeight) return node;
  }
  return null;
}

/**
 * Brings a block of the preview into view and outlines it for a moment; returns
 * what removes the outline. `scrollIntoView` would move the editor's page too, so
 * only the window's own scroller moves. The preview is drawn scaled down: distances
 * on the screen are divided by the scale to get those of the window.
 */
export function pointAt(block: HTMLElement, screen: HTMLElement): () => void {
  const reduced = prefersReducedMotion.current;
  const box = block.getBoundingClientRect();
  const scale = box.width / block.offsetWidth || 1;
  const scroller = scrollerOf(block, screen);
  if (scroller) {
    const top =
      (box.top - scroller.getBoundingClientRect().top) / scale -
      scroller.clientTop +
      scroller.scrollTop;
    scroller.scrollTo({
      top: scrollTopFor(
        { top, height: box.height / scale },
        { top: scroller.scrollTop, height: scroller.clientHeight }
      ),
      behavior: reduced ? "auto" : "smooth",
    });
  }
  const header = block.matches(".dialog-head");
  const line = {
    outline: `${2 / scale}px solid var(--accent)`,
    // The body of the window covers what is outside of its header.
    outlineOffset: `${(header ? -2 : 3) / scale}px`,
    // As round as the cards of the window: square ones have no round outline. A header
    // goes into the round corners of the phone.
    borderRadius: header ? "12px" : "min(12px, var(--co-radius-card, 12px))",
  };
  const outline = block.animate(
    reduced
      ? [line, line]
      : [line, { ...line, offset: 0.55 }, { ...line, outlineColor: "transparent" }],
    { duration: 1200, easing: "ease-out" }
  );
  return () => outline.cancel();
}
