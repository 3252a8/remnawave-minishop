/**
 * The theme editor's «Devices», «Bonuses», «Settings» and «Support»: what each
 * control writes in `screens.cabinet.<screen>` of `builder.json`: a change writes the
 * whole list of the blocks; only opening a theme changes nothing.
 * «Start from a layout» puts a whole starting layout of the screen in one change.
 */
import type { BlockOutline } from "$lib/theme/blockOutline";
import type { BlockPicture } from "$lib/theme/blockPicture";
import { keyValue, setKey } from "$lib/builder/edits";
import type { BuilderDevicesBlock, BuilderScreenBlock, ThemeBuilder } from "$lib/theme/builder";
import {
  changed,
  editorBlocks,
  isCoreList,
  type CompositionRegistry,
  type ScreenAlign,
  type SpacingName,
} from "$lib/theme/composition";
import { screenBlocks } from "$lib/theme/screensBuilder";
import { SCREEN_REGISTRIES, type ComposedScreen } from "$lib/theme/screensComposition";

import { forDesktop, withBlockSetting } from "./themeBlockWidths";
import type { CabinetPluginBlock } from "./themePluginBlocks";
import { movedRow } from "./themePluginOrder";

export type ScreenList = "phone" | "desktop";

type ScreenSettings = {
  blocks?: BuilderScreenBlock[];
  desktop?: { blocks?: BuilderScreenBlock[] };
  align?: ScreenAlign;
  spacing?: Partial<Record<SpacingName, number>>;
};

const pathOf = (screen: ComposedScreen) => `screens.cabinet.${screen}`;

function settingsOf(builder: ThemeBuilder, screen: ComposedScreen): ScreenSettings {
  return (keyValue(builder, pathOf(screen)) as ScreenSettings | undefined) || {};
}

function registryOf(screen: ComposedScreen): CompositionRegistry<string> {
  return SCREEN_REGISTRIES[screen];
}

/** Every block of a list as the editor shows it. */
export function screenBlocksOf(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  list: ScreenList = "phone"
): BuilderScreenBlock[] {
  return screenBlocks(builder.screens?.cabinet, screen, list);
}

/** A computer's own arrangement is on. */
export function hasScreenDesktop(builder: ThemeBuilder, screen: ComposedScreen): boolean {
  return settingsOf(builder, screen).desktop !== undefined;
}

export function withScreenBlocks(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  list: ScreenList,
  change: (blocks: BuilderScreenBlock[]) => BuilderScreenBlock[]
): ThemeBuilder {
  const path = list === "desktop" ? `${pathOf(screen)}.desktop.blocks` : `${pathOf(screen)}.blocks`;
  const blocks = change(screenBlocksOf(builder, screen, list));
  const core = list === "phone" && isCoreList(blocks, registryOf(screen));
  return setKey(builder, path, core ? undefined : blocks);
}

export function movedScreenBlock(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  from: number,
  to: number,
  list: ScreenList = "phone",
  plugins: readonly CabinetPluginBlock[] = []
): ThemeBuilder {
  return withScreenBlocks(builder, screen, list, (blocks) => movedRow(blocks, plugins, from, to));
}

/** Shown or hidden; the blocks that always stay do not change. */
export function toggledScreenBlock(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  type: string,
  list: ScreenList = "phone"
): ThemeBuilder {
  if (registryOf(screen).pinned.includes(type)) return builder;
  return withScreenBlocks(builder, screen, list, (blocks) => {
    const block = blocks.find((item) => item.type === type);
    return changed(blocks, type, { hidden: !block?.hidden });
  });
}

/** A block's variant and its own settings; the width — `themeBlockWidths.ts`. */
export function changedScreenBlock(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  type: string,
  change: { variant?: string; outline?: BlockOutline; picture?: BlockPicture },
  list: ScreenList = "phone",
  plugins: readonly CabinetPluginBlock[] = []
): ThemeBuilder {
  return withScreenBlocks(builder, screen, list, (blocks) =>
    withBlockSetting(blocks, type, change, { list, plugins })
  );
}

/** A computer's own arrangement: the phone's list, until the owner changes it. */
export function withScreenDesktop(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  on: boolean
): ThemeBuilder {
  return setKey(
    builder,
    `${pathOf(screen)}.desktop`,
    on ? { blocks: forDesktop(screenBlocksOf(builder, screen)) } : undefined
  );
}

export function screenAlignOf(builder: ThemeBuilder, screen: ComposedScreen): ScreenAlign {
  return settingsOf(builder, screen).align || SCREEN_REGISTRIES[screen].align;
}

/** Where the blocks stand; the core's own place is written as none. */
export function withScreenAlign(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  align: ScreenAlign
): ThemeBuilder {
  const own = align === SCREEN_REGISTRIES[screen].align ? undefined : align;
  return setKey(builder, `${pathOf(screen)}.align`, own);
}

/** A block of a starting layout; those of «Devices» may have parameters. */
type PresetBlock = BuilderScreenBlock & Pick<BuilderDevicesBlock, "params">;

/** A starting layout of a screen: its blocks and a computer's own. */
export type ScreenPreset = {
  id: string;
  blocks: PresetBlock[];
  desktop?: PresetBlock[];
};

/**
 * The screen as the starting layout lays it out, in one change: its blocks (every block
 * listed, the rest in the core's order), a computer's own list or none.
 * The place and the spacing stay as they are.
 */
export function withScreenPreset(
  builder: ThemeBuilder,
  screen: ComposedScreen,
  preset: ScreenPreset
): ThemeBuilder {
  const registry = registryOf(screen);
  let next = setKey(builder, `${pathOf(screen)}.blocks`, editorBlocks(preset.blocks, registry));
  next = setKey(
    next,
    `${pathOf(screen)}.desktop`,
    preset.desktop ? { blocks: editorBlocks(preset.desktop, registry) } : undefined
  );
  return next;
}
