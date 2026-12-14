/**
 * Shows once, until the app is opened anew, that the tariffs turn: a moment after the
 * window has opened, and only while its customer has not touched anything.
 */
import { prefersReducedMotion } from "svelte/motion";

/** The window has come and its picture is there. */
const WAIT_MS = 1000;

let shown = false;

export function hintOnce(show: () => void): (body: HTMLElement) => (() => void) | undefined {
  return (body) => {
    const card = body.closest<HTMLElement>(".dialog-card");
    if (shown || !card) return;
    const work = new AbortController();
    const stop = () => {
      clearTimeout(timer);
      work.abort();
    };
    const timer = setTimeout(() => {
      stop();
      if (document.hidden || prefersReducedMotion.current) return;
      shown = true;
      show();
    }, WAIT_MS);
    for (const event of ["pointerdown", "keydown", "wheel"])
      card.addEventListener(event, stop, { capture: true, passive: true, signal: work.signal });
    return stop;
  };
}
