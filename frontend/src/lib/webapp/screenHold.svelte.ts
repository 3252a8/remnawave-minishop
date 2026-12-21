import { untrack } from "svelte";

/**
 * How long the previous screen stays up while the next one is still loading.
 *
 * A screen chunk usually arrives well within this, so the customer goes
 * straight from one screen to the other. Past it the loading placeholder takes
 * over, so a slow connection still shows that the tap was received.
 */
export const SCREEN_HOLD_MS = 300;

export type ScreenHold = {
  /** The screen to draw now. */
  readonly current: string;
  /**
   * Move to `next`: at once when it can be drawn, otherwise once it can or
   * after the hold, whichever comes first.
   */
  request(next: string, ready: boolean): void;
  /** Drop a pending switch, e.g. when the screens unmount. */
  dispose(): void;
};

/**
 * Keeps the previous screen on display while the next one's chunk is on its
 * way, instead of drawing an empty frame in between.
 */
export function createScreenHold(initial: string, holdMs = SCREEN_HOLD_MS): ScreenHold {
  let shown = $state(initial);
  let waitingFor: string | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function cancel() {
    if (timer !== undefined) clearTimeout(timer);
    timer = undefined;
    waitingFor = null;
  }

  return {
    get current() {
      return shown;
    },
    request(next, ready) {
      untrack(() => {
        if (ready || next === shown) {
          cancel();
          shown = next;
          return;
        }
        if (waitingFor === next) return;
        cancel();
        waitingFor = next;
        timer = setTimeout(() => {
          timer = undefined;
          waitingFor = null;
          shown = next;
        }, holdMs);
      });
    },
    dispose: cancel,
  };
}
