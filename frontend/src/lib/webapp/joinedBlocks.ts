/**
 * The blocks of a screen whose theme leaves no gap between them (`spacing.gap` 0) read as
 * one surface: a line between two of them is drawn once, round corners stay only at the
 * outside (styles/theme-composition.css, `data-join`). Which side of a surface meets
 * another depends on the widths, on what is hidden today and on the pages of plugins, so
 * it is measured, not told by the order.
 */
import { isDrawn } from "$lib/visible";

export type Box = { left: number; right: number; top: number; bottom: number };
type Side = "top" | "right" | "bottom" | "left";

/** Two edges this near touch: rounding of the shares of a row. */
const TOUCH = 1.6;
/** Edges that only meet at a corner do not join. */
const ALONG = 4;

/** The sides of every box at which another one touches it. */
export function joinedSides(boxes: readonly Box[]): Side[][] {
  return boxes.map((box) => {
    const sides = new Set<Side>();
    for (const other of boxes) {
      if (other === box) continue;
      const across = Math.min(box.right, other.right) - Math.max(box.left, other.left) > ALONG;
      const down = Math.min(box.bottom, other.bottom) - Math.max(box.top, other.top) > ALONG;
      if (across && Math.abs(other.bottom - box.top) < TOUCH) sides.add("top");
      if (across && Math.abs(other.top - box.bottom) < TOUCH) sides.add("bottom");
      if (down && Math.abs(other.right - box.left) < TOUCH) sides.add("left");
      if (down && Math.abs(other.left - box.right) < TOUCH) sides.add("right");
    }
    return [...sides];
  });
}

/** How deep a block wraps its surfaces: a cell, a group, a plugin's page and its root. */
const DEPTH = 5;

/** The surfaces of the blocks: the first elements inward with a border or a fill. */
export function surfacesOf(node: Element, depth = 0, out: HTMLElement[] = []): HTMLElement[] {
  for (const child of Array.from(node.children)) {
    if (!(child instanceof HTMLElement) || !isDrawn(child)) continue;
    const style = getComputedStyle(child);
    if (style.position === "absolute" || style.position === "fixed") continue;
    const filled =
      style.backgroundImage !== "none" || !/(, 0\)|\/ 0\))$/.test(style.backgroundColor);
    // A line between two blocks is no surface.
    if (child.offsetHeight < 3) continue;
    if (filled || parseFloat(style.borderTopWidth) > 0) out.push(child);
    else if (depth < DEPTH) surfacesOf(child, depth + 1, out);
  }
  return out;
}

function join(container: HTMLElement): void {
  for (const node of container.querySelectorAll("[data-join]")) node.removeAttribute("data-join");
  const surfaces = surfacesOf(container);
  const sides = joinedSides(surfaces.map((node) => node.getBoundingClientRect()));
  surfaces.forEach((node, index) => {
    if (sides[index].length) node.setAttribute("data-join", sides[index].join(" "));
  });
}

/** Attached to the blocks of a screen without a gap: joins them now and as they change. */
export function joinedBlocks(container: HTMLElement): () => void {
  const update = () => join(container);
  update();
  const size = new ResizeObserver(update);
  size.observe(container);
  const content = new MutationObserver(update);
  // A block of another width meets others at once, though the container keeps its size.
  const attributeFilter = ["hidden", "data-width", "data-phone-width"];
  content.observe(container, { attributeFilter, childList: true, subtree: true });
  return () => {
    size.disconnect();
    content.disconnect();
    for (const node of container.querySelectorAll("[data-join]")) node.removeAttribute("data-join");
  };
}
