/**
 * Turning tariff posters with a finger. The names in the window and the pictures
 * behind it are drawn by two components, so both read the same position from here.
 */
import { checkoutMotion, type SwipeMotion } from "./posterMotion.js";

/** A sideways move longer than this share of the width turns the page. */
const TURN = 0.18;
/** A quick flick turns it too: this many pixels within this many milliseconds. */
const FLICK = { distance: 32, time: 300 };
/** Pixels before a move is told from a tap, and sideways from up and down. */
const SLOP = 6;
/** A hint that there is more: the page moves this far and comes back. */
const PEEK = { pages: 0.1, time: 420 };

/**
 * How far the page in front is from its place at this moment, in pages. The element
 * with `data-travel` says how far one page goes, in percent of its width.
 */
function travelled(surface: HTMLElement): number {
  const pages = surface.closest(".dialog-card")?.querySelector<HTMLElement>("[data-travel]");
  const front = pages?.querySelector<HTMLElement>(".is-front");
  const way = (Number(pages?.dataset.travel) / 100) * (front?.offsetWidth || 0);
  const matrix = front && /^matrix\((.+)\)$/.exec(getComputedStyle(front).transform);
  return matrix && way ? Number(matrix[1].split(",")[4]) / way : 0;
}

export type PosterPagerDeps = {
  count: () => number;
  index: () => number;
  select: (index: number) => void;
  motion: () => string;
  /** The share of the width that is one page: neighbours at the edges are half of it away. */
  step?: () => number;
};

export function createPosterPager(deps: PosterPagerDeps) {
  /** How far the finger has moved the page, in pages; to the left is forward. */
  let shift = $state(0);
  let dragging = $state(false);
  let peeking: ReturnType<typeof setTimeout> | undefined;
  let start: { id: number; x: number; y: number; width: number; time: number } | null = null;
  /** Where the page was when the finger took it: it may have been on its way still. */
  let taken = 0;
  /** How far the finger itself has gone since, in pages. */
  let pulled = 0;

  const step = () => deps.step?.() ?? 1;

  function turn(delta: number) {
    const next = deps.index() + delta;
    if (next >= 0 && next < deps.count()) deps.select(next);
  }

  function onPointerDown(event: PointerEvent) {
    // A mouse has the dots and the arrow keys; its drag selects nothing here.
    if (event.button !== 0 || deps.count() < 2) return;
    const width = (event.currentTarget as HTMLElement).clientWidth || 1;
    start = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      width,
      time: event.timeStamp,
    };
  }

  function onPointerMove(event: PointerEvent) {
    if (!start || start.id !== event.pointerId) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (!dragging) {
      if (Math.abs(dx) < SLOP && Math.abs(dy) < SLOP) return;
      if (Math.abs(dy) >= Math.abs(dx)) {
        start = null;
        return;
      }
      const surface = event.currentTarget as HTMLElement;
      surface.setPointerCapture?.(event.pointerId);
      taken = -travelled(surface);
      clearTimeout(peeking);
      dragging = true;
    }
    const pages = -dx / start.width / step();
    const index = deps.index();
    // Past the first and the last poster the page resists.
    const edge = (pages < 0 && index === 0) || (pages > 0 && index === deps.count() - 1);
    pulled = edge ? pages * 0.25 : pages;
    shift = Math.max(-1, Math.min(1, taken + pulled));
  }

  function onPointerUp(event: PointerEvent) {
    if (!start || start.id !== event.pointerId) return;
    const moved = start.x - event.clientX;
    const tapped = event.type === "pointerup" && !dragging;
    const flicked = event.timeStamp - start.time <= FLICK.time && Math.abs(moved) >= FLICK.distance;
    start = null;
    // The sides of the picture's place lead to the neighbours that are seen there.
    const side = tapped && (event.target as Element | null)?.closest<HTMLElement>("[data-turn]");
    if (side) turn(Number(side.dataset.turn));
    if (!dragging) return;
    const turns = event.type === "pointerup" && (flicked || Math.abs(pulled) * step() > TURN);
    const delta = turns ? Math.sign(pulled) : 0;
    dragging = false;
    shift = 0;
    if (delta) turn(delta);
  }

  return {
    get dragging() {
      return dragging;
    },
    get index() {
      return deps.index();
    },
    get motion(): SwipeMotion {
      return checkoutMotion(deps.motion());
    },
    /** Pages from the middle of the window: 0 is in front, 1 waits on the right. */
    offset(index: number): number {
      return index - deps.index() - shift;
    },
    turn,
    /** Shows once that the page turns. */
    peek() {
      if (dragging || deps.count() < 2) return;
      shift = deps.index() < deps.count() - 1 ? PEEK.pages : -PEEK.pages;
      peeking = setTimeout(() => (shift = 0), PEEK.time);
    },
    swipe(node: HTMLElement) {
      node.addEventListener("pointerdown", onPointerDown);
      node.addEventListener("pointermove", onPointerMove);
      node.addEventListener("pointerup", onPointerUp);
      node.addEventListener("pointercancel", onPointerUp);
      return () => {
        node.removeEventListener("pointerdown", onPointerDown);
        node.removeEventListener("pointermove", onPointerMove);
        node.removeEventListener("pointerup", onPointerUp);
        node.removeEventListener("pointercancel", onPointerUp);
      };
    },
  };
}

export type PosterPager = ReturnType<typeof createPosterPager>;
