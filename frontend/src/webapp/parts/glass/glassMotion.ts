/** How a glass object moves, and when it had better stand still. */
import { prefersReducedMotion } from "svelte/motion";
import type { GlassMotion } from "$lib/appearance/art/glass.js";

/** Seconds of one swing there and back; a ring is the largest of all and the slowest. */
const SWING: Partial<Record<GlassMotion, number>> = { sway: 4.4, fill: 6 };
/** The share of the first swing in which it grows to its full size. */
const GROW = 0.6;
/** Seconds a clip that plays once takes. */
const ONCE: Partial<Record<GlassMotion, number>> = { spin: 1.6, arrive: 1.15 };
/** How eagerly the filling of a ring goes to its new share: it starts and stops softly. */
const PULL = 5;
/** Closer than this, and slower, it has come. */
const NEAR = 0.0005;
const soft = (x: number) => x * x * (3 - 2 * x);

/** Where the object stands at rest: a place of its clip, for a ring the share it is filled. */
export function restingPlace(motion: GlassMotion, level: number): number {
  if (motion === "fill") return level;
  if (motion === "arrive") return 1;
  return motion === "sway" ? 0.5 : 0;
}

/** Where it stands before it moves for the first time. */
export function startingPlace(motion: GlassMotion): number {
  return motion === "sway" ? 0.5 : 0;
}

export type GlassPlayhead = {
  /** The place after so many seconds more; null when nothing is left to play. */
  next(seconds: number): number | null;
};

/**
 * The places of a clip one after another. With `calm` a sway is one swing instead of
 * going on.
 */
export function glassPlayhead(motion: GlassMotion, calm = false): GlassPlayhead {
  let time = 0;
  return {
    next(seconds) {
      time += seconds;
      const once = ONCE[motion];
      if (once) return time - seconds < once ? Math.min(1, time / once) : null;
      const swing = SWING[motion] ?? 1;
      if (calm && time - seconds >= swing) return null;
      const grown = time / swing / GROW;
      const size = soft(Math.min(1, grown, calm ? Math.max(0, 1 / GROW - grown) : 1));
      return 0.5 + 0.5 * size * Math.sin((2 * Math.PI * time) / swing);
    },
  };
}

/**
 * The share a ring is filled, on its way from `from`. `level` is asked anew at every
 * step: the filling goes on to its new share from wherever it is, with the pace it has.
 */
export function glassFilling(from: number, level: () => number): GlassPlayhead {
  let share = from;
  let pace = 0;
  return {
    next(seconds) {
      const asked = level();
      const left = share - asked;
      if (!left && !pace) return null;
      // A spring that comes to rest without passing its place, exact for any step.
      const push = (pace + PULL * left) * seconds;
      const fade = Math.exp(-PULL * seconds);
      share = asked + (left + push) * fade;
      pace = (pace - PULL * push) * fade;
      if (Math.abs(share - asked) < NEAR && Math.abs(pace) < NEAR * PULL) {
        share = asked;
        pace = 0;
      }
      return share;
    },
  };
}
type Connection = { saveData?: boolean; effectiveType?: string };

/** The customer's own wishes and the network: a still object says the same. */
export function glassMayMove(motion: string): boolean {
  if (motion === "none" || prefersReducedMotion.current) return false;
  const connection = (navigator as Navigator & { connection?: Connection }).connection;
  return !connection?.saveData && !/(^|-)2g$/.test(connection?.effectiveType || "");
}

/** Frames looked at before a phone is called slow, and how long each may take on average. */
const WATCHED = 24;
const SLOW_MS = 42;

/** Says when the frames come too slowly to be worth it. */
export function slowFrames(): (elapsedMs: number) => boolean {
  let count = 0;
  let total = 0;
  return (elapsedMs) => {
    // A pause of the whole page says nothing about drawing.
    if (elapsedMs > 400) return false;
    count += 1;
    total += elapsedMs;
    if (count < WATCHED) return false;
    const slow = total / count > SLOW_MS;
    count = total = 0;
    return slow;
  };
}
