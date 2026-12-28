/**
 * «Devices», «Bonuses», «Settings» and «Support» of `builder.json`: what their
 * blocks compile into (`layout.<screen>` of the theme entry) and the list the editor shows.
 * Mirrors `backend/config/theme_packages/builder_screen_layouts.py`.
 */
import type { BuilderCabinet, BuilderScreenBlock, BuilderScreenDesktop } from "./builder";
import {
  blocksLayout,
  editorBlocks,
  type CompositionRegistry,
  type CompositionSpacing,
  type ScreenAlign,
} from "./composition";
import { devicesParamsLayout } from "./devicesParams";
import { SCREEN_REGISTRIES, type ComposedScreen } from "./screensComposition";

type ScreenSettings = {
  blocks?: BuilderScreenBlock[];
  desktop?: BuilderScreenDesktop;
  align?: ScreenAlign;
  spacing?: CompositionSpacing;
};

function settingsOf(cabinet: BuilderCabinet | undefined, screen: ComposedScreen) {
  return cabinet?.[screen] as ScreenSettings | undefined;
}

/** The variants of the blocks the arrangement carries: every block that has some. */
function layoutVariants(screen: ComposedScreen): readonly string[] {
  return Object.keys(SCREEN_REGISTRIES[screen].variants);
}

/** A list's arrangement, with the parameters of the blocks of «Devices». */
function arrangement(screen: ComposedScreen, blocks: readonly BuilderScreenBlock[]) {
  const out = blocksLayout(blocks, layoutVariants(screen));
  const params = screen === "devices" ? devicesParamsLayout(blocks) : undefined;
  return params ? { ...out, params } : out;
}

/** `layout.<screen>` of the theme entry a screen's settings give, as `screen_entry()`. */
export function screenLayoutFields(
  cabinet: BuilderCabinet | undefined,
  screen: ComposedScreen
): Record<string, unknown> | undefined {
  const own = settingsOf(cabinet, screen);
  if (!own) return undefined;
  const out: Record<string, unknown> = {};
  if (own.blocks?.length) Object.assign(out, arrangement(screen, own.blocks));
  if (own.desktop) out.desktop = arrangement(screen, own.desktop.blocks || []);
  if (own.align) out.align = own.align;
  const spacing = Object.fromEntries(
    Object.entries(own.spacing || {}).filter(([, value]) => value !== undefined)
  );
  if (Object.keys(spacing).length) out.spacing = spacing;
  return Object.keys(out).length ? out : undefined;
}

/**
 * The blocks of a screen of a draft as the editor shows them: those listed, then the rest
 * in the core's order.
 */
export function screenBlocks(
  cabinet: BuilderCabinet | undefined,
  screen: ComposedScreen,
  list: "phone" | "desktop" = "phone"
): BuilderScreenBlock[] {
  const own = settingsOf(cabinet, screen);
  return editorBlocks(
    list === "desktop" ? own?.desktop?.blocks : own?.blocks,
    SCREEN_REGISTRIES[screen] as CompositionRegistry<string>
  );
}
