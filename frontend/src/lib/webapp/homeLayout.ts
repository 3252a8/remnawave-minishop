/**
 * The blocks of the home screen and their order.
 *
 * The logo stays on top. Below it the blocks follow one another; each draws nothing
 * when it has nothing to show (the trial without a subscription to offer, traffic
 * without an active subscription). Plugins attach their views before, after or
 * instead of a block (`user.home.subscription`, `summary`, `balance`, `traffic`,
 * `status`), so they move with it.
 *
 * `sections` is the grid of the cabinet's sections. A theme shows it with any menu by
 * listing it; where the cabinet has no menu (`nav` `launcher`, lib/theme/nav.ts) it is the
 * only way to them and is always there, right under the logo unless the theme moves it.
 */

import type { BlockOutline } from "$lib/theme/blockOutline";
import type { BlockPicture } from "$lib/theme/blockPicture";
import { themeHero, type ThemeHero } from "$lib/theme/hero";
import {
  hiddenWithFollowers,
  withFollowers,
  readAlign,
  readArrangement,
  readButtons,
  readSpacing,
  type BlockWidth,
  type ButtonsArrangement,
  type ComposedCell,
  type CompositionSpacing,
  type ScreenAlign,
} from "$lib/theme/composition";
import type { PhoneWidth } from "$lib/theme/phoneWidths";
import { HOME_REGISTRY, type HomeBlock, type HomeButton } from "$lib/theme/homeComposition";

export { HOME_BLOCKS, type HomeBlock } from "$lib/theme/homeComposition";

/** The subscription and what goes with it: they move together when the screen is crowded. */
const STATUS_GROUP: readonly HomeBlock[] = ["subscription", "traffic", "premium_traffic", "trial"];

/**
 * The core's own order. A home that scrolls shows the subscription before the offers,
 * so the offers move below it; the blocks keep their identity, nothing remounts.
 */
export function defaultHomeOrder(crowded: boolean): HomeBlock[] {
  const middle: HomeBlock[] = crowded ? [...STATUS_GROUP, "offers"] : ["offers", ...STATUS_GROUP];
  return ["logo", "sections", "hero", "banners", ...middle, "server_status", "actions"];
}

/** An order of blocks, the hidden ones, their widths and variants (`composition.ts`). */
export type HomeArrangement = {
  order: HomeBlock[];
  hidden: HomeBlock[];
  width: Partial<Record<HomeBlock, BlockWidth>>;
  phone_width?: Partial<Record<HomeBlock, PhoneWidth>>;
  variant: Partial<Record<HomeBlock, string>>;
  kept?: HomeBlock[];
  outline?: Partial<Record<HomeBlock, BlockOutline>>;
  picture?: Partial<Record<HomeBlock, BlockPicture>>;
};

/** The home screen of a theme built from settings (`layout.home` of the theme entry). */
export type ThemeHomeLayout = HomeArrangement & {
  logoHidden: boolean;
  term: boolean;
  desktop: (HomeArrangement & { columns: 1 | 2 }) | null;
  /** The hero under the sections; `null` draws none. */
  hero: ThemeHero | null;
  /** The group of buttons: its layout, the order and the hidden ones. */
  buttons: ButtonsArrangement<HomeButton>;
  /** Where the blocks stand; "" — at the bottom, as the core's own. */
  align: ScreenAlign | "";
  spacing: CompositionSpacing;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function arrangement(value: Record<string, unknown>): HomeArrangement {
  return readArrangement(value, HOME_REGISTRY);
}

/**
 * The home layout of a theme entry, read leniently like the server reads it
 * (`ThemeLayout`): unknown blocks are dropped. `null` when the theme has none, and
 * the home screen is the core's own.
 */
export function themeHomeLayout(entry: unknown): ThemeHomeLayout | null {
  const layout = isRecord(entry) && isRecord(entry.layout) ? entry.layout : null;
  const home = layout && isRecord(layout.home) ? layout.home : null;
  if (!home) return null;
  const desktop = isRecord(home.desktop) ? home.desktop : null;
  return {
    ...arrangement(home),
    logoHidden: home.logo_hidden === true,
    term: home.term === true,
    desktop: desktop ? { ...arrangement(desktop), columns: desktop.columns === 2 ? 2 : 1 } : null,
    hero: themeHero(home.hero),
    buttons: readButtons(home.buttons, HOME_REGISTRY),
    align: readAlign(home.align),
    spacing: readSpacing(home.spacing, HOME_REGISTRY),
  };
}

/**
 * The blocks to draw, in order. A theme's order comes first and the blocks it does
 * not list follow in the core's order; without one the core's order stands, the
 * offers moving below the subscription when the screen is crowded. On a computer a
 * theme's own arrangement for it wins.
 */
export function homeBlocks(
  layout: ThemeHomeLayout | null,
  state: { crowded: boolean; wide: boolean; launcher?: boolean }
): HomeBlock[] {
  return homeCells(layout, state).map((cell) => cell.type);
}

/**
 * The blocks to draw with their width and variant. A block a theme shows only when it
 * lists it (the devices, the balance, the sections) stays out otherwise; a hidden logo is
 * left out. `launcher` — the cabinet has no menu on this device: the sections stand for it.
 */
export function homeCells(
  layout: ThemeHomeLayout | null,
  { crowded, wide, launcher = false }: { crowded: boolean; wide: boolean; launcher?: boolean }
): ComposedCell<HomeBlock>[] {
  const own = wide && layout?.desktop?.order.length ? layout.desktop : layout;
  const cell = (type: HomeBlock): ComposedCell<HomeBlock> => ({
    type,
    variant: own?.variant[type] ?? HOME_REGISTRY.variants[type]?.[0] ?? "",
    width: own?.width[type] ?? 6,
    ...(own?.phone_width?.[type] ? { phone_width: own.phone_width[type] } : {}),
    hidden: false,
    ...(own?.kept?.includes(type) ? { kept: true } : {}),
    ...(own?.outline?.[type] ? { outline: own.outline[type] } : {}),
    ...(own?.picture?.[type] ? { picture: own.picture[type] } : {}),
  });
  const hidden = own ? hiddenWithFollowers(own.order, own.hidden, HOME_REGISTRY) : [];
  const shown = (type: HomeBlock) => {
    if (type === "logo") return !layout?.logoHidden && !hidden.includes(type);
    if (type !== "sections") return !hidden.includes(type);
    return launcher || Boolean(own?.order.includes(type) && !hidden.includes(type));
  };
  if (!own?.order.length) return defaultHomeOrder(crowded).filter(shown).map(cell);
  // An order without them starts with the logo, then the sections that stand for the
  // menu and the hero: under a logo the theme placed first, otherwise on top.
  // The premium traffic, a part of the traffic's block before, stays under it.
  const listed: HomeBlock[] = withFollowers(
    own.order,
    HOME_REGISTRY,
    (type) => type,
    (type) => type
  );
  const under = (["sections", "hero"] as const).filter((block) => !listed.includes(block));
  listed.splice(listed[0] === "logo" ? 1 : 0, 0, ...under);
  if (!listed.includes("logo")) listed.unshift("logo");
  const rest = defaultHomeOrder(crowded).filter((block) => !listed.includes(block));
  return [...listed, ...rest].filter(shown).map(cell);
}

/**
 * The spacing of a theme's home screen as variables of its layout (`theme-composition.css`):
 * between the blocks, at the sides of the screen, above the blocks.
 */
export function homeSpacingStyle(spacing: CompositionSpacing | undefined): string | undefined {
  // Concatenated, not a template: the class index reads «home-${» as a prefix of classes.
  const parts = Object.entries(spacing || {}).map(
    ([name, value]) => "--home-" + name + ":" + String(value) + "px"
  );
  return parts.length ? parts.join(";") : undefined;
}
