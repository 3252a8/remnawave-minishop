/**
 * The theme editor's «Home» (tabs «Order / Buttons / Screen»): what
 * each control writes in `screens.cabinet.home` of `builder.json`
 * (lib/theme/homeComposition.ts). A change starts from the whole list of the blocks
 * (`translatedHome`); only opening a theme changes nothing.
 */
import type { BlockOutline } from "$lib/theme/blockOutline";
import type { BlockPicture } from "$lib/theme/blockPicture";
import { sameValue } from "$lib/builder/draft";
import { keyValue, setKey } from "$lib/builder/edits";
import type { ThemeBuilder } from "$lib/theme/builder";
import {
  changed,
  editorBlocks,
  editorButtons,
  isCoreList,
  moved,
  type ButtonsLayout,
  type CompositionButton,
  type ScreenAlign,
} from "$lib/theme/composition";
import {
  HOME_REGISTRY,
  homeSubscriptionView,
  translatedHome,
  type HomeButton,
  type HomeCompositionBlock,
} from "$lib/theme/homeComposition";
import { isPluginBlock } from "$lib/theme/pluginBlocks";
import type { HomeBlock } from "$lib/webapp/homeLayout";
import { forDesktop, withBlockSetting } from "./themeBlockWidths";
import type { CabinetPluginBlock } from "./themePluginBlocks";
import { movedRow } from "./themePluginOrder";

const HOME = "screens.cabinet.home";

type Home = NonNullable<NonNullable<NonNullable<ThemeBuilder["screens"]>["cabinet"]>["home"]>;

function homeOf(builder: ThemeBuilder): Home {
  return (keyValue(builder, HOME) as Home | undefined) || {};
}

/** A list of the home screen: a phone's or a computer's own. */
export type HomeList = "phone" | "desktop";

/** Every block of a list as the editor shows it; `baseView`: the base theme's subscription. */
export function homeBlocksOf(
  builder: ThemeBuilder,
  list: HomeList = "phone",
  baseView = "card"
): HomeCompositionBlock[] {
  const home = homeOf(builder);
  if (list === "desktop") return editorBlocks(home.desktop?.blocks, HOME_REGISTRY);
  return editorBlocks(home.blocks, HOME_REGISTRY).map((block) => {
    if (block.type === "subscription" && !block.variant)
      return { ...block, variant: homeSubscriptionView(home) || baseView };
    return block;
  });
}

/** A computer's own arrangement is on. */
export function hasDesktop(builder: ThemeBuilder): boolean {
  return homeOf(builder).desktop !== undefined;
}

/** The core's own list. A view of the subscription named in it is a choice, the card too. */
function saysNothing(blocks: readonly HomeCompositionBlock[]): boolean {
  const chosen = blocks.some((block) => block.type === "subscription" && block.variant);
  return !chosen && isCoreList(blocks, HOME_REGISTRY);
}

/**
 * The draft without a view of the subscription that is the base's already: such a choice
 * stays in the draft, through every later change, yet is no difference from the base.
 */
export function withoutBaseView(builder: ThemeBuilder, baseView = "card"): ThemeBuilder {
  const home = homeOf(builder);
  if (homeSubscriptionView(home) !== baseView) return builder;
  const next = setKey(builder, `${HOME}.subscription.view`, undefined);
  if (!home.blocks) return next;
  const blocks = home.blocks.map((block) =>
    block.type === "subscription" ? { ...block, variant: undefined } : block
  );
  return setKey(next, `${HOME}.blocks`, saysNothing(blocks) ? undefined : blocks);
}

export function withHomeBlocks(
  builder: ThemeBuilder,
  list: HomeList,
  change: (blocks: HomeCompositionBlock[]) => HomeCompositionBlock[]
): ThemeBuilder {
  const next = translatedHome(builder);
  const path = list === "desktop" ? `${HOME}.desktop.blocks` : `${HOME}.blocks`;
  const blocks =
    list === "desktop"
      ? editorBlocks(homeOf(next).desktop?.blocks, HOME_REGISTRY)
      : editorBlocks(homeOf(next).blocks, HOME_REGISTRY);
  const changedBlocks = change(blocks);
  const core = list === "phone" && saysNothing(changedBlocks);
  return setKey(next, path, core ? undefined : changedBlocks);
}

export function movedBlock(
  builder: ThemeBuilder,
  from: number,
  to: number,
  list: HomeList = "phone",
  plugins: readonly CabinetPluginBlock[] = []
): ThemeBuilder {
  return withHomeBlocks(builder, list, (blocks) => movedRow(blocks, plugins, from, to));
}

/** Shown or hidden; the buttons and the sections that stand for the menu always stay. */
export function toggledBlock(
  builder: ThemeBuilder,
  type: HomeBlock,
  list: HomeList = "phone"
): ThemeBuilder {
  if (HOME_REGISTRY.pinned.includes(type)) return builder;
  return withHomeBlocks(builder, list, (blocks) => {
    const block = blocks.find((item) => item.type === type);
    // The hero comes as the glass figure when it is first shown.
    const variant = type === "hero" && block?.hidden && !block.variant ? "glass" : block?.variant;
    return changed(blocks, type, { hidden: !block?.hidden, variant });
  });
}

/** A block's variant and its own settings; the width — `themeBlockWidths.ts`. */
export function changedBlock(
  builder: ThemeBuilder,
  type: HomeBlock,
  change: {
    variant?: string;
    params?: HomeCompositionBlock["params"];
    outline?: BlockOutline;
    picture?: BlockPicture;
  },
  list: HomeList = "phone",
  plugins: readonly CabinetPluginBlock[] = []
): ThemeBuilder {
  return withHomeBlocks(builder, list, (blocks) =>
    withBlockSetting(blocks, type, change, { list, plugins })
  );
}

/** The blocks a computer's two columns keep in the whole row. */
const WIDE_ON_DESKTOP: readonly HomeBlock[] = ["logo", "sections", "hero", "banners", "actions"];

/**
 * A computer's own arrangement: the phone's list in two columns when it is turned on —
 * every block but the logo, the hero, the banners and the buttons is half a row.
 */
export function withDesktop(builder: ThemeBuilder, on: boolean): ThemeBuilder {
  const next = translatedHome(builder);
  if (!on) return setKey(next, `${HOME}.desktop`, undefined);
  const blocks = forDesktop(editorBlocks(homeOf(next).blocks, HOME_REGISTRY)).map((block) => {
    const { params: _params, ...rest } = block;
    return WIDE_ON_DESKTOP.includes(block.type) || rest.width || isPluginBlock(block.type)
      ? rest
      : { ...rest, width: 3 as const };
  });
  return setKey(next, `${HOME}.desktop`, { blocks, columns: 2 });
}

/** Every button of the group as the editor shows it. */
export function homeButtonsOf(builder: ThemeBuilder): CompositionButton<HomeButton>[] {
  return editorButtons(homeOf(builder).buttons?.items, HOME_REGISTRY);
}

export function buttonsLayoutOf(builder: ThemeBuilder): ButtonsLayout {
  return homeOf(builder).buttons?.layout || "stack";
}

function withButtons(
  builder: ThemeBuilder,
  change: (items: CompositionButton<HomeButton>[]) => CompositionButton<HomeButton>[]
): ThemeBuilder {
  const items = change(homeButtonsOf(builder));
  // The core's own group is written as none, as the core's list of blocks is.
  const core = sameValue(items, editorButtons(undefined, HOME_REGISTRY));
  return setKey(builder, `${HOME}.buttons.items`, core ? undefined : items);
}

export function movedButton(builder: ThemeBuilder, from: number, to: number): ThemeBuilder {
  return withButtons(builder, (items) => moved(items, from, to));
}

export function toggledButton(builder: ThemeBuilder, type: HomeButton): ThemeBuilder {
  return withButtons(builder, (items) => {
    const item = items.find((button) => button.type === type);
    return changed(items, type, { hidden: !item?.hidden });
  });
}

/** The layout of the group; the column is the core's own. */
export function withButtonsLayout(builder: ThemeBuilder, layout: ButtonsLayout): ThemeBuilder {
  return setKey(builder, `${HOME}.buttons.layout`, layout === "stack" ? undefined : layout);
}

export function alignOf(builder: ThemeBuilder): ScreenAlign {
  return homeOf(builder).align || "end";
}

/** Where the blocks stand; the bottom is the core's own. */
export function withAlign(builder: ThemeBuilder, align: ScreenAlign): ThemeBuilder {
  return setKey(builder, `${HOME}.align`, align === "end" ? undefined : align);
}
