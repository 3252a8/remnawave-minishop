/** The most that is added between two blocks, px: further apart they no longer look like one order. */
const MOST = 24;

/**
 * The order of a split window is as high as the window, with the total at its lower edge.
 * What its blocks leave free is shared between them (`--co-air`), or it would all be one
 * hole over the total. The last block is marked, and an order that does not fit is as well:
 * by them the total knows whether it needs a line of its own.
 */
export function orderAir(column: HTMLElement): () => void {
  let last: Element | undefined;

  const share = () => {
    const blocks = [...column.children].filter((block) => (block as HTMLElement).offsetHeight);
    const total = blocks.pop() as HTMLElement | undefined;
    const before = blocks.at(-1) as HTMLElement | undefined;
    if (!total?.matches(".co-order-pay") || !before) return;

    // Measured without the air of the last time, so the answer never depends on it.
    column.style.setProperty("--co-air", "0px");
    const gap = Number.parseFloat(getComputedStyle(column).rowGap) || 0;
    const long = column.scrollHeight > column.clientHeight;
    column.toggleAttribute("data-long", long);
    const free = long ? 0 : total.offsetTop - before.offsetTop - before.offsetHeight - gap;
    const air = Math.max(0, Math.min(MOST, Math.floor(free / blocks.length)));
    column.style.setProperty("--co-air", `${air}px`);

    const inner = [...before.querySelectorAll<HTMLElement>(":scope > .checkout-block")];
    const now = inner.filter((block) => block.offsetHeight).at(-1) || before;
    if (now === last) return;
    last?.removeAttribute("data-last");
    now.setAttribute("data-last", "");
    last = now;
  };

  const observer = new ResizeObserver(share);
  const watch = () => {
    observer.disconnect();
    observer.observe(column);
    for (const block of column.children) observer.observe(block);
  };
  const changed = new MutationObserver(watch);
  changed.observe(column, { childList: true });
  watch();
  return () => {
    observer.disconnect();
    changed.disconnect();
  };
}
