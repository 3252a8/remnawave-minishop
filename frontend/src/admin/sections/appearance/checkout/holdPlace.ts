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
  const top = used.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
  const keep = () => {
    if (!scroller.contains(used)) return;
    const rect = used.getBoundingClientRect();
    const visibleTop = Math.max(0, Math.min(top, scroller.clientHeight - rect.height));
    scroller.scrollTop += rect.top - scroller.getBoundingClientRect().top - visibleTop;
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
  const timer = setTimeout(() => {
    // A busy renderer may deliver the final resize after the transition has finished.
    keep();
    stop();
  }, SETTLE_MS);
  done.signal.addEventListener("abort", () => clearTimeout(timer));
}
