/**
 * The blocks of plugins a theme hides (`layout.plugins` of the theme entry,
 * `screens.cabinet.plugins` of `builder.json`). A block is named as its part of the theme
 * contract, `plugin.<plugin>.<view>`; it is hidden on one screen, named as the Mini App
 * names it (`invite` for «Bonuses»). Kept apart from the arrangement of the screens: a
 * setting of a plugin does not lay the screen out on the theme's grid.
 * Mirrors `backend/config/webapp_theme_screens.py` and `theme_packages/builder_screens.py`.
 */
export const PLUGIN_SCREENS = ["home", "devices", "invite", "support", "settings"] as const;
export type PluginScreen = (typeof PLUGIN_SCREENS)[number];
export type PluginBlock = `plugin.${string}`;
export const PLUGIN_BLOCKS_LIMIT = 64;
const PLUGIN_BLOCK = /^plugin\.[a-z][a-z0-9_-]{0,63}\.[a-z][a-z0-9-]{1,63}$/;

export type HiddenPluginBlocks = Partial<Record<PluginScreen, readonly PluginBlock[]>>;

export function isPluginBlock(value: unknown): value is PluginBlock {
  return typeof value === "string" && PLUGIN_BLOCK.test(value);
}

function entryOf(value: unknown, key: string): unknown {
  return value && typeof value === "object" ? (value as Record<string, unknown>)[key] : undefined;
}

/** The hidden blocks of `layout.plugins` or `screens.cabinet.plugins`, read leniently. */
export function hiddenPluginBlocks(plugins: unknown): HiddenPluginBlocks {
  const out: HiddenPluginBlocks = {};
  for (const screen of PLUGIN_SCREENS) {
    const hidden = entryOf(entryOf(plugins, screen), "hidden");
    const named = Array.isArray(hidden) ? hidden.filter(isPluginBlock) : [];
    if (named.length) out[screen] = named;
  }
  return out;
}

/** `layout.plugins` of the theme entry, as the server's `lenient_plugins()` gives it. */
export function pluginsLayout(plugins: unknown): Record<string, unknown> | undefined {
  const hidden = Object.entries(hiddenPluginBlocks(plugins));
  if (!hidden.length) return undefined;
  return Object.fromEntries(hidden.map(([screen, blocks]) => [screen, { hidden: blocks }]));
}
