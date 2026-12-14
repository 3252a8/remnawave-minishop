/** Longer than the columns of the editor take to get their new widths. */
const SETTLE_MS = 450;

/**
 * Keeps the control that was just used where it is while its column gets narrower or
 * wider: what stands over it grows or shrinks, and the control would leave the sight.
 * Call it before the columns change; a scroll of the owner's own ends it.
 */
export function holdPlace(scroller: HTMLElement | null): void {
  const used = document.activeElement;
  if (!scroller || !used || used === scroller || !scroller.contains(used)) return;
  const top = used.getBoundingClientRect().top;
  const keep = () => {
    scroller.scrollTop += used.getBoundingClientRect().top - top;
  };
  const sizes = new ResizeObserver(keep);
  sizes.observe(scroller);
  for (const child of scroller.children) sizes.observe(child);
  const done = new AbortController();
  const stop = () => {
    sizes.disconnect();
    done.abort();
  };
  for (const name of ["wheel", "touchmove", "pointerdown", "keydown"])
    scroller.addEventListener(name, stop, { signal: done.signal, passive: true });
  setTimeout(stop, SETTLE_MS);
}
