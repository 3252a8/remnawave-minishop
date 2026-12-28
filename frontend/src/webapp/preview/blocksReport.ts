/**
 * What the preview does for the open row of «Order» in the theme editor: brings its block
 * into sight and tells the editor which blocks of the screen are drawn now and how high, for
 * the offer to put one beside another (`lib/admin/themeRowPartner.ts`).
 */
import { previewFocus, reportBlocks } from "$lib/webapp/builderPreview.svelte";

/** The menu of a phone lies over the bottom of the screen. */
const BOTTOM = 110;

function blockOf(type: string): Element | null {
  const marks = [...document.querySelectorAll<HTMLElement>("[data-preview-block]")];
  const mark = marks.find((node) => node.dataset.previewBlock === type);
  if (!mark?.hidden) return mark ?? null;
  const cell = mark.closest("[data-block]");
  if (cell) return cell;
  for (let next = mark.nextElementSibling; next; next = next.nextElementSibling)
    if (next.getClientRects().length) return next;
  return null;
}

/** What scrolls the screen: on a phone the home screen is a box of its own, else the page. */
function scrollerOf(node: Element): Element {
  for (let box = node.parentElement; box && box !== document.body; box = box.parentElement)
    if (
      box.scrollHeight > box.clientHeight + 1 &&
      /auto|scroll/.test(getComputedStyle(box).overflowY)
    )
      return box;
  return document.scrollingElement ?? document.documentElement;
}

const drawn = () => new Promise((done) => requestAnimationFrame(done));

/**
 * Scrolls the page of the frame alone: `scrollIntoView` moves the editor around it too. An
 * example comes with its code: the block is waited for, for a second at most.
 */
export async function showBlock(type: string): Promise<void> {
  let block: Element | null = null;
  let box: DOMRect | undefined;
  for (let frame = 0; frame < 60 && !box?.height; frame += 1) {
    await drawn();
    if (previewFocus.block !== type) return;
    block = blockOf(type);
    box = block?.getBoundingClientRect();
  }
  if (!block || !box?.height) return;
  const room = window.innerHeight - BOTTOM;
  if (box.top >= 0 && box.bottom <= room) return;
  const top = box.height < room ? (room - box.height) / 2 : 12;
  scrollerOf(block).scrollBy({ top: box.top - top, behavior: "instant" });
}

/** Whether a block draws nothing between its marks (ScreenComposition.svelte), now and later. */
export function watchEmpty(start: HTMLElement, say: (empty: boolean) => void): () => void {
  const look = () => {
    let next = start.nextElementSibling;
    while (next && !next.matches("[data-preview-end], :not([hidden], :empty)"))
      next = next.nextElementSibling;
    say(!next || next.matches("[data-preview-end]"));
  };
  const watch = new MutationObserver(look);
  watch.observe(start.parentElement!, {
    childList: true,
    subtree: true,
    attributeFilter: ["hidden"],
  });
  look();
  return () => watch.disconnect();
}

/** Says the blocks drawn in the cells of a screen, and again whenever they change. */
export function watchBlocks(grid: HTMLElement): () => void {
  let said = "";
  const say = () => {
    const heights: Record<string, number> = {};
    for (const cell of grid.children)
      if (cell instanceof HTMLElement && cell.dataset.block && cell.offsetHeight > 1)
        heights[cell.dataset.block] = cell.offsetHeight;
    const scroller = scrollerOf(grid);
    const full = scroller.scrollHeight > scroller.clientHeight + 1;
    const now = JSON.stringify([heights, full]);
    if (now === said) return;
    said = now;
    reportBlocks(heights, full);
  };
  const sizes = new ResizeObserver(say);
  const follow = () => {
    sizes.disconnect();
    for (const cell of [grid, ...grid.children]) sizes.observe(cell);
  };
  const cells = new MutationObserver(follow);
  cells.observe(grid, { childList: true });
  follow();
  return () => {
    sizes.disconnect();
    cells.disconnect();
  };
}
