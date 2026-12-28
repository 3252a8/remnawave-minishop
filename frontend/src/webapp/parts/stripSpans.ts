/**
 * Cells of a strip on a grid of twelve tracks: up to four in a row, and rows
 * that are always full.
 */
export const STRIP_TRACKS = 12;

/** How many cells each row holds: 5 is 3 + 2, 7 is 4 + 3, 9 is 3 + 3 + 3. */
export function stripRows(count: number, most = 4): number[] {
  if (count < 1) return [];
  const rows = Math.ceil(count / most);
  const base = Math.floor(count / rows);
  const longer = count % rows;
  return Array.from({ length: rows }, (_, row) => base + (row < longer ? 1 : 0));
}

/** Tracks of every cell. */
export function stripSpans(count: number, most = 4): number[] {
  return stripRows(count, most).flatMap((size) => Array<number>(size).fill(STRIP_TRACKS / size));
}
