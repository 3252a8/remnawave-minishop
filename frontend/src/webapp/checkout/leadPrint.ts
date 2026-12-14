/** Letters of small print that fit beside the number and the cross on any phone. */
const CAPTION_LINE = 17;
/** The same where the number is small as well. */
export const WIDE_CAPTION_LINE = 22;

/** The name of a screen in small print: one line, or two of about the same length. */
export function captionLines(title: string, letters = CAPTION_LINE): string[] {
  const words = title.trim().split(/\s+/);
  if (title.trim().length <= letters || words.length < 2) return [title.trim()];
  const cuts = words.slice(1).map((_, index) => {
    const lines = [words.slice(0, index + 1).join(" "), words.slice(index + 1).join(" ")];
    return { lines, longest: Math.max(...lines.map((line) => line.length)) };
  });
  return cuts.reduce((best, cut) => (cut.longest <= best.longest ? cut : best)).lines;
}

/** Letters about half as wide again as the others, the Cyrillic ones by their codes. */
const WIDE = /[mw@\u0436\u043c\u0444\u0448\u0449\u044b\u044e]/i;

/**
 * The longest word of a name, in letters of ordinary width. It sets the print:
 * names wrap between words, never inside one.
 */
export function longestWord(name: string): number {
  const width = (word: string) =>
    Array.from(word).reduce((sum, letter) => sum + (WIDE.test(letter) ? 1.4 : 1), 0);
  return Math.max(4, ...name.split(/[\s-]+/).map(width));
}

/** Lines a long name of a tariff may take in poster print. */
const MAX_LINES = 3;

/**
 * How many letters the print of a poster's title is counted for: the whole name
 * of a short one, and for a name that wraps its longest word or an even share of
 * the lines. Words never break inside.
 */
export function leadLetters(title: string): number {
  const letters = Array.from(title.trim());
  const words = title.trim().split(/[\s-]+/);
  const word = Math.max(0, ...words.map((item) => Array.from(item).length));
  if (words.length < 2 || letters.length <= 12) return Math.max(1, letters.length);
  return Math.max(word, Math.ceil(letters.length / Math.min(words.length, MAX_LINES)));
}
