/**
 * The columns of a row of choices with no room for one line (BuilderSegmented): even
 * rows, never one choice alone on the last (5 → 3 + 2, not 4 + 1 or 2 + 2 + 1; 6 → 3 + 3).
 * `widths` — the width each choice needs, `room` — the row's inner width, `most` — the
 * most choices to a row (a phone's rows are for a finger).
 * 0 — they fit in one row; 1 — one per row, the last resort.
 */
export function columnsFor(widths: number[], room: number, most = widths.length, gap = 2): number {
  const count = widths.length;
  const line = widths.reduce((sum, width) => sum + width, 0) + gap * (count - 1);
  if (!count || (count <= most && line <= room)) return 0;
  const widest = Math.max(...widths);
  const fits = (columns: number) => widest * columns + gap * (columns - 1) <= room;
  // The fewest rows the widest choice allows, then the choices spread evenly over them.
  let perRow = 1;
  while (perRow < Math.min(count, most) && fits(perRow + 1)) perRow++;
  for (let rows = Math.ceil(count / perRow); rows <= count; rows++) {
    const columns = Math.ceil(count / rows);
    if (columns === 1) return 1;
    if (count % columns !== 1 && fits(columns)) return columns;
  }
  return 1;
}
