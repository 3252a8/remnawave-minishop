/**
 * The blocks of plugins the drawn theme hides (lib/theme/pluginBlocks.ts), for the points
 * that draw them and for the preload of their modules: a hidden block is not mounted, so
 * its module is neither fetched nor run for it. Pages of plugins are never hidden.
 */
import { isPluginBlock, type HiddenPluginBlocks, type PluginScreen } from "$lib/theme/pluginBlocks";
import { screenOfPoint } from "$lib/extensions/composition";
import type { UserExtensionPlugin } from "./extensionHost";
import { pluginPart } from "./pluginParts";

let hidden = $state.raw<HiddenPluginBlocks>({});
/** The blocks of plugins in the theme's lists: a phone's and a computer's own. */
type Listed = Partial<Record<PluginScreen, { phone: string[]; desktop: string[] }>>;
let listed = $state.raw<Listed>({});

type Arranged = { order: readonly string[]; desktop: { order: readonly string[] } | null } | null;

/** The lists of the drawn theme by the names the Mini App gives its screens. */
export function setListedPluginBlocks(layouts: Record<PluginScreen, Arranged>): void {
  const next: Listed = {};
  for (const [screen, layout] of Object.entries(layouts) as [PluginScreen, Arranged][]) {
    const phone = layout?.order.filter(isPluginBlock) ?? [];
    const own = layout?.desktop?.order;
    const desktop = own?.length ? own.filter(isPluginBlock) : phone;
    if (phone.length || desktop.length) next[screen] = { phone, desktop };
  }
  if (JSON.stringify(next) !== JSON.stringify(listed)) listed = next;
}

/** The blocks the theme's list draws on a screen; the others stay where their plugin put them. */
export function arrangedPluginBlocks(screen: string, wide: boolean): ReadonlySet<string> {
  const blocks = listed[screen as PluginScreen]?.[wide ? "desktop" : "phone"] ?? [];
  const off: readonly string[] = hidden[screen as PluginScreen] ?? [];
  return new Set(blocks.filter((block) => !off.includes(block)));
}

/**
 * The theme's view is worked out anew all the time, mostly to the same: only a change is
 * told, since the blocks of plugins are drawn anew by it and would lose what is typed.
 */
export function setHiddenPluginBlocks(blocks: HiddenPluginBlocks): void {
  if (JSON.stringify(blocks) !== JSON.stringify(hidden)) hidden = blocks;
}

export function isBlockHidden(plugin: string, view: { target?: string; view: string }): boolean {
  const screen = screenOfPoint(String(view.target || ""));
  const names: readonly string[] = hidden[screen as PluginScreen] ?? [];
  return names.includes(pluginPart(plugin, view.view));
}

/** The plugins whose modules are worth fetching ahead: not all of their blocks are hidden. */
export function preloadedPlugins(plugins: readonly UserExtensionPlugin[]): UserExtensionPlugin[] {
  return plugins.filter((plugin) => {
    const blocks = (plugin.views || []).filter((view) => view.target !== "page");
    return !blocks.length || blocks.some((view) => !isBlockHidden(plugin.id, view));
  });
}

/** The plugins without the hidden blocks. */
export function shownPlugins(plugins: readonly UserExtensionPlugin[]): UserExtensionPlugin[] {
  if (!Object.keys(hidden).length) return [...plugins];
  return plugins.map((plugin) => ({
    ...plugin,
    views: (plugin.views || []).filter((view) => !isBlockHidden(plugin.id, view)),
  }));
}
