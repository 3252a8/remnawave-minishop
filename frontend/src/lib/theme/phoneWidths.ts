/**
 * The width of a block on a phone: the whole row or half of it. Under 1024 px the cabinet is a
 * phone's column of 440 px, whatever the screen, so a tablet takes the same.
 *
 * A theme says it with `phone_width` (`builder.json`, `layout.<screen>.phone_width`). Without
 * it the core decides: the home's blocks of a number, half a row or less on a computer, stand
 * two in a row, every other block takes the whole one. The screen (`ScreenComposition.svelte`)
 * and the editor read the same answer here, so what is shown as chosen is what is drawn.
 */
import { blockRows } from "./blockRows";
import type { BlockWidth } from "./composition";

export const PHONE_WIDTHS = [6, 3] as const;
export type PhoneWidth = (typeof PHONE_WIDTHS)[number];

/** The home's blocks of a number: half a phone is enough for them. */
const PAIRED: readonly string[] = ["traffic", "premium_traffic", "balance", "devices"];

type Cell<T extends string> = { type: T; width?: BlockWidth; phone_width?: PhoneWidth };

export function isPhoneWidth(value: unknown): value is PhoneWidth {
  return (PHONE_WIDTHS as readonly unknown[]).includes(value);
}

/** The columns of six a block is given on a phone. */
export function phoneWidthOf({ type, width = 6, phone_width }: Cell<string>): PhoneWidth {
  return phone_width ?? (PAIRED.includes(type) && width <= 3 ? 3 : 6);
}

export type PhoneCell = {
  width: PhoneWidth;
  /** It takes the place of a neighbour with nothing to show, as `data-fill` on a computer. */
  fill: boolean;
  /** What it takes with every block of its row there: half a row left alone may grow. */
  drawn: PhoneWidth;
};

/**
 * The blocks as a phone lays them out. `filled` — the blocks of the rows full on a computer
 * (`filledRows()`): without `phone_width` they fill their row on a phone too. Half a row the
 * theme chose stays half; two halves of which it chose one share an empty place.
 */
export function phoneCells<T extends string>(
  cells: readonly Cell<T>[],
  filled: ReadonlySet<T>
): Map<T, PhoneCell> {
  const out = new Map<T, PhoneCell>();
  for (const row of blockRows(cells, phoneWidthOf)) {
    const pair = row.length > 1 && row.some((cell) => cell.phone_width !== undefined);
    for (const cell of row) {
      const width = phoneWidthOf(cell);
      const fill = pair || (cell.phone_width === undefined && filled.has(cell.type));
      out.set(cell.type, { width, fill, drawn: fill && row.length === 1 ? 6 : width });
    }
  }
  return out;
}
