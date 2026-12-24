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
  // The columns and the dialog can start resizing well after the click on a busy page.
  // Read their transitions after Svelte updates the preview, not on a fixed timer.
  requestAnimationFrame(async () => {
    if (done.signal.aborted) return;
    const frames = [scroller.closest(".cb-editor"), scroller.closest(".cb-editor-dialog")];
    const transitions = frames
      .flatMap((frame) => frame?.getAnimations() ?? [])
      .filter((animation) => animation instanceof CSSTransition);
    await Promise.allSettled(transitions.map((transition) => transition.finished));
    if (done.signal.aborted) return;
    keep();
    stop();
  });
}
