/** How a poster comes and goes, by the template's motion and the customer's own setting. */
import { prefersReducedMotion } from "svelte/motion";

export type SwipeMotion = "slide" | "fade" | "none";

export function checkoutMotion(motion: string): SwipeMotion {
  if (motion === "none") return "none";
  return motion === "subtle" || prefersReducedMotion.current ? "fade" : "slide";
}

/**
 * Where a poster stands. Only transform and opacity change, so a slow phone
 * moves ready layers and draws nothing again. A poster further than a page
 * away is not drawn at all, and the one at rest makes no layer of its own: its
 * words share one ground with the words beside it.
 */
export function posterStyle(offset: number, motion: SwipeMotion, travel = 100): string {
  if (offset === 0) return "transform: none; opacity: 1";
  const away = Math.abs(offset);
  const opacity = Math.max(0, 1 - away);
  const hidden = away >= 1 ? "; visibility: hidden" : "";
  const shift = motion === "slide" ? offset * travel : 0;
  return `transform: translate3d(${shift.toFixed(2)}%, 0, 0); opacity: ${opacity.toFixed(3)}${hidden}`;
}

/**
 * The same for words that share one place: those that leave are gone halfway, before
 * the next ones are seen, so two texts never lie one over the other.
 */
export function wordsStyle(offset: number, motion: SwipeMotion, travel = 0): string {
  return posterStyle(Math.max(-1, Math.min(1, offset * 2)), motion, travel);
}

/** A neighbour stands right at the edge of the stage, this much smaller. */
export const BESIDE = { travel: 50, scale: 0.56 };

/**
 * Where an object stands when its neighbours look out from both sides: the next one
 * comes from the edge into the middle and grows, the one before goes to the other
 * edge. `--co-away` is for what changes on the way: 0 in front, 1 at the edge.
 */
export function besideStyle(offset: number): string {
  const away = Math.abs(offset);
  const near = Math.min(1, away);
  const beyond = Math.min(1, Math.max(0, away - 1));
  const scale = 1 - near * (1 - BESIDE.scale);
  const opacity = `calc((1 - ${near.toFixed(3)} * (1 - var(--co-beside, 0.5))) * ${(1 - beyond).toFixed(3)})`;
  const place = `translate3d(${(offset * BESIDE.travel).toFixed(2)}%, 0, 0) scale(${scale.toFixed(4)})`;
  const hidden = away >= 2 ? "; visibility: hidden" : "";
  return `--co-away: ${near.toFixed(3)}; transform: ${offset ? place : "none"}; opacity: ${opacity}${hidden}`;
}
