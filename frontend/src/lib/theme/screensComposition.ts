/**
 * The registries of the cabinet's screens besides the home one for the
 * composition engine (`composition.ts`): «Devices», «Bonuses», «Settings» and «Support».
 * Each says its blocks, the core's order, the variants of the blocks (the first the
 * core's own), which never hide and which a screen shows only when the theme lists them.
 *
 * `builder.json` keeps a screen's list in `screens.cabinet.<screen>.blocks` (a computer's
 * own in `.desktop.blocks`); the theme entry keeps its arrangement in `layout.<screen>`.
 * Mirrors `backend/config/webapp_theme_screens.py`.
 */
import type { CompositionRegistry, ScreenAlign, SpacingName } from "./composition";

export const COMPOSED_SCREENS = ["devices", "bonuses", "settings", "support"] as const;
export type ComposedScreen = (typeof COMPOSED_SCREENS)[number];

export const DEVICES_BLOCKS = ["summary", "topup", "list"] as const;
export type DevicesBlock = (typeof DEVICES_BLOCKS)[number];
export const BONUSES_BLOCKS = ["gifts", "codes", "referrals"] as const;
export type BonusesBlock = (typeof BONUSES_BLOCKS)[number];
export const SETTINGS_GROUPS = ["profile", "account", "codes", "general", "look", "menu"] as const;
export type SettingsGroup = (typeof SETTINGS_GROUPS)[number];
/** Groups a theme may hide: the activation codes stay in «Bonuses». */
export const SETTINGS_OPTIONAL_GROUPS: readonly SettingsGroup[] = ["profile", "codes"];
export const SUPPORT_BLOCKS = ["start", "help", "list", "chat"] as const;
export type SupportBlock = (typeof SUPPORT_BLOCKS)[number];

/** A screen's registry and where its blocks stand without a theme's choice. */
export type ScreenRegistry<T extends string> = CompositionRegistry<T> & {
  /** Where the core's blocks stand: at the top of the screen. */
  align: ScreenAlign;
};

const SCREEN_SPACING: Record<
  SpacingName,
  { min: number; max: number; step: number; core: number }
> = {
  gap: { min: 0, max: 40, step: 2, core: 12 },
  // A phone; a wider screen below 1024 px has 18 in the core.
  pad: { min: 0, max: 32, step: 2, core: 10 },
  top: { min: 0, max: 240, step: 8, core: 0 },
};

const CODES_VIEWS = ["card", "line", "ticket"] as const;

export const DEVICES_REGISTRY: ScreenRegistry<DevicesBlock> = {
  blocks: DEVICES_BLOCKS,
  coreOrder: ["summary", "topup", "list"],
  variants: {
    summary: ["bar", "seats", "number", "stage", "line"],
    list: ["cards", "list", "shelf", "focus"],
  },
  layoutVariants: ["summary", "list"],
  // The button for more places was a part of the summary's card: an older list keeps it there.
  follows: { topup: "summary" },
  pinned: ["list"],
  offByDefault: [],
  // «More places» is a button and the list a group of cards: neither has a card of its own.
  unoutlined: ["topup", "list"],
  wideOnPhone: ["list"],
  buttons: [],
  coreButtons: [],
  spacing: SCREEN_SPACING,
  align: "start",
};

export const BONUSES_REGISTRY: ScreenRegistry<BonusesBlock> = {
  blocks: BONUSES_BLOCKS,
  coreOrder: BONUSES_BLOCKS,
  variants: {
    gifts: ["card", "box", "line"],
    codes: CODES_VIEWS,
    referrals: ["card", "offer", "road", "invite"],
  },
  layoutVariants: BONUSES_BLOCKS,
  // Nothing of «Bonuses» is hidden: the activation codes and the gifts stay there.
  pinned: BONUSES_BLOCKS,
  offByDefault: [],
  // The referral programme is a group of cards, not one.
  unoutlined: ["referrals"],
  wideOnPhone: ["referrals"],
  buttons: [],
  coreButtons: [],
  spacing: SCREEN_SPACING,
  align: "start",
};

export const SETTINGS_REGISTRY: ScreenRegistry<SettingsGroup> = {
  blocks: SETTINGS_GROUPS,
  coreOrder: SETTINGS_GROUPS,
  variants: {
    profile: ["card", "line", "pass"],
    account: ["list", "panel", "values", "channels"],
    codes: CODES_VIEWS,
    general: ["list", "foot"],
    look: ["list", "scenes", "switches"],
    menu: ["list", "chips", "showcase"],
  },
  layoutVariants: SETTINGS_GROUPS,
  // The language and the mode were rows of the general group: a list without them has them
  // right after it (`lookInGeneral()`).
  follows: { look: "general" },
  // Only the profile and the activation codes may be hidden (SETTINGS_OPTIONAL_GROUPS).
  pinned: ["account", "general", "look", "menu"],
  offByDefault: [],
  // Rows of words with a line under each: half a phone breaks the words.
  wideOnPhone: ["account", "general", "look", "menu"],
  buttons: [],
  coreButtons: [],
  spacing: SCREEN_SPACING,
  align: "start",
};

export const SUPPORT_REGISTRY: ScreenRegistry<SupportBlock> = {
  blocks: SUPPORT_BLOCKS,
  coreOrder: SUPPORT_BLOCKS,
  variants: { list: ["list", "statuses"] },
  layoutVariants: ["list"],
  // The way to write and the list of requests always stay; the conversation comes only
  // when the theme lists it. The help takes no place while the shop has no articles.
  pinned: ["start", "list"],
  offByDefault: ["chat"],
  wideOnPhone: ["help", "list", "chat"],
  buttons: [],
  coreButtons: [],
  spacing: SCREEN_SPACING,
  align: "start",
};

export const SCREEN_REGISTRIES = {
  devices: DEVICES_REGISTRY,
  bonuses: BONUSES_REGISTRY,
  settings: SETTINGS_REGISTRY,
  support: SUPPORT_REGISTRY,
} as const satisfies Record<ComposedScreen, ScreenRegistry<string>>;

/** The variants of a block of a screen, the first the core's own. */
export function screenVariants(screen: ComposedScreen, type: string): readonly string[] {
  const variants = SCREEN_REGISTRIES[screen].variants as Partial<Record<string, readonly string[]>>;
  return variants[type] || [];
}
