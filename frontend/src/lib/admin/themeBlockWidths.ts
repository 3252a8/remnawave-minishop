/**
 * The width of a block in the theme editor: one for a phone, one for a computer, on every
 * screen and for the blocks of plugins. What is shown for a phone is what the screen draws
 * there (`phoneWidths.ts`), set by the theme or not, and a change for one device leaves the
 * other as it was.
 */
import {
  changed,
  filledRows,
  type BlockWidth,
  type CompositionBlock,
} from "$lib/theme/composition";
import { phoneCells, phoneWidthOf, type PhoneWidth } from "$lib/theme/phoneWidths";
import { isPluginBlock } from "$lib/theme/pluginBlocks";
import type { Translate } from "$lib/webapp/types";
import type { CabinetPluginBlock } from "./themePluginBlocks";
import { keptOver, placedRow } from "./themePluginOrder";

type Row = CompositionBlock<string>;
/** A device and the width a block takes there. */
export type DeviceWidth =
  { device: "phone"; width: PhoneWidth } | { device: "desktop"; width: BlockWidth };
type BlockWidthsOf = { list?: "phone" | "desktop"; plugins?: readonly CabinetPluginBlock[] };

/** The width every block of a list is drawn in on a phone. */
export function drawnOnPhone(blocks: readonly Row[]): Map<string, PhoneWidth> {
  // A logo standing first is drawn over the grid.
  const cells = blocks.filter(({ type, hidden }, at) => !hidden && !(type === "logo" && at === 0));
  const drawn = phoneCells(cells, filledRows(cells));
  return new Map(
    blocks.map((block) => [block.type, drawn.get(block.type)?.drawn ?? phoneWidthOf(block)])
  );
}

/** The list with `phone_width` only where the core would draw another width than `wanted`. */
function settled<B extends Row>(blocks: readonly B[], wanted: Map<string, PhoneWidth>): B[] {
  let out = blocks.map((block) => (block.phone_width ? bare(block) : block));
  // Every step settles one block for good: a width of its own is drawn as it is.
  for (;;) {
    const drawn = drawnOnPhone(out);
    const other = out.find(({ type }) => drawn.get(type) !== wanted.get(type));
    if (!other) return out;
    const patch = { phone_width: wanted.get(other.type) } as Partial<B>;
    out = changed(out, other.type, patch);
  }
}

function bare<B extends Row>(block: B): B {
  const { phone_width: _, ...rest } = block;
  return rest as B;
}

/**
 * A list with the width of a block on one of the devices; a block of a plugin is written in
 * it. The phone's list is a computer's too while that has none of its own (`desktop`).
 */
export function withBlockWidth<B extends Row>(
  blocks: readonly B[],
  type: string,
  choice: DeviceWidth,
  { list = "phone", plugins = [] }: BlockWidthsOf = {}
): B[] {
  const placed = isPluginBlock(type)
    ? placedRow(blocks, plugins, type)
    : choice.width === 6
      ? blocks
      : keptOver(blocks, plugins, type);
  if (list === "desktop") return widened(placed, type, choice.width);
  const before = drawnOnPhone(blocks);
  const wanted = new Map(placed.map((block) => [block.type, before.get(block.type) ?? 6]));
  if (choice.device === "phone") return settled(placed, wanted.set(type, choice.width));
  return settled(widened(placed, type, choice.width), wanted);
}

/**
 * A list with a setting of a block; a block of a plugin that no list names yet is written in
 * it where it stands, and the blocks round it keep their widths on a phone.
 */
export function withBlockSetting<B extends Row>(
  blocks: readonly B[],
  type: string,
  change: Partial<B>,
  { list = "phone", plugins = [] }: BlockWidthsOf = {}
): B[] {
  if (!isPluginBlock(type)) return changed(blocks, type, change);
  const placed = changed(placedRow(blocks, plugins, type), type, change);
  if (list === "desktop") return placed;
  const before = drawnOnPhone(blocks);
  return settled(placed, new Map(placed.map((row) => [row.type, before.get(row.type) ?? 6])));
}

/** The whole row is written as no width. */
function widened<B extends Row>(blocks: readonly B[], type: string, width: BlockWidth): B[] {
  return changed(blocks, type, { width: width === 6 ? undefined : width } as Partial<B>);
}

/** A computer's own list starts as the phone's: the widths on a phone stay there. */
export function forDesktop<B extends Row>(blocks: readonly B[]): B[] {
  return blocks.map(bare);
}

/**
 * The widths a list says: the phone's says a computer's too while that has no own list. None
 * where no width shows (the logo over the blocks).
 */
export type RowWidths = { phone?: PhoneWidth; desktop?: BlockWidth };
export function rowWidths(
  { type, width = 6 }: Pick<Row, "type" | "width">,
  drawn: ReadonlyMap<string, PhoneWidth>,
  list: "phone" | "desktop",
  separate: boolean
): RowWidths {
  if (list === "desktop") return { desktop: width };
  const phone = drawn.get(type) ?? 6;
  return separate ? { phone } : { phone, desktop: width };
}

/** The widths in words: of a device alone, or of both when they differ. */
export function widthSummary(at: Translate, { phone, desktop }: RowWidths): string {
  const short = (width: BlockWidth) => at(`theme_builder_home_width_short_${width}`);
  if (phone && desktop && phone !== desktop)
    return at("theme_builder_width_short_both", { phone: short(phone), desktop: short(desktop) });
  return short(phone ?? desktop ?? 6);
}
