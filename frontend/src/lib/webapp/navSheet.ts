/**
 * The gestures and the motion of the menu's sheet (`webapp/nav/NavSheet.svelte`): a swipe
 * up on the button raises it, a pull down lowers it, and it moves as the theme says
 * (`--motion-scale`) or not at all where the customer asked for less motion.
 */
import { cubicOut } from "svelte/easing";
import { prefersReducedMotion } from "svelte/motion";
import type { TransitionConfig } from "svelte/transition";

/** A finger that moved less is still a tap. */
const TAP_SLOP = 8;
const SWIPE_UP = 14;
/** How far the sheet is pulled to close; a flick needs less. */
const PULL_CLOSE = 72;
const FLICK_SPEED = 0.5;

/** After a gesture the browser still sends a click to where it began: that one is not a tap. */
function swallowClick(element: HTMLElement): () => void {
  const swallow = (event: MouseEvent) => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  element.addEventListener("click", swallow, { capture: true, once: true });
  // The click comes right after the finger leaves, or never.
  return () => setTimeout(() => element.removeEventListener("click", swallow, true), 60);
}

/** A swipe up over the button calls `open`. */
export function swipeUp(open: () => void) {
  return (element: HTMLElement) => {
    let from: number | null = null;
    let release: (() => void) | null = null;
    const down = (event: PointerEvent) => {
      from = event.isPrimary && event.button === 0 ? event.clientY : null;
      if (from !== null) element.setPointerCapture?.(event.pointerId);
    };
    const move = (event: PointerEvent) => {
      if (from === null || from - event.clientY < SWIPE_UP) return;
      from = null;
      release = swallowClick(element);
      open();
    };
    const up = () => {
      from = null;
      release?.();
      release = null;
    };
    element.addEventListener("pointerdown", down);
    element.addEventListener("pointermove", move);
    element.addEventListener("pointerup", up);
    element.addEventListener("pointercancel", up);
    return () => {
      element.removeEventListener("pointerdown", down);
      element.removeEventListener("pointermove", move);
      element.removeEventListener("pointerup", up);
      element.removeEventListener("pointercancel", up);
    };
  };
}

/** How far down the sheet is pulled now, in pixels. */
const pulled = (sheet: HTMLElement) => parseFloat(sheet.style.translate.split(" ")[1] || "0") || 0;

/**
 * The sheet follows a finger down and closes when it went far or fast enough. Items that do
 * not fit scroll: then only the rest of the sheet, its handle first, is for pulling.
 */
export function pullDown(close: () => void) {
  return (sheet: HTMLElement) => {
    const list = sheet.querySelector<HTMLElement>(".nav-sheet-items");
    let scrolls = false;
    const measure = () => {
      scrolls = Boolean(list && list.scrollHeight > list.clientHeight + 1);
      sheet.toggleAttribute("data-scrolls", scrolls);
    };
    const sizes = new ResizeObserver(measure);
    sizes.observe(sheet);
    measure();

    let from: { y: number; at: number } | null = null;
    let release: (() => void) | null = null;
    const down = (event: PointerEvent) => {
      if (!event.isPrimary || event.button !== 0) return;
      if (scrolls && list?.contains(event.target as Node)) return;
      from = { y: event.clientY, at: event.timeStamp };
    };
    const move = (event: PointerEvent) => {
      if (!from) return;
      const offset = Math.max(0, event.clientY - from.y);
      if (!release) {
        if (offset < TAP_SLOP) return;
        sheet.setPointerCapture?.(event.pointerId);
        sheet.toggleAttribute("data-pulled", true);
        release = swallowClick(sheet);
      }
      sheet.style.translate = `0 ${offset}px`;
    };
    const end = (event: PointerEvent) => {
      const start = from;
      from = null;
      if (!release || !start) return;
      release();
      release = null;
      sheet.toggleAttribute("data-pulled", false);
      const offset = pulled(sheet);
      const speed = offset / Math.max(1, event.timeStamp - start.at);
      if (event.type === "pointerup" && (offset > PULL_CLOSE || speed > FLICK_SPEED)) close();
      else sheet.style.translate = "";
    };
    sheet.addEventListener("pointerdown", down);
    sheet.addEventListener("pointermove", move);
    sheet.addEventListener("pointerup", end);
    sheet.addEventListener("pointercancel", end);
    return () => {
      sizes.disconnect();
      sheet.removeEventListener("pointerdown", down);
      sheet.removeEventListener("pointermove", move);
      sheet.removeEventListener("pointerup", end);
      sheet.removeEventListener("pointercancel", end);
    };
  };
}

function lasts(node: Element, base: number): number {
  if (prefersReducedMotion.current) return 0;
  const scale = parseFloat(getComputedStyle(node).getPropertyValue("--motion-scale"));
  return base * (Number.isFinite(scale) ? scale : 1);
}

/** The sheet rises from the edge and goes down from where the finger left it. */
export function raise(node: HTMLElement): TransitionConfig {
  const from = pulled(node);
  const height = node.offsetHeight;
  return {
    duration: lasts(node, 240),
    easing: cubicOut,
    css: (t) => `translate: 0 ${from * t + height * (1 - t)}px`,
  };
}

/** The shade under it. */
export function dim(node: HTMLElement): TransitionConfig {
  return { duration: lasts(node, 200), css: (t) => `opacity: ${t}` };
}
