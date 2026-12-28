/** Plays the clip of one glass object over its still picture. */
import type { GlassMotion } from "$lib/appearance/art/glass.js";
import { openClip, type ClipCanvas, type ClipPlane } from "./clipCanvas.js";
import { loadClip } from "./clipFile.js";
import { glassFilling, glassPlayhead, slowFrames, startingPlace } from "./glassMotion.js";

/** An object that makes an entrance waits for its clip no longer than this. */
const PATIENCE_MS = 1200;
/** A window opens or a tariff slides in for this long; a clip is not prepared meanwhile. */
const SETTLE_MS = 500;
/** The clip appears over the picture before it starts to move. */
const MELT_MS = 180;
/** A turned page leaves with its last pose: its clip is let go after that, unless it is back by then. */
const LEAVE_MS = 700;
/** A pause of the page is not time that the object has moved. */
const LONGEST_STEP_MS = 50;

export type GlassPlayerOptions = {
  clip: string;
  motion: GlassMotion;
  /** fill: where the ring lies in its picture. */
  plane?: ClipPlane;
  /** fill: the share that the still picture shows, and the one to show now. */
  from: number;
  level: () => number;
  /** One swing instead of going on. */
  calm: boolean;
  /** The clip covers the picture, or does so no longer. */
  onshown: (shown: boolean) => void;
  /** No clip, at least for now: resolves when the picture says what it would have. */
  onrest: () => Promise<void>;
};

export type GlassPlayer = {
  /** Goes on after a rest: the level has changed. */
  wake: () => void;
  /** Stops where it is while a finger holds the page, and goes on from there. */
  hold: (held: boolean) => void;
  /** Stands still and then goes away. */
  leave: () => void;
  /** Goes on from the pose it left with; false when it is gone already. */
  back: () => boolean;
  /** Goes at once: another object takes the place. */
  stop: () => void;
};

export function playGlass(host: HTMLElement, options: GlassPlayerOptions): GlassPlayer {
  const { clip, motion, plane, from, level, calm, onshown, onrest } = options;
  const work = new AbortController();
  const canvas = document.createElement("canvas");
  let opened: ClipCanvas | null = null;
  let frame = 0;
  let before = 0;
  let waited = 0;
  let held = false;
  let leaving: ReturnType<typeof setTimeout> | undefined;
  let place = plane ? 0.5 : startingPlace(motion);
  let filled = from;
  const head = glassPlayhead(motion, calm);
  let filling = glassFilling(from, level);
  const slow = slowFrames();
  const melts = motion === "sway" || motion === "fill";

  // A ring may still run to its new place later; an entrance has had its moment.
  const late = setTimeout(() => {
    void onrest();
    if (motion === "arrive") work.abort();
    filled = level();
    filling = glassFilling(filled, level);
  }, PATIENCE_MS);

  function close(): void {
    if (!opened) return;
    onshown(false);
    canvas.remove();
    opened.destroy();
    opened = null;
  }

  /** The sharp picture takes over; a clip that has not stopped would leave with a jump. */
  function rest(): void {
    if (opened) void onrest().then(close);
  }

  function step(now: number): void {
    frame = 0;
    if (!opened || held || leaving || work.signal.aborted) return;
    const elapsed = before ? now - before : 0;
    before = now;
    waited += elapsed;
    if (waited > MELT_MS) {
      if (slow(elapsed)) {
        rest();
        return;
      }
      const seconds = Math.min(elapsed, LONGEST_STEP_MS) / 1000;
      const [moved, poured] = [head.next(seconds), plane ? filling.next(seconds) : null];
      if (moved === null && poured === null) {
        if (!plane) rest();
        return;
      }
      place = moved ?? place;
      filled = poured ?? filled;
      opened.show(place, melts, filled);
    }
    frame = requestAnimationFrame(step);
  }

  function wake(): void {
    if (frame || !opened || held || leaving || document.hidden) return;
    before = 0;
    frame = requestAnimationFrame(step);
  }

  function stop(): void {
    clearTimeout(late);
    clearTimeout(leaving);
    cancelAnimationFrame(frame);
    work.abort();
    close();
  }

  // The picture already shows the first pose of these, so nobody sees them wait.
  const patient = motion === "sway" || motion === "spin";
  const settled = new Promise((resolve) => setTimeout(resolve, patient ? SETTLE_MS : 0));

  void Promise.all([loadClip(clip), settled])
    .then(([file]) => {
      if (work.signal.aborted) throw new Error("clip is not needed");
      return openClip(canvas, file, work.signal, plane);
    })
    .then((ready) => {
      clearTimeout(late);
      if (work.signal.aborted) return ready.destroy();
      opened = ready;
      ready.show(place, melts, filled);
      host.append(canvas);
      onshown(true);
      wake();
    })
    .catch(() => {
      clearTimeout(late);
      if (!work.signal.aborted) void onrest();
    });
  document.addEventListener("visibilitychange", wake, { signal: work.signal });
  // The browser may take the card away from a page at any time.
  canvas.addEventListener("webglcontextlost", rest, { signal: work.signal });

  return {
    wake,
    hold(value) {
      held = value;
      wake();
    },
    leave() {
      // Nothing is drawn yet, so there is nothing to keep.
      if (!opened) stop();
      else leaving ??= setTimeout(stop, LEAVE_MS);
    },
    back() {
      if (work.signal.aborted || !opened) return false;
      clearTimeout(leaving);
      leaving = undefined;
      wake();
      return true;
    },
    stop,
  };
}
