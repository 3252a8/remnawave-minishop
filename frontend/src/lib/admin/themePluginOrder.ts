/**
 * The blocks of plugins as rows of «Order». A block no list names stands where its plugin
 * put it: beside the block of its point, or at an end of the screen. The first change of a
 * row writes the block in the list; the blocks that shared its place and now stand on the
 * other side of it are written too, only with their place (`kept`), so they do not move.
 */
import { changed, moved, type CompositionBlock } from "$lib/theme/composition";
import { isPluginBlock, type PluginScreen } from "$lib/theme/pluginBlocks";
import type { ThemeBuilder } from "$lib/theme/builder";
import type { Translate } from "$lib/webapp/types";
import { isMovable, pluginRows, type CabinetPluginBlock } from "./themePluginBlocks";

type Row = Pick<
  CompositionBlock<string>,
  "type" | "width" | "phone_width" | "hidden" | "kept" | "picture"
>;

/** The core's block of a point; a point of the whole screen has none. */
const HOSTS: Record<string, string> = {
  summary: "subscription",
  balance: "subscription",
  status: "server_status",
  content: "",
  cards: "",
  actions: "",
};
const pointOf = (plugin: CabinetPluginBlock) => plugin.target.split(".").at(-1) ?? "";
const hostOf = (plugin: CabinetPluginBlock) => HOSTS[pointOf(plugin)] ?? pointOf(plugin);
/** Over the host or the whole screen; what is under the screen is always at the bottom. */
const isBefore = (plugin: CabinetPluginBlock) =>
  plugin.placement === "before" && (hostOf(plugin) !== "" || pointOf(plugin) === "content");

/** The movable blocks of a screen in the order the Mini App draws them. */
export function movablePlugins(
  blocks: readonly CabinetPluginBlock[],
  screen: string
): CabinetPluginBlock[] {
  const ends = ["content", "cards", "actions"];
  return blocks
    .filter((item) => item.screen === screen && isMovable(item))
    .sort(
      (a, b) =>
        ends.indexOf(pointOf(a)) - ends.indexOf(pointOf(b)) ||
        a.order - b.order ||
        a.block.localeCompare(b.block)
    );
}

/** A plugin's row for the list: the eye is the theme's for the whole screen. */
export function pluginItem(
  at: Translate,
  builder: ThemeBuilder,
  plugin: CabinetPluginBlock,
  /** Its widths in words (`widthSummary()`). */
  width: string,
  blocks: readonly Row[],
  nameOf: (type: string) => string
) {
  const [row] = pluginRows(builder, [plugin], plugin.screen as PluginScreen);
  // The plugin shows it with the core's block: without one it is not on the screen.
  const alone = blocks.some((block) => block.type === hostOf(plugin) && block.hidden);
  const shown = alone
    ? at("theme_builder_plugin_with", { block: nameOf(hostOf(plugin)) })
    : [
        at("theme_builder_plugin_row"),
        width,
        ...(blocks.some((block) => block.type === plugin.block && block.picture)
          ? [at("theme_builder_picture_has")]
          : []),
      ].join(" · ");
  return {
    key: plugin.block as string,
    name: row.name,
    note: row.hidden ? at("theme_builder_home_block_hidden") : shown,
    hidden: row.hidden,
    dim: alone,
    hideable: true,
    expandable: true,
  };
}

function allRows<B extends Row>(blocks: readonly B[], plugins: readonly CabinetPluginBlock[]): B[] {
  const beside = (host: string, before: boolean) =>
    plugins
      .filter((item) => hostOf(item) === host && isBefore(item) === before)
      .filter((item) => !blocks.some((block) => block.type === item.block))
      .map((item) => ({ type: item.block }) as unknown as B);
  return [
    ...beside("", true),
    ...blocks.flatMap((block) => [
      ...beside(block.type, true),
      block,
      ...beside(block.type, false),
    ]),
    ...beside("", false),
  ];
}

const besideOf = (blocks: readonly Row[], plugins: readonly CabinetPluginBlock[], host: string) =>
  plugins.filter(
    (item) => hostOf(item) === host && !blocks.some((block) => block.type === item.block)
  );

/**
 * The list with the blocks of plugins over a core's block written in their place: a part of
 * the row is given to the block alone. What a plugin puts under it stays with it, else it
 * would part the block from its neighbour in the row.
 */
export function keptOver<B extends Row>(
  blocks: readonly B[],
  plugins: readonly CabinetPluginBlock[],
  type: string
): B[] {
  const over = besideOf(blocks, plugins, type).filter(isBefore);
  return blocks.flatMap((block) =>
    block.type === type
      ? [...over.map((item) => ({ type: item.block, kept: true }) as unknown as B), block]
      : [block]
  );
}

/** The row whose place a plugin's block takes: its own, or the core's block it stands with. */
export function placeOf<B extends Pick<Row, "type" | "width">>(
  row: B,
  blocks: readonly B[],
  plugins: readonly CabinetPluginBlock[]
): B {
  const own = plugins.find((item) => item.block === row.type);
  if (!own || blocks.some((block) => block.type === row.type)) return row;
  return blocks.find((block) => block.type === hostOf(own)) ?? row;
}

/** The rows of a list: its blocks and the blocks of plugins; one whose plugin is gone is not. */
export function orderRows<B extends Row>(
  blocks: readonly B[],
  plugins: readonly CabinetPluginBlock[]
): B[] {
  return allRows(blocks, plugins).filter(
    ({ type }) => !isPluginBlock(type) || plugins.some((item) => item.block === type)
  );
}

/** The list to write for the rows as they stand now. */
function listOf<B extends Row>(
  rows: readonly B[],
  plugins: readonly CabinetPluginBlock[],
  listed: ReadonlySet<string>
): B[] {
  const pluginAt = (index: number) =>
    rows[index] && !listed.has(rows[index].type)
      ? plugins.find((item) => item.block === rows[index].type)
      : undefined;
  const inPlace = (index: number) => {
    const own = pluginAt(index)!;
    // Towards the host past the blocks that share the place; past the end for the screen's.
    const step = (hostOf(own) !== "") === isBefore(own) ? 1 : -1;
    let at = index + step;
    for (let next = pluginAt(at); next; next = pluginAt(at)) {
      if (hostOf(next) !== hostOf(own) || isBefore(next) !== isBefore(own)) return false;
      at += step;
    }
    return (rows[at]?.type ?? "") === hostOf(own);
  };
  return rows.flatMap((row, index) => {
    if (!pluginAt(index)) return [row];
    return inPlace(index) ? [] : [{ type: row.type, kept: true } as B];
  });
}

const placedOf = (blocks: readonly Row[]) =>
  new Set(blocks.filter((block) => !block.kept).map((block) => block.type));

/** A row moved to the place of another one; a core's block takes the plugins beside it along. */
export function movedRow<B extends Row>(
  blocks: readonly B[],
  plugins: readonly CabinetPluginBlock[],
  from: number,
  to: number
): B[] {
  const shown = orderRows(blocks, plugins);
  const type = shown[from]?.type;
  const rows = allRows(blocks, plugins);
  const at = (name?: string) => rows.findIndex((row) => row.type === name);
  const [start, end] = [at(type), at(shown[to]?.type)];
  if (start < 0 || end < 0) return [...blocks];
  if (isPluginBlock(type)) {
    const next = changed(moved(rows, start, end), type, { kept: undefined } as Partial<B>);
    return listOf(next, plugins, placedOf(blocks).add(type));
  }
  // Past the plugins beside it the block has not moved yet: on to the next one.
  for (let index = end; rows[index]; index += Math.sign(end - start) || rows.length) {
    const next = moved(rows, start, index).filter((row) => blocks.includes(row));
    if (next.some((row, place) => row !== blocks[place])) return next;
  }
  return [...blocks];
}

/** The list with a plugin's row written where it stands, for a setting of its own. */
export function placedRow<B extends Row>(
  blocks: readonly B[],
  plugins: readonly CabinetPluginBlock[],
  type: string
): B[] {
  const rows = changed(allRows(blocks, plugins), type, { kept: undefined } as Partial<B>);
  return listOf(rows, plugins, placedOf(blocks).add(type));
}

/** A plugin's block back in the plugin's own place; those kept because of it go back too. */
export function returnedRow<B extends Row>(
  blocks: readonly B[],
  plugins: readonly CabinetPluginBlock[],
  type: string
): B[] {
  const rest = blocks.filter((block) => block.type !== type);
  const listed = placedOf(rest);
  const rows = allRows(rest, plugins).filter((row) => row.type !== type);
  return listOf(rows, plugins, listed);
}
