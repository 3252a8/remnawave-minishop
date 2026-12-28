/**
 * `builder.json`: a theme described by its settings (theme contract 2).
 *
 * The style holds the colours of both schemes (tokens, as in `theme.json`), the type
 * by roles, the corners, the looks the core draws, density, motion and the
 * background; `screens.cabinet` what the cabinet's screens draw today without being
 * rebuilt. The name and the description are one string each, in the admin's
 * language: the editor has one field for each. Every field has a visible effect;
 * the format grows by additions.
 *
 * The server's schema is `backend/config/theme_packages/builder.py` and
 * `builder_screens.py` (strict: an unknown field is an error);
 * `tests/contracts/test_theme_builder_schema.py` compares the two. The server
 * compiles the file into the theme entry: tokens and variants as usual, the corners
 * and the parts of the subscription block as tokens, the rest as `looks` (`looks.ts`
 * turns it into the attributes of the shell).
 */
import type {
  DialogPlace,
  ToastPlace,
  FontDisplay,
  FontUi,
  HomeSubscriptionView,
  Motion,
  NavActive,
  NavDesktop,
  NavLabels,
  NavPlace,
  NavPosition,
  ThemeAnimateValues,
  ThemeHaptics,
  ThemeLooks,
} from "./looks";
import type { HomeBlock } from "../webapp/homeLayout";
import type { BlockOutline } from "./blockOutline";
import type { BlockPicture } from "./blockPicture";
import type { BuilderDevicesParams } from "./devicesParams";
import type {
  BlockWidth,
  ButtonsLayout,
  CompositionButton,
  CompositionSpacing,
  ScreenAlign,
} from "./composition";
import type { PhoneWidth } from "./phoneWidths";
import type { HomeButton, HomeHeroParams } from "./homeComposition";
import type { BuilderBackground } from "./background";
import type { BuilderEffect } from "./effects";
import type { BonusesBlock, DevicesBlock, SettingsGroup, SupportBlock } from "./screensComposition";
import type {
  BuilderButtons,
  BuilderIcons,
  BuilderMaterial,
  BuilderProgress,
  BuilderRoleFont,
  BuilderShape,
} from "./style";
import type { ValueOf } from "./styleSettings";
export type { BuilderShape } from "./style";
export { BUILDER_RADIUS_LIMIT } from "./style";
/** «Bonuses»: collapsed (the core's own), expanded, or list (all at once). */
export type BuilderBonusList = "collapsed" | "expanded" | "list";

export const BUILDER_SCHEMA_VERSION = 1;
export const BUILDER_THEME_API = 2;
export const BUILDER_NAME_LIMIT = 60;
export const BUILDER_DESCRIPTION_LIMIT = 500;

/** The built-in themes a theme of the editor starts from. */
export const BUILDER_BASES = ["dark", "windows95", "ascii"] as const;
export type BuilderBase = (typeof BUILDER_BASES)[number];

/** Parts of the subscription block on the home screen a theme shows or hides. */
export const BUILDER_HOME_SUBSCRIPTION_PARTS = [
  "period",
  "tariff_name",
  "end",
  "regular_traffic",
  "premium_traffic",
  "change_tariff",
  "balance",
  "auto_renew",
] as const;
export type HomeSubscriptionPart = (typeof BUILDER_HOME_SUBSCRIPTION_PARTS)[number];
/** `auto`: as the core decides (a part without data stays hidden). */
export type PartVisibility = "auto" | "hidden" | "visible";

/** Theme tokens by their `theme.json` names, or own custom properties (`--name`). */
export type BuilderTokens = Record<string, string | number>;

export type BuilderVariant = {
  tokens?: BuilderTokens;
};

/** A role's font: a value of the contract, or `{ file }` — a font of the media library. */
export type BuilderType = {
  ui?: BuilderRoleFont<FontUi>;
  display?: BuilderRoleFont<FontDisplay>;
  /** The buttons' type; unset, the interface's. */
  buttons?: BuilderRoleFont<ValueOf<"font_button">>;
  /** The menu's type; unset, the interface's. */
  menu?: BuilderRoleFont<ValueOf<"font_menu">>;
  /** Headings in capitals. */
  caps?: boolean;
};

/**
 * The spacing of every screen (`style.spacing`): between the blocks, at the sides and
 * above them in pixels, and `inner`, the step of the spacing inside the blocks (the core's
 * is 4; 3 and 5 are the old «compact» and «relaxed» density).
 */
export type BuilderStyleSpacing = CompositionSpacing & { inner?: 3 | 4 | 5 };

export type BuilderStyle = {
  tokens?: BuilderTokens;
  type?: BuilderType;
  shape?: BuilderShape;
  looks?: Omit<ThemeLooks, "background">;
  // The style by parameters (style.ts).
  material?: BuilderMaterial;
  buttons?: BuilderButtons;
  progress?: BuilderProgress;
  icons?: BuilderIcons;
  /** The spacing of every screen; a screen's own wins where it is set. */
  spacing?: BuilderStyleSpacing;
  motion?: Motion;
  /** The purchase windows' haptics; unset, each template's own. */
  haptics?: ThemeHaptics;
  /** Whether numbers roll in the purchase windows; unset, each template's own. */
  animate_values?: ThemeAnimateValues;
  /** What lies behind the screens (`background.ts`). */
  background?: BuilderBackground;
  variants?: { light?: BuilderVariant; dark?: BuilderVariant };
  /** The scheme the theme opens in; the customer's own choice stays above it. */
  scheme?: "light" | "dark";
  /** The schemes the theme has; unset, both. With one, the cabinet offers no choice of mode. */
  schemes?: ("light" | "dark")[];
};

export type BuilderSubscription = {
  /** Unset: the shop's «Compact home» decides between the card and the compact view. */
  view?: HomeSubscriptionView;
  show?: Partial<Record<HomeSubscriptionPart, PartVisibility>>;
  /** The bar of the term under the subscription, from the renewal window. */
  term?: boolean;
};

/** A block of the home screen in the theme's order (`homeComposition.ts`). */
export type BuilderHomeBlock = {
  type: HomeBlock;
  /** One of the block's variants (`HOME_REGISTRY.variants`). */
  variant?: string;
  /** Of six columns: 6, 4, 3 or 2; narrow blocks stand side by side. */
  width?: BlockWidth;
  /** The same on a phone: 6 or 3; unset, the core decides (`phoneWidths.ts`). */
  phone_width?: PhoneWidth;
  /** The buttons to connect and to pay (`actions`) are never hidden. */
  hidden?: boolean;
  /** The hero's height and own pictures. */
  params?: HomeHeroParams;
  /** A plugin's block that only keeps its place (`composition.ts`). */
  kept?: boolean;
  /** A line, a halo and a tint around the block's card (`blockOutline.ts`). */
  outline?: BlockOutline;
  /** A figure or a picture on the block's card (`blockPicture.ts`). */
  picture?: BlockPicture;
};

export type BuilderHomeDesktop = {
  blocks?: BuilderHomeBlock[];
  columns?: 1 | 2;
};

export type BuilderHome = {
  subscription?: BuilderSubscription;
  /** The order on a phone; blocks it does not list follow in the core's order. */
  blocks?: BuilderHomeBlock[];
  /** The home screen on a computer, when it differs: its own order and columns. */
  desktop?: BuilderHomeDesktop;
  /** The group of buttons: its layout, the order and the hidden ones. */
  buttons?: { layout?: ButtonsLayout; items?: CompositionButton<HomeButton>[] };
  /** Where the blocks stand on the screen. */
  align?: ScreenAlign;
  /** Pixels: between the blocks, at the sides, above them. */
  spacing?: CompositionSpacing;
};

/** Formats of the menu on a phone. */
export const BUILDER_NAV_FORMATS = ["bar", "island", "seg", "sheet", "fab", "launcher"] as const;
export type BuilderNavFormat = (typeof BUILDER_NAV_FORMATS)[number];
export type BuilderNavPhone = {
  format?: BuilderNavFormat;
  /** The edge the bar, the island or the capsule stands at (`NAV_PLACE_OWN` of `nav.ts`). */
  place?: NavPlace;
  /** How the island is aligned; the other formats have nothing to align. */
  position?: NavPosition;
  active?: NavActive;
  labels?: NavLabels;
  /** Pixels: `NAV_HEIGHT_RANGE` of `looks.ts`. */
  height?: number;
  /** Pixels: `NAV_ICON_RANGE` of `looks.ts`. */
  icon?: number;
};

export type BuilderNavDesktop = {
  format?: NavDesktop;
};

export type BuilderNavItem = {
  /** A section of the core (`home`, `invite`, …) or a page of a plugin (`<plugin>:<view>`). */
  id: string;
  /** Home and the settings are never hidden. */
  hidden?: boolean;
};

export type BuilderNav = {
  phone?: BuilderNavPhone;
  desktop?: BuilderNavDesktop;
  /** The order of the items; those it does not list follow in the core's order. */
  items?: BuilderNavItem[];
};

/** A block of «Devices», «Bonuses», «Settings» or «Support» (`screensComposition.ts`). */
export type BuilderScreenBlock<T extends string = string> = {
  type: T;
  /** One of the block's variants, the first the core's own. */
  variant?: string;
  /** Columns of six; the whole row when unset. */
  width?: BlockWidth;
  /** On a phone: 6 or 3; unset, the core decides (`phoneWidths.ts`). */
  phone_width?: PhoneWidth;
  /** Only the blocks the screen lets go. */
  hidden?: boolean;
  /** A plugin's block that only keeps its place (`composition.ts`). */
  kept?: boolean;
  /** A line, a halo and a tint around the block's card (`blockOutline.ts`). */
  outline?: BlockOutline;
  /** A figure or a picture on the block's card (`blockPicture.ts`). */
  picture?: BlockPicture;
};

/** A computer's own list of a screen. */
export type BuilderScreenDesktop<T extends string = string> = {
  blocks?: BuilderScreenBlock<T>[];
};

/** A block of «Devices»: its parameters are the status of the places or what a device shows. */
export type BuilderDevicesBlock = BuilderScreenBlock<DevicesBlock> & {
  params?: BuilderDevicesParams;
};

export type BuilderDevices = {
  blocks?: BuilderDevicesBlock[];
  desktop?: { blocks?: BuilderDevicesBlock[] };
  align?: ScreenAlign;
  spacing?: CompositionSpacing;
};

/** «Bonuses»: its blocks and how its list of bonuses is shown. */
export type BuilderBonuses = {
  blocks?: BuilderScreenBlock<BonusesBlock>[];
  /** The token `referral_bonus_list`. */
  bonus_list?: BuilderBonusList;
  /**
   * The list of tariffs folded under the row of conditions (token `referral_bonus_fold`):
   * unset is the core's folded list, `false` shows it open.
   */
  folded?: boolean;
  desktop?: BuilderScreenDesktop<BonusesBlock>;
  align?: ScreenAlign;
  spacing?: CompositionSpacing;
};

export type BuilderSettings = {
  blocks?: BuilderScreenBlock<SettingsGroup>[];
  desktop?: BuilderScreenDesktop<SettingsGroup>;
  align?: ScreenAlign;
  spacing?: CompositionSpacing;
};

export type BuilderSupport = {
  blocks?: BuilderScreenBlock<SupportBlock>[];
  desktop?: BuilderScreenDesktop<SupportBlock>;
  align?: ScreenAlign;
  spacing?: CompositionSpacing;
};

/** The blocks of plugins on a screen: the hidden ones (lib/theme/pluginBlocks.ts). */
export type BuilderPluginBlocks = {
  hidden?: string[];
};

export type BuilderPlugins = {
  home?: BuilderPluginBlocks;
  devices?: BuilderPluginBlocks;
  invite?: BuilderPluginBlocks;
  support?: BuilderPluginBlocks;
  settings?: BuilderPluginBlocks;
};

/** The windows and notices of the cabinet; the purchase windows follow their template. */
export type BuilderDialogs = {
  place?: DialogPlace;
  /** Per cent of black under a window: `DIALOG_DIM_RANGE` of `looks.ts`. */
  dim?: number;
  /** Pixels of blur under a window: `DIALOG_BLUR_RANGE` of `looks.ts`. */
  blur?: number;
  toasts?: ToastPlace;
};

export type BuilderCabinet = {
  home?: BuilderHome;
  nav?: BuilderNav;
  devices?: BuilderDevices;
  bonuses?: BuilderBonuses;
  settings?: BuilderSettings;
  support?: BuilderSupport;
  dialogs?: BuilderDialogs;
  plugins?: BuilderPlugins;
};

export type BuilderScreens = {
  cabinet?: BuilderCabinet;
};

export type ThemeBuilder = {
  schema_version: typeof BUILDER_SCHEMA_VERSION;
  theme_api: typeof BUILDER_THEME_API;
  based_on?: BuilderBase;
  name?: string;
  description?: string;
  style?: BuilderStyle;
  screens?: BuilderScreens;
  /** Effects over the background (`effects.ts`). */
  effects?: BuilderEffect[];
  /** The theme has its own style sheet (`style.css`, layer `theme.custom`). */
  custom_css?: boolean;
  /** The sheet of a theme of the older format it was moved from (`migrated.css`, core.base). */
  migrated_css?: boolean;
};
