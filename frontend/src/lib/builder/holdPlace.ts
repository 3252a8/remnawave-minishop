/** The least time to hold: the columns start to change only on the next frame. */
const SETTLE_MS = 450;
/** A transition whose end never comes stops the hold anyway. */
const LONGEST_MS = 3000;

/**
 * Keeps the control that was just used where it is while its column gets narrower or
 * wider: what stands over it grows or shrinks, and the control would leave the sight.
 * Call it before the columns change. It holds while a box around the column is in a
 * transition, at least SETTLE_MS, and one frame more after the last one ends: a busy
 * renderer gives the final sizes late. A scroll of the owner's own ends it.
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
  let frame = 0;
  const stop = () => {
    sizes.disconnect();
    cancelAnimationFrame(frame);
    done.abort();
  };
  for (const name of ["wheel", "touchmove", "pointerdown", "keydown"])
    scroller.addEventListener(name, stop, { signal: done.signal, passive: true });

  const running = new Map<EventTarget, Set<string>>();
  let settled = false;
  const finish = () => {
    if (!settled || running.size) return;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      keep();
      frame = requestAnimationFrame(() => {
        keep();
        stop();
      });
    });
  };
  const around = (event: Event) =>
    event.target instanceof Element && event.target.contains(scroller);
  document.addEventListener(
    "transitionrun",
    (event) => {
      if (!around(event)) return;
      cancelAnimationFrame(frame);
      const names = running.get(event.target!) ?? new Set<string>();
      names.add((event as TransitionEvent).propertyName);
      running.set(event.target!, names);
    },
    { signal: done.signal, passive: true }
  );
  const ended = (event: Event) => {
    const names = running.get(event.target!);
    if (!names?.delete((event as TransitionEvent).propertyName)) return;
    if (!names.size) running.delete(event.target!);
    finish();
  };
  for (const name of ["transitionend", "transitioncancel"])
    document.addEventListener(name, ended, { signal: done.signal, passive: true });

  const least = setTimeout(() => {
    settled = true;
    finish();
  }, SETTLE_MS);
  const longest = setTimeout(() => {
    keep();
    stop();
  }, LONGEST_MS);
  done.signal.addEventListener("abort", () => {
    clearTimeout(least);
    clearTimeout(longest);
  });
}
