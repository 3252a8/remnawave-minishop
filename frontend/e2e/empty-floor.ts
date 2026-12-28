/**
 * The largest empty floor of the card, in pixels of height: a clear strip over half of its
 * width; `foot`: the one in the bottom corner. A card whose content went to
 * the blocks beside it must not keep the place of it. `things`: what takes a place besides
 * the words; a figure over the words has their whole row. It runs in the page.
 */
export function emptyFloor(
  card: HTMLElement | SVGElement,
  { things, figure: figures, words: spoken }: { things: string; figure: string; words: string }
): { floor: number; foot: number; width: number } {
  const edge = card.getBoundingClientRect();
  const boxes: DOMRect[] = [];
  const texts = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    if (!text.textContent!.trim() || !text.parentElement!.checkVisibility()) continue;
    const range = document.createRange();
    range.selectNodeContents(text);
    boxes.push(...range.getClientRects());
  }
  for (const node of card.querySelectorAll(things))
    if (node.checkVisibility()) boxes.push(node.getBoundingClientRect());
  // Over the words the figure has the row to itself: the light of its glass is around it.
  const figure = card.querySelector(figures)?.getBoundingClientRect();
  const words = card.querySelector(spoken)?.getBoundingClientRect();
  if (figure && words && words.top > figure.top + figure.height * 0.6)
    boxes.push(new DOMRect(edge.x, edge.y, edge.width, words.top - edge.y));
  const step = 4;
  const [columns, rows] = [Math.floor(edge.width / step), Math.floor(edge.height / step)];
  const heights = Array<number>(columns).fill(0);
  const least = Math.ceil(columns * 0.5);
  let [most, foot] = [0, 0];
  for (let row = 0; row < rows; row += 1) {
    const y = edge.top + (row + 0.5) * step;
    const across = boxes.filter((box) => box.top < y && box.bottom > y);
    for (let column = 0; column < columns; column += 1) {
      const x = edge.left + (column + 0.5) * step;
      heights[column] = across.some((box) => box.left < x && box.right > x)
        ? 0
        : heights[column] + 1;
    }
    foot = Math.min(...heights.slice(-least));
    for (let from = 0; from + least <= columns; from += 1)
      most = Math.max(most, Math.min(...heights.slice(from, from + least)));
  }
  return { floor: most * step, foot: foot * step, width: edge.width };
}
