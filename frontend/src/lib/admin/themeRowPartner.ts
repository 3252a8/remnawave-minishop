/**
 * A block made narrower than its row leaves a hole beside it until another block is made to
 * fit: the editor offers the next one or the one before in one press — the one nearer in
 * height, so the row does not end ragged.
 */
import { blockRows, COLUMNS } from "$lib/theme/blockRows";
import type { BlockWidth, CompositionBlock } from "$lib/theme/composition";
import { isPhoneWidth, type PhoneWidth } from "$lib/theme/phoneWidths";
import type { DeviceWidth } from "./themeBlockWidths";

type Row = Pick<CompositionBlock<string>, "type" | "hidden" | "width">;
export type RowPartner = { type: string; choice: DeviceWidth };

export function rowPartner(
  rows: readonly Row[],
  type: string,
  device: "phone" | "desktop",
  {
    onPhone,
    drawn,
    whole,
  }: {
    /** The widths a phone draws the blocks in (`drawnOnPhone()`). */
    onPhone: ReadonlyMap<string, PhoneWidth>;
    /** The blocks the preview draws now, with their heights (`themeDrawnBlocks.svelte.ts`). */
    drawn: Readonly<Record<string, number>>;
    /** Blocks that keep a row of their own there. */
    whole: readonly string[];
  }
): RowPartner | null {
  const widthOf = (row: Row): BlockWidth =>
    (device === "phone" ? onPhone.get(row.type) : row.width) ?? 6;
  const cells = rows.filter((row) => !row.hidden && (row.type === type || row.type in drawn));
  const lines = blockRows(cells, widthOf);
  const at = lines.findIndex((line) => line.some((row) => row.type === type));
  if (at < 0) return null;
  const free = COLUMNS - lines[at].reduce((sum, row) => sum + widthOf(row), 0);
  if (free < 2 || (device === "phone" && !isPhoneWidth(free))) return null;
  // A pair is not broken for it: only a block alone in its row comes.
  const uneven = (row: Row) => Math.abs((drawn[row.type] ?? 0) - (drawn[type] ?? 0));
  const [beside] = [lines[at + 1], lines[at - 1]]
    .flatMap((line) => (line?.length === 1 && !whole.includes(line[0].type) ? line : []))
    .sort((a, b) => uneven(a) - uneven(b));
  if (!beside) return null;
  return { type: beside.type, choice: { device, width: free } as DeviceWidth };
}
