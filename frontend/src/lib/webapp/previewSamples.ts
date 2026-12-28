/**
 * The blocks the theme editor's preview draws by an example: the one whose row is open in
 * «Order» and those of its row on the screen. A block with nothing to show for the demo's
 * customer takes no place, so its width and view would seem to do nothing, and a row half
 * empty is drawn as another one (`filledRows()`).
 */
import { blockRows } from "$lib/theme/blockRows";
import type { ComposedCell } from "$lib/theme/composition";
import { phoneWidthOf } from "$lib/theme/phoneWidths";

const NONE: ReadonlySet<string> = new Set();

export function sampledBlocks(
  cells: readonly Pick<ComposedCell, "type" | "width" | "phone_width">[],
  /** The block of the open row; "" for none. */
  focus: string,
  /** A computer (1024 px): the rows of its widths. */
  wide: boolean
): ReadonlySet<string> {
  if (!focus) return NONE;
  const rows = blockRows(cells, wide ? (cell) => cell.width : phoneWidthOf);
  const row = rows.find((cells) => cells.some((cell) => cell.type === focus));
  return row ? new Set(row.map((cell) => cell.type)) : NONE;
}
