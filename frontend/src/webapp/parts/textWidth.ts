/**
 * How wide a text is in its own font, in ems: the print of a tile is as large as its
 * longest value allows, and letters counted one by one are wrong for every other font.
 */

/** Before the font is known: figures are narrower than letters, spaces are thin. */
export function guessedEms(text: string): number {
  return Array.from(text).reduce(
    (sum, letter) => sum + (/\d/.test(letter) ? 0.6 : /[\s.,:]/.test(letter) ? 0.3 : 0.66),
    0
  );
}

let context: CanvasRenderingContext2D | null | undefined;

/** The width of the longest of these texts in the font of a node. */
export function measuredEms(texts: readonly string[], node: Element): number {
  context ??= document.createElement("canvas").getContext("2d");
  const { fontFamily, fontWeight, fontSize } = getComputedStyle(node);
  const size = Number.parseFloat(fontSize);
  if (!context || !size) return Math.max(...texts.map(guessedEms));
  context.font = `${fontWeight} ${size}px ${fontFamily}`;
  return Math.max(...texts.map((text) => context!.measureText(text).width)) / size;
}
