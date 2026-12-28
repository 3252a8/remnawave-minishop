/**
 * The names of the blocks and of their views in the theme editor: the keys of the
 * locales, put together from the registries of the screens. The editor and the test that
 * every one of them is translated (themeBlockKeys.test.ts) take them from here, so a new
 * block or view cannot show its key instead of its name.
 */
import type { ComposedScreen } from "$lib/theme/screensComposition";

export const screenBlockKey = (screen: ComposedScreen, type: string) =>
  `theme_builder_${screen}_block_${type}`;
export const screenVariantKey = (screen: ComposedScreen, type: string, variant: string) =>
  `theme_builder_${screen}_variant_${type}_${variant}`;
export const screenPresetKey = (screen: ComposedScreen, id: string) =>
  `theme_builder_${screen}_preset_${id}`;

export const homeBlockKey = (type: string) => `theme_builder_home_block_${type}`;
/** The subscription's views and the hero's have names of their own, used in other places. */
export const homeVariantKey = (type: string, variant: string) =>
  type === "subscription"
    ? `theme_builder_home_view_${variant}`
    : type === "hero"
      ? `theme_builder_hero_view_${variant}`
      : `theme_builder_home_variant_${type}_${variant}`;

/** The line under a name, where the cards show one. */
export const hintKey = (key: string) => `${key}_hint`;
