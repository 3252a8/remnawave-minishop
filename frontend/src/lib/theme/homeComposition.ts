/**
 * The home screen's registry for the composition (`composition.ts`) and what the theme
 * editor writes for it in `screens.cabinet.home` of `builder.json`.
 *
 * Blocks: the logo, the hero, the banners, the offers, the subscription, the traffic,
 * the devices, the balance, the trial, the state of the servers, the group of buttons
 * (`actions`) and the cabinet's sections as tiles (`sections`): shown when the theme lists
 * them, and always where the cabinet has no menu (`homeCells()`, lib/webapp/homeLayout.ts). The subscription has eight views
 * beside the core's card (`webapp/home/views`); the hero, the logo, the traffic and the
 * devices have variants of their own. Plugins' points move with their block; a list
 * may name a block of a plugin too.
 *
 * `subscription.view` is the variant of the subscription set without listing the blocks.
 * Mirrors `backend/config/theme_packages/builder_home.py` and
 * `backend/config/webapp_theme_composition.py`.
 */
import { setKey } from "$lib/builder/edits";
import type { BuilderHero, BuilderHeroFrames, HeroSize } from "./hero";
import { HERO_VIEWS, heroLayout } from "./hero";
import {
  blocksLayout,
  buttonsLayout,
  editorBlocks,
  type CompositionBlock,
  type CompositionButton,
  type CompositionRegistry,
  type CompositionSpacing,
  type ScreenAlign,
} from "./composition";

/**
 * The blocks of the home screen, in the core's order of the list; the order the screen
 * draws them in is `defaultHomeOrder()` (lib/webapp/homeLayout.ts).
 */
export const HOME_BLOCKS = [
  "banners",
  "offers",
  "subscription",
  "traffic",
  "trial",
  "server_status",
  "actions",
  "sections",
  "hero",
  "logo",
  "devices",
  "balance",
  "premium_traffic",
] as const;
export type HomeBlock = (typeof HOME_BLOCKS)[number];

export const HOME_BUTTONS = [
  "install",
  "pay",
  "change_tariff",
  "topup",
  "topup_premium",
  "support",
] as const;
export type HomeButton = (typeof HOME_BUTTONS)[number];

/** The views of the subscription the editor offers: the core's card first. */
export const HOME_SUBSCRIPTION_VARIANTS = [
  "card",
  "line",
  "ticket",
  "ring",
  "plate",
  "stage",
  "poster",
  "scale",
  "compact",
] as const;
export type HomeSubscriptionVariant = (typeof HOME_SUBSCRIPTION_VARIANTS)[number];

/** What a view says the subscription is (`data-care`) and asks for (`data-home-action`). */
export const HOME_CARE_STATES = ["calm", "trial", "expiring", "depleted", "ended", "none"] as const;
export const HOME_CARE_ACTIONS = ["change", "renew", "choose", "topup"] as const;

/** The hero block's parameters besides its view (`hero.ts`). */
export type HomeHeroParams = {
  size?: HeroSize;
  picture?: string;
  frames?: BuilderHeroFrames;
  pixelated?: boolean;
};
export type HomeCompositionBlock = CompositionBlock<HomeBlock, HomeHeroParams>;

export const HOME_REGISTRY: CompositionRegistry<HomeBlock, HomeButton> = {
  blocks: HOME_BLOCKS,
  coreOrder: [
    "logo",
    "sections",
    "hero",
    "banners",
    "offers",
    "subscription",
    "traffic",
    "premium_traffic",
    "trial",
    "server_status",
    "actions",
    "devices",
    "balance",
  ],
  variants: {
    logo: ["center", "left", "big"],
    hero: HERO_VIEWS,
    subscription: HOME_SUBSCRIPTION_VARIANTS,
    traffic: ["bar", "ring", "num"],
    premium_traffic: ["bar", "ring", "num"],
    devices: ["bar", "slots"],
    balance: ["num"],
  },
  layoutVariants: ["logo", "traffic", "devices", "balance", "premium_traffic"],
  // The premium traffic was a part of the traffic's block: an older list without it keeps
  // it right under the traffic.
  follows: { premium_traffic: "traffic" },
  // The sections too where they stand for the menu: `sectionsPinned()`.
  pinned: ["actions"],
  offByDefault: ["sections", "hero", "devices", "balance"],
  unoutlined: ["logo", "hero", "actions", "sections"],
  // Pictures across the screen, the menu as tiles, the surveys among the offers; the buttons
  // stand by two with a layout of their own.
  wideOnPhone: ["logo", "sections", "hero", "offers", "actions"],
  buttons: HOME_BUTTONS,
  coreButtons: ["install", "pay", "topup", "topup_premium"],
  spacing: {
    gap: { min: 0, max: 40, step: 2, core: 10 },
    // A phone; a wider screen below 1024 px has 18 in the core.
    pad: { min: 0, max: 32, step: 2, core: 10 },
    top: { min: 0, max: 240, step: 8, core: 0 },
  },
};

const HOME = "screens.cabinet.home";

type DraftHome = {
  blocks?: HomeCompositionBlock[];
  subscription?: { view?: string; term?: boolean };
  desktop?: { blocks?: HomeCompositionBlock[]; columns?: 1 | 2 };
  buttons?: { layout?: string; items?: CompositionButton<HomeButton>[] };
  align?: ScreenAlign;
  spacing?: CompositionSpacing;
};

function blockOf(blocks: readonly HomeCompositionBlock[] | undefined, type: HomeBlock) {
  return blocks?.find((block) => block.type === type);
}

/** The hero the home screen draws: the view and the parameters of its block. */
export function homeHero(home: DraftHome | undefined): BuilderHero | undefined {
  const block = blockOf(home?.blocks, "hero");
  if (!block?.variant) return undefined;
  return { view: block.variant as BuilderHero["view"], ...block.params };
}

/** The view of the subscription: its block's variant, else `subscription.view`. */
export function homeSubscriptionView(home: DraftHome | undefined): string | undefined {
  return blockOf(home?.blocks, "subscription")?.variant || home?.subscription?.view;
}

/** `layout.home` of the theme entry the settings give, as `_home_layout()`. */
export function homeLayoutFields(home: DraftHome | undefined): Record<string, unknown> | undefined {
  if (!home) return undefined;
  const out: Record<string, unknown> = {};
  if (home.blocks?.length)
    Object.assign(out, blocksLayout(home.blocks, HOME_REGISTRY.layoutVariants));
  if (blockOf(home.blocks, "logo")?.hidden) out.logo_hidden = true;
  if (home.subscription?.term) out.term = true;
  if (home.desktop)
    out.desktop = {
      ...blocksLayout(home.desktop.blocks || [], HOME_REGISTRY.layoutVariants),
      columns: home.desktop.columns || 1,
    };
  const hero = heroLayout(homeHero(home));
  if (hero) out.hero = hero;
  const buttons = buttonsLayout(home.buttons?.layout, home.buttons?.items);
  if (buttons) out.buttons = buttons;
  if (home.align) out.align = home.align;
  const spacing = Object.fromEntries(
    Object.entries(home.spacing || {}).filter(([, value]) => value !== undefined)
  );
  if (Object.keys(spacing).length) out.spacing = spacing;
  return Object.keys(out).length ? out : undefined;
}

/**
 * The home screen of a draft as the editor writes it: every block listed, the view of the
 * subscription set without the blocks (`subscription.view`) moved into its block. Without
 * a view of its own the block names none: the base theme's stays.
 */
export function translatedHome<D extends object>(draft: D): D {
  const home = (draft as { screens?: { cabinet?: { home?: DraftHome } } }).screens?.cabinet?.home;
  const blocks = editorBlocks(home?.blocks, HOME_REGISTRY).map((block) =>
    block.type === "subscription" && !block.variant && home?.subscription?.view
      ? { ...block, variant: home.subscription.view }
      : block
  );
  return setKey(setKey(draft, `${HOME}.blocks`, blocks), `${HOME}.subscription.view`, undefined);
}

/** Whether a block of the home screen is the one with the variants of its own drawing. */
export function homeVariants(type: HomeBlock): readonly string[] {
  return HOME_REGISTRY.variants[type] || [];
}
