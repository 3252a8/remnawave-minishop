/**
 * «Plugins» of the theme editor: the blocks plugins put on a screen of the cabinet and what
 * the theme does with them (`screens.cabinet.plugins` of `builder.json`,
 * lib/theme/pluginBlocks.ts).
 */
import { keyValue, setKey } from "$lib/builder/edits";
import type { ThemeBuilder } from "$lib/theme/builder";
import {
  hiddenPluginBlocks,
  isPluginBlock,
  type PluginBlock,
  type PluginScreen,
} from "$lib/theme/pluginBlocks";

/** A block of an enabled plugin on a screen, from the admin's list (`user_blocks`). */
export type CabinetPluginBlock = {
  block: PluginBlock;
  screen: string;
  plugin: string;
  label: string;
  /** Its point on the screen, its side of it and its order there. */
  target: string;
  placement: string;
  order: number;
};

/** A row of the card: a block of the screen, or one whose plugin is gone (`missing`). */
export type PluginBlockRow = {
  block: PluginBlock;
  name: string;
  hidden: boolean;
  missing: boolean;
};

const PLUGINS = "screens.cabinet.plugins";

export function cabinetPluginBlocks(inventory: unknown): CabinetPluginBlock[] {
  const installations = (inventory as { installations?: unknown } | null)?.installations;
  const out: CabinetPluginBlock[] = [];
  for (const [id, raw] of Object.entries((installations as Record<string, unknown>) || {})) {
    const item = (raw || {}) as { enabled?: unknown; name?: unknown; user_blocks?: unknown };
    if (item.enabled === false || !Array.isArray(item.user_blocks)) continue;
    const plugin = typeof item.name === "string" && item.name ? item.name : id;
    for (const entry of item.user_blocks as unknown[]) {
      const { block, screen, label, target, placement, order } = (entry || {}) as Record<
        string,
        unknown
      >;
      if (isPluginBlock(block) && typeof screen === "string")
        out.push({
          block,
          screen,
          plugin,
          label: typeof label === "string" ? label : block,
          target: String(target ?? ""),
          placement: String(placement ?? "after"),
          order: typeof order === "number" ? order : 100,
        });
    }
  }
  return out;
}

/** A place inside a card, or in the place of the core's block, does not move. */
export function isMovable({ target, placement }: CabinetPluginBlock): boolean {
  return placement !== "replace" && !target.startsWith("user.devices.card");
}

function listsOf(screen: PluginScreen): string[] {
  const path = `screens.cabinet.${screen === "invite" ? "bonuses" : screen}`;
  return [`${path}.blocks`, `${path}.desktop.blocks`];
}

/** The blocks of plugins the lists of a screen name: its own and a computer's. */
function listedOn(builder: ThemeBuilder, screen: PluginScreen): PluginBlock[] {
  return listsOf(screen)
    .flatMap((list) => (keyValue(builder, list) as { type: unknown }[] | undefined) ?? [])
    .map((block) => block.type)
    .filter(isPluginBlock);
}

function hiddenOn(builder: ThemeBuilder, screen: PluginScreen): readonly PluginBlock[] {
  return hiddenPluginBlocks(keyValue(builder, PLUGINS))[screen] ?? [];
}

/** The blocks of a screen, then those the theme names whose plugin is not there. */
export function pluginRows(
  builder: ThemeBuilder,
  blocks: readonly CabinetPluginBlock[],
  screen: PluginScreen
): PluginBlockRow[] {
  const hidden = hiddenOn(builder, screen);
  const here = blocks.filter((item) => item.screen === screen);
  const rows = here.map(({ block, plugin, label }) => ({
    block,
    name: label === plugin ? plugin : `${plugin} · ${label}`,
    hidden: hidden.includes(block),
    missing: false,
  }));
  const gone = [...new Set([...hidden, ...listedOn(builder, screen)])].filter(
    (block) => !here.some((item) => item.block === block)
  );
  return [
    ...rows,
    ...gone.map((block) => ({
      block,
      name: block.slice("plugin.".length),
      hidden: hidden.includes(block),
      missing: true,
    })),
  ];
}

export function withPluginHidden(
  builder: ThemeBuilder,
  screen: PluginScreen,
  block: PluginBlock,
  hide: boolean
): ThemeBuilder {
  const rest = hiddenOn(builder, screen).filter((other) => other !== block);
  const next = hide ? [...rest, block] : rest;
  return setKey(builder, `${PLUGINS}.${screen}.hidden`, next.length ? next : undefined);
}

/** A theme without a block of a plugin that is gone: its place in the lists and its eye. */
export function withoutPlugin(
  builder: ThemeBuilder,
  screen: PluginScreen,
  block: PluginBlock
): ThemeBuilder {
  return listsOf(screen).reduce(
    (next, list) => {
      const blocks = keyValue(next, list) as { type: string }[] | undefined;
      if (!blocks?.some((item) => item.type === block)) return next;
      return setKey(
        next,
        list,
        blocks.filter((item) => item.type !== block)
      );
    },
    withPluginHidden(builder, screen, block, false)
  );
}
