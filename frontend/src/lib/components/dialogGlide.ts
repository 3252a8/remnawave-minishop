/**
 * A window that changes its height with its content goes there instead of jumping:
 * the card is taken from the height it was seen with to its own. Everything pinned to
 * its edges (the buttons of a sheet) goes along by itself.
 */
import { prefersReducedMotion } from "svelte/motion";

/** Marks a card on its way: its height says nothing yet, and nothing in it scrolls. */
export const GLIDING = "data-gliding";

/** How the parts of a window glide to their new places; null when they do not move at all. */
export function glideTiming(motion: string): { duration: number; easing: string } | null {
  if (motion === "none" || prefersReducedMotion.current) return null;
  return {
    duration: motion === "subtle" ? 160 : 260,
    easing: "cubic-bezier(0.2, 0.8, 0.2, 1)",
  };
}

export function glideHeight(card: HTMLElement, motion: () => string): () => void {
  // Layout heights: a window that is still coming is not smaller than it will be.
  let start = card.offsetHeight;
  let height = start;
  let animation: Animation | null = null;

  function stop(): void {
    animation?.cancel();
    animation = null;
    card.removeAttribute(GLIDING);
  }

  function follow(): void {
    const seen = animation ? card.offsetHeight : height;
    const done = animation?.currentTime ?? 0;
    const before = height;
    const onTheWay = Boolean(animation);
    stop();
    height = card.offsetHeight;
    const timing = glideTiming(motion());
    if (!timing || typeof card.animate !== "function") return;
    const goesOn = onTheWay && height === before;
    if (!goesOn) start = seen;
    if (goesOn ? Number(done) >= timing.duration : Math.abs(height - start) < 2) return;
    card.setAttribute(GLIDING, "");
    animation = card.animate([{ height: `${start}px` }, { height: `${height}px` }], timing);
    if (goesOn) animation.currentTime = done;
    // What changed meanwhile without a word from the content is made up for.
    animation.onfinish = follow;
  }

  // The content tells of a new height even while the card is on its way to the last one.
  const observer = new ResizeObserver((entries) => {
    if (!animation || entries.some(({ target }) => target !== card)) follow();
  });
  observer.observe(card);
  // The scroll area keeps its content in a box that stretches with it: what is in the box does not.
  const content = card.querySelector(".scroll-area__viewport > * > *");
  for (const part of [card.querySelector(".dialog-head"), content]) {
    if (part) observer.observe(part);
  }
  return () => {
    observer.disconnect();
    stop();
  };
}
