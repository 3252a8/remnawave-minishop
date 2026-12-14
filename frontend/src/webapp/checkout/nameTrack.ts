/**
 * The names of tariffs in one row that turns: the chosen one in the middle in full
 * size, the others smaller on both sides of it. The row is counted, not laid out,
 * so turning it moves ready layers.
 */

/** The size of a name that is not chosen, and the air between two, in pixels. */
export const NAME_TRACK = { scale: 0.68, gap: 20 };

/** The middles of the names from the middle of the row when the one at `chosen` is in front. */
function middles(widths: readonly number[], chosen: number): number[] {
  const { scale, gap } = NAME_TRACK;
  const drawn = widths.map((width, index) => (index === chosen ? width : width * scale));
  let edge = 0;
  const lefts = drawn.map((width) => {
    const left = edge;
    edge += width + gap;
    return left + width / 2;
  });
  return lefts.map((middle) => middle - (lefts[chosen] ?? 0));
}

/** Where every name stands while the row is at `position`: 1.5 is halfway from the second to the third. */
export function nameTrack(
  widths: readonly number[],
  position: number
): { x: number; scale: number; away: number }[] {
  const last = widths.length - 1;
  const at = Math.max(0, Math.min(last, position));
  const from = Math.min(Math.floor(at), Math.max(0, last - 1));
  const share = at - from;
  // Past the first and the last name the row goes on a little and comes back.
  const pull = position - at;
  const before = middles(widths, from);
  const after = middles(widths, Math.min(last, from + 1));
  return widths.map((width, index) => {
    const away = Math.min(1, Math.abs(index - at));
    return {
      x: before[index] + (after[index] - before[index]) * share - pull * width,
      scale: 1 - away * (1 - NAME_TRACK.scale),
      away,
    };
  });
}
