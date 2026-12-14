/**
 * A row of choices that may be longer than the window: it keeps the chosen one in
 * sight, says on which side there is more, and a finger that moves it does not turn
 * the poster under it. A row that fits is left as it is.
 */
import { prefersReducedMotion } from "svelte/motion";

export function scrollRow(row: HTMLElement): () => void {
  function mark(): void {
    const left = row.scrollLeft;
    const rest = row.scrollWidth - row.clientWidth - left;
    row.toggleAttribute("data-before", left > 1);
    row.toggleAttribute("data-after", rest > 1);
  }
  function showChosen(behavior: ScrollBehavior): void {
    const chosen = row.querySelector<HTMLElement>('[aria-checked="true"]');
    if (!chosen || row.scrollWidth <= row.clientWidth) return;
    const place = chosen.getBoundingClientRect();
    const box = row.getBoundingClientRect();
    // A preview is drawn scaled down, and a row scrolls by its own pixels.
    const scale = box.width / row.offsetWidth || 1;
    const start = (place.left - box.left) / scale + row.scrollLeft;
    // In the middle, so that a part of both neighbours is seen.
    const before = (row.clientWidth - place.width / scale) / 2;
    row.scrollTo({ left: Math.max(0, start - before), behavior });
  }
  function keep(event: PointerEvent): void {
    if (row.scrollWidth > row.clientWidth + 1) event.stopPropagation();
  }
  const resized = new ResizeObserver(mark);
  resized.observe(row);
  const chosen = new MutationObserver(() =>
    showChosen(prefersReducedMotion.current ? "instant" : "smooth")
  );
  chosen.observe(row, { subtree: true, attributeFilter: ["aria-checked"] });
  row.addEventListener("scroll", mark, { passive: true });
  row.addEventListener("pointerdown", keep);
  showChosen("instant");
  return () => {
    resized.disconnect();
    chosen.disconnect();
    row.removeEventListener("scroll", mark);
    row.removeEventListener("pointerdown", keep);
  };
}
