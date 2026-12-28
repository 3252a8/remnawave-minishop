/**
 * Keeps the words of a view whole: a name or a number too wide for its place in the theme's
 * font gets smaller until its longest word fits. The sizes of the style sheets are right for
 * the fonts of the core; a font of the theme may be half as wide again, so what is drawn is
 * measured. A word that does not fit at the smallest size either ends with an ellipsis.
 */
const SMALLEST = 12;
/** A fact is small already. */
const SMALLEST_FACT = 11;
/** The large words of the views, and what stands beside them in the same line. */
const FITTED =
  ".home-name, .home-print-name, .home-figure-headline, .home-scale-date, .home-ticket-term b, " +
  ".home-ring-term b, .home-large-figure b, .home-line-text > .home-note, .fact-list > li > span, " +
  ".home-figure strong[data-fit], .devices-tile .devices-open, .devices-focus-text > h2, " +
  ".gift-box-name, .gift-box-others strong, .gift-box-others .bonus-note, .settings-pass-name, " +
  ".settings-tile .settings-open, .settings-tile-value";

/** The longest word of `node` as it would stand on one line. */
function longestWord(node: HTMLElement): number {
  const range = document.createRange();
  const texts = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  let most = 0;
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    // A label for a screen reader takes no place.
    if (text.parentElement?.closest(".sr-only")) continue;
    // Words joined by a space that does not break are one: «5 devices».
    for (const word of (text.textContent ?? "").matchAll(/(?:\S|\u00a0)+/g)) {
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      // A word broken over two lines is as long as its pieces together.
      const wide = [...range.getClientRects()].reduce((sum, rect) => sum + rect.width, 0);
      most = Math.max(most, wide);
    }
  }
  return most;
}

/** A range or a sum is one word however it is written: `data-fit="line"`. */
function wordOf(node: HTMLElement): number {
  if (node.dataset.fit !== "line") return longestWord(node);
  const range = document.createRange();
  range.selectNodeContents(node);
  return range.getBoundingClientRect().width;
}

/** The place a word has: its block, or its line without the words beside it. */
function placeOf(node: HTMLElement): number {
  if (node.localName !== "b") {
    const { paddingLeft, paddingRight } = getComputedStyle(node);
    return node.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight);
  }
  const line = node.parentElement!;
  // Inside a ring a line is shorter than the ring is wide.
  if (line.matches(".home-ring-term")) return line.parentElement!.clientWidth * 0.68;
  const style = getComputedStyle(line);
  const beside = [...line.children].filter(
    (other) => other !== node && (other as HTMLElement).offsetWidth > 0
  ) as HTMLElement[];
  const inLine = style.display === "flex" && !style.flexDirection.startsWith("column");
  const taken = beside.reduce(
    (sum, other) => sum + other.offsetWidth + (parseFloat(style.columnGap) || 0),
    0
  );
  // A place as wide as its number says itself how wide it may be.
  const most = parseFloat(style.maxWidth) || line.clientWidth;
  return most - (inLine ? taken : 0);
}

function fit(node: HTMLElement): void {
  node.style.fontSize = "";
  node.classList.remove("is-cut");
  const place = placeOf(node);
  if (place <= 0) return;
  const smallest = node.matches(".fact-list *") ? SMALLEST_FACT : SMALLEST;
  for (let round = 0; round < 3; round += 1) {
    const word = wordOf(node);
    // A hair to spare: a word as wide as its place is broken by the rounding.
    if (word <= place - 0.5) return;
    const size = parseFloat(getComputedStyle(node).fontSize);
    if (size <= smallest) break;
    node.style.fontSize = `${Math.max(smallest, Math.floor(((size * (place - 1)) / word) * 10) / 10)}px`;
  }
  if (wordOf(node) > place) node.classList.add("is-cut");
}

/** Attached to the root of a view: fits its words now, and as they and their place change. */
export function fitWords(root: HTMLElement): () => void {
  let width = -1;
  let stopped = false;
  const all = () => {
    if (stopped) return;
    for (const node of root.querySelectorAll<HTMLElement>(FITTED)) fit(node);
  };
  const sizes = new ResizeObserver(() => {
    if (root.clientWidth === width) return;
    width = root.clientWidth;
    all();
  });
  sizes.observe(root);
  const words = new MutationObserver(all);
  words.observe(root, { childList: true, characterData: true, subtree: true });
  // The font of the theme may come after the first frame, and another theme after that.
  const fonts = document.fonts;
  const looks = new MutationObserver(() => requestAnimationFrame(all));
  looks.observe(document.documentElement, { attributes: true });
  fonts?.addEventListener("loadingdone", all);
  return () => {
    stopped = true;
    sizes.disconnect();
    words.disconnect();
    looks.disconnect();
    fonts?.removeEventListener("loadingdone", all);
  };
}
