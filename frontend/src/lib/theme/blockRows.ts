/**
 * The rows a list of blocks makes on the grid of six columns: a block that does not fit
 * the row begun starts the next one, as the lines of `theme-composition.css` do.
 */
export const COLUMNS = 6;

export function blockRows<C>(cells: readonly C[], widthOf: (cell: C) => number): C[][] {
  const rows: C[][] = [];
  let free = 0;
  for (const cell of cells) {
    const width = widthOf(cell);
    if (!rows.length || width > free) {
      rows.push([]);
      free = COLUMNS;
    }
    rows[rows.length - 1].push(cell);
    free -= width;
  }
  return rows;
}
