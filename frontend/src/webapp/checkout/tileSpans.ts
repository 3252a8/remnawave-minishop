/**
 * Tiles of a choice (periods, payment methods) on a grid of six tracks: three
 * in a row, and a remainder that fills its rows instead of leaving a hole.
 */
export const TILE_TRACKS = 6;

/** How many tracks each of `count` tiles takes, in order; `twoInRow` for names too long for three. */
export function tileSpans(count: number, twoInRow = false): number[] {
  if (count < 1) return [];
  if (count === 1) return [TILE_TRACKS];
  if (twoInRow) {
    return Array.from({ length: count }, (_, index) =>
      count % 2 === 1 && index === count - 1 ? TILE_TRACKS : 3
    );
  }
  // One left over would stand alone: the last four go two by two.
  const pairs = count % 3 === 1 ? 4 : count % 3 === 2 ? 2 : 0;
  return Array.from({ length: count }, (_, index) => (index < count - pairs ? 2 : 3));
}
