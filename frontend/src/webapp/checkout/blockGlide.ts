/**
 * When a choice makes a row of a window higher, adds one or takes one away, the rows
 * after it are in their new places at once. Here each of them is carried there from
 * where it was seen, in step with the edge of the window (`dialogGlide.ts`). Only what
 * the customer does moves them: a window that is still being filled stands still.
 */
import type { Attachment } from "svelte/attachments";
import { glideTiming } from "$lib/components/dialogGlide.js";

/** Everything that stands in a column of a window, one under another, and the words of its header. */
const COLUMNS = [
  ".co-step",
  ".co-choices",
  ".co-order",
  ".co-row-group",
  ".co-body",
  ".checkout-block",
  ".co-period-switch",
  ".co-period-total-main",
  ".co-order-head",
  ".co-total",
  ".co-bar-copy",
  ".co-header-row",
].join(", ");
const ROWS = `:is(${COLUMNS}) > :not(.co-step, .co-choices, .co-order, .co-picture-room)`;
/** What scrolls in a window: its body, or both columns of one that is split. */
const SCROLLERS = ".co-order, .co-choices, .scroll-area__viewport";
/** Marks a window whose rows are on their way: they may reach over its edge, and nobody can scroll there. */
const MOVING = "data-rows-moving";

type Place = { left: number; top: number };

/** The place of a node in its window, whatever is moving and however far it is scrolled. */
function layoutPlace(node: HTMLElement, within: Element): Place {
  const place = { left: 0, top: 0 };
  let at: HTMLElement | null = node;
  while (at && at !== within && within.contains(at)) {
    place.left += at.offsetLeft;
    place.top += at.offsetTop;
    at = at.offsetParent as HTMLElement | null;
  }
  return place;
}

export const layoutTop = (node: HTMLElement, within: Element) => layoutPlace(node, within).top;

/** How far a row is carried at this moment. */
function carried(row: HTMLElement): Place {
  const [left = 0, top = 0] = getComputedStyle(row).translate.split(" ").map(Number.parseFloat);
  return { left: left || 0, top: top || 0 };
}

const less = (a: Place, b: Place): Place => ({ left: a.left - b.left, top: a.top - b.top });

export function glideBlocks(motion: () => string): Attachment<HTMLElement> {
  return (body) => {
    const card = body.closest<HTMLElement>(".dialog-card");
    if (!card || typeof ResizeObserver === "undefined" || typeof body.animate !== "function")
      return;
    /** Where every row lies in the window, and from where on it is seen there. */
    let places = new Map<HTMLElement, Place & { from: number; height: number }>();
    const running = new Map<HTMLElement, Animation>();
    let touched = false;

    /** The buttons are pinned to the lower edge of the window, other rows scroll. */
    function startOf(row: HTMLElement): number {
      let sum = row.closest(".dialog-footer") ? card!.offsetHeight : 0;
      let at = row.parentElement?.closest<HTMLElement>(SCROLLERS);
      for (; at; at = at.parentElement?.closest<HTMLElement>(SCROLLERS)) sum += at.scrollTop;
      return sum;
    }
    const read = () =>
      new Map(
        [...card.querySelectorAll<HTMLElement>(ROWS)]
          .filter((row) => row.offsetParent)
          .map((row) => [
            row,
            { ...layoutPlace(row, card), from: startOf(row), height: row.offsetHeight },
          ])
      );

    function play(row: HTMLElement, from: Place, timing: KeyframeAnimationOptions): void {
      running.get(row)?.cancel();
      const animation = row.animate(
        [{ translate: `${from.left}px ${from.top}px` }, { translate: "0px 0px" }],
        timing
      );
      running.set(row, animation);
      card!.setAttribute(MOVING, "");
      animation.onfinish = () => {
        // A row that is gone meanwhile never arrives.
        for (const one of running.keys()) if (one === row || !one.isConnected) running.delete(one);
        if (!running.size) card!.removeAttribute(MOVING);
      };
    }

    function move(now: typeof places): void {
      const timing = glideTiming(motion());
      if (!timing) return;
      // A whole new step comes in by itself, a new row among others does not.
      const columns = new Set([...places.keys()].map((row) => row.parentElement));
      const moved = (row: HTMLElement): Place => {
        const [to, was] = [now.get(row)!, places.get(row)];
        if (!was) return { left: 0, top: 0 };
        // Sideways only the title steps aside: anything else there gets wider or narrower.
        const left = row.matches(".co-header-copy") ? to.left - was.left : 0;
        return { left, top: to.top - to.from - (was.top - was.from) };
      };
      const ways = [...now.keys()].map((row) => {
        let group = row.parentElement;
        while (group && group !== card && !now.has(group)) group = group.parentElement;
        const own = moved(row);
        return {
          row,
          own: group && now.has(group) ? less(own, moved(group)) : own,
          left: running.has(row) ? carried(row) : { left: 0, top: 0 },
        };
      });
      for (const { row, own, left } of ways) {
        if (!places.has(row)) {
          if (columns.has(row.parentElement)) row.animate([{ opacity: 0 }, {}], timing);
        } else if (row.matches(".co-bar-copy") && Math.abs(own.top) > row.offsetHeight) {
          // From beside the button to over it: the way there would lead across the button.
          row.animate([{ opacity: 0 }, {}], timing);
        } else if (Math.abs(own.top) >= 1 || Math.abs(own.left) >= 1) {
          play(row, less(left, own), timing);
        }
      }
    }

    // A row that is asked for once more would tell of its size again, without end.
    const watched = new WeakSet<HTMLElement>();
    const watch = () => {
      for (const row of card.querySelectorAll<HTMLElement>(ROWS)) {
        if (watched.has(row)) continue;
        watched.add(row);
        observer.observe(row);
      }
    };
    const observer = new ResizeObserver(() => {
      const now = read();
      if (touched) move(now);
      places = now;
    });
    // A new row may push the others away without any of them changing its own size.
    const added = new MutationObserver(watch);
    const touch = () => {
      touched = true;
    };
    // A scroll of the customer's moves the rows itself. A window also scrolls because its
    // content got shorter: the observer is about to tell of that, and carries the rows.
    const scrolled = () => {
      const now = read();
      const still = [...now].every(
        ([row, { top, height }]) =>
          places.get(row)?.height === height &&
          (row.closest(".co-order-pay") || places.get(row)?.top === top)
      );
      if (still && now.size === places.size) places = now;
    };
    places = read();
    observer.observe(body);
    added.observe(card, { childList: true, subtree: true });
    watch();
    card.addEventListener("pointerdown", touch, { capture: true, passive: true });
    card.addEventListener("keydown", touch, { capture: true });
    card.addEventListener("scroll", scrolled, { capture: true, passive: true });
    return () => {
      observer.disconnect();
      added.disconnect();
      for (const animation of running.values()) animation.cancel();
      card.removeAttribute(MOVING);
      card.removeEventListener("pointerdown", touch, { capture: true });
      card.removeEventListener("keydown", touch, { capture: true });
      card.removeEventListener("scroll", scrolled, { capture: true });
    };
  };
}
