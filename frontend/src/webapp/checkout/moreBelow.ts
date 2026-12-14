/** Marks a scrolling column while some of it is below its edge, for an arrow to say so. */
export function moreBelow(column: HTMLElement): () => void {
  const mark = () => {
    const rest = column.scrollHeight - column.clientHeight - column.scrollTop;
    column.toggleAttribute("data-more", rest > 12);
  };
  const observer = new ResizeObserver(mark);
  observer.observe(column);
  for (const row of column.children) observer.observe(row);
  column.addEventListener("scroll", mark, { passive: true });
  return () => {
    observer.disconnect();
    column.removeEventListener("scroll", mark);
  };
}
