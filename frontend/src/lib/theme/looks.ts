/**
 * Looks of the theme contract: ready-made ways the core draws the elements, chosen
 * by a theme's settings (`builder.json`, docs/features/theme-contract.md).
 *
 * A theme built with the settings puts its choice on the shell as attributes:
 * `data-look-surface="glass"`, `data-density="compact"`, `data-motion="none"`.
 * They are set on the document element and on `.app-shell`, by the server for the
 * first frame and by the Mini App afterwards. A theme without settings (every
 * theme of `theme_api` 1) gets none of them, so it looks as it did.
 *
 * The core draws a look in the cascade layer `core.looks`, above its own styles
 * and below the layers of themes. Every rule of a look is gated by its attribute:
 * the default value of a look (`plain`, `fill`, `regular`) has no rules, and a
 * theme that does not choose a look is drawn by the core's own styles.
 *
 * Inherited looks (`THEME_INHERITED_LOOKS`: `win95`, `ascii`) are the former
 * built-in themes of `theme_api` 1. They keep the cascade those themes had: their
 * sheets lie in `core.base`, after the core's own styles, gated by their attribute
 * the same way. They are whole looks (surfaces, buttons, tiles, headings at once);
 * where a theme combines one with a look of `core.looks`, the `core.looks` one wins
 * on the elements both draw, so the theme editor offers them as a whole.
 *
 * Large looks are separate style sheets (the built-in themes' own), loaded only
 * by the shops whose theme uses them; see `lookStyleSheetHref()`.
 *
 * Rules for changes: as for parts. A value is added freely; renaming one keeps the
 * old value working for two minor releases; removing one needs a new `theme_api`.
 *
 * `backend/config/theme_packages/contract/theme-contract.json` carries these
 * lists (`npm --prefix frontend run generate:theme-contract`), and the server's
 * schema of `builder.json` (`backend/config/theme_packages/builder.py`) is
 * checked against it.
 */

import { THEME_FONT_VALUES, THEME_STYLE_SETTINGS } from "./styleSettings";
import { heroSheetView } from "./hero";

export type ThemeSettingSpec = {
  /** The attribute on the shell that carries the value. */
  readonly attribute: string;
  readonly summary: string;
  /** Values, each with what it draws. */
  readonly values: Readonly<Record<string, string>>;
  /** The value the core draws when the theme does not choose: no rules. */
  readonly default: string;
};

/** Sizes of the menu a theme may choose, in pixels: from, to, step. */
export const NAV_HEIGHT_RANGE = [44, 76, 2] as const;
export const NAV_ICON_RANGE = [16, 28, 1] as const;
/** The core's own sizes of the menu on a phone. */
export const NAV_HEIGHT_DEFAULT = 64;
export const NAV_ICON_DEFAULT = 21;

/** The shade under a window of the cabinet, per cent of black, and its blur, in pixels. */
export const DIALOG_DIM_RANGE = [0, 96, 4] as const;
export const DIALOG_BLUR_RANGE = [0, 24, 2] as const;
/** The core's own shade (`--overlay-scrim`, 0.56) and blur. */
export const DIALOG_DIM_DEFAULT = 56;
export const DIALOG_BLUR_DEFAULT = 0;

/** Ways of drawing a kind of element. */
export const THEME_LOOKS = {
  surface: {
    attribute: "data-look-surface",
    summary: "Cards, panels, windows and the page under them.",
    values: {
      plain: "The core's own surfaces.",
      win95: "Raised grey panels, title bars and bevels of Windows 95, with its pixel icons.",
      ascii: "A text terminal: monospaced type, frames drawn with characters, a raster page.",
    },
    default: "plain",
  },
  background: {
    attribute: "data-look-background",
    summary: "What lies behind the cabinet's screens (lib/theme/background.ts).",
    values: {
      plain: "The core's own colour of the page.",
      dots: "A raster of dots: their size, step and strength.",
      grid: "A grid of lines: their width, step and strength.",
      light: "The light of the accent colour from the top, the middle or the corners.",
      scene: "The lit stage of the purchase windows: a spot from above, the floor's light.",
      tariff: "The light of the colour of the customer's tariff.",
      media: "A picture of the shop's media library, one for each scheme and for a phone.",
      shapes: "Rendered shapes in two colours, made for glass to blur.",
    },
    default: "plain",
  },
} as const satisfies Record<string, ThemeSettingSpec>;

/**
 * Settings of the whole shell: how dense it is, how much it moves, its type, the
 * menu on a phone. The vibration of
 * Telegram is the checkout template's until the template takes its style from the
 * theme (plan stage 8); a setting without an effect is not offered.
 */
export const THEME_SHELL_SETTINGS = {
  density: {
    attribute: "data-density",
    summary: "Gaps and paddings: the space roles --space-1…6.",
    values: {
      compact: "Smaller gaps and paddings.",
      regular: "The core's own spacing.",
      relaxed: "Larger gaps and paddings.",
    },
    default: "regular",
  },
  motion: {
    attribute: "data-motion",
    summary: "Transitions and animations: the motion roles --motion-base, -slow.",
    values: {
      smooth: "The core's own transitions.",
      subtle: "Shorter transitions.",
      none: "No transitions and no animations.",
    },
    default: "smooth",
  },
  font_ui: {
    attribute: "data-font-ui",
    summary: "The type of the interface: the role --font-ui.",
    values: {
      system: "The core's own type (or the theme's font_sans).",
      mono: "Monospaced type.",
      serif: "Type with serifs.",
      retro: "Tahoma, as in old desktop systems.",
      ...THEME_FONT_VALUES,
    },
    default: "system",
  },
  font_display: {
    attribute: "data-font-display",
    summary: "Headings and names (of tariffs, screens): the role --font-display.",
    values: {
      theme: "As the interface.",
      serif: "Type with serifs.",
      grotesque: "A dense grotesque.",
      mono: "Monospaced type.",
      ...THEME_FONT_VALUES,
    },
    default: "theme",
  },
  nav: {
    attribute: "data-nav",
    summary: "The menu of the cabinet on a phone (lib/theme/nav.ts draws each format).",
    values: {
      bar: "A bar from side to side, without corners, flush with the edge it stands at.",
      island: "The core's own bar floating over the content, clear of the edge.",
      seg: "The items as icons in a narrow capsule.",
      sheet: "A button at the bottom names the open section and raises the others in a sheet.",
      fab: "A round button opens the items in a fan.",
      launcher:
        "No menu: the sections are tiles on the home screen, a button in the header goes back.",
    },
    default: "island",
  },
  home_view: {
    attribute: "data-home-view",
    summary:
      "The subscription block of the home screen. Without it the shop's «Compact home» decides between the card and the compact view.",
    values: {
      card: "The core's own card: status, tariff and date apart.",
      compact: "Subscription, traffic and balance in one card.",
      line: "One low row: the tariff, its end, what is left of the term.",
      ticket: "A pass: the tariff and a stub to tear off with the term.",
      ring: "What is left of the term and of the traffic, as rings.",
      plate: "One number over the whole card: what is left of the term.",
      stage: "The tariff's glass figure standing on the card.",
      poster: "The tariff's picture with its name, large.",
      scale: "The end date over a scale of the paid period.",
    },
    default: "card",
  },
  haptics: {
    attribute: "data-haptics",
    summary:
      "How a phone answers a touch in the purchase windows. Without it each template keeps its own.",
    values: {
      off: "No haptics.",
      light: "A light tap.",
      medium: "A medium tap.",
      heavy: "A strong tap.",
    },
    default: "light",
  },
  animate_values: {
    attribute: "data-animate-values",
    summary:
      "Prices and limits roll to a new value in the purchase windows. Without it each template keeps its own.",
    values: {
      on: "Numbers roll to the new value.",
      off: "Numbers change at once.",
    },
    default: "on",
  },
  nav_place: {
    attribute: "data-nav-place",
    summary:
      "The edge the menu stands at: the bar, the island and the capsule. Without it the bar and the island stand at the bottom, the capsule on top.",
    values: {
      bottom: "At the bottom edge, over the safe area.",
      top: "On top, under the header of Telegram.",
    },
    default: "bottom",
  },
  nav_pos: {
    attribute: "data-nav-pos",
    summary: "How the island is aligned (the menu `island`).",
    values: {
      stretch: "The core's own: across the width, with the screen's margins.",
      center: "A narrow island in the middle.",
      left: "A narrow island at the left edge.",
      right: "A narrow island at the right edge.",
    },
    default: "stretch",
  },
  nav_active: {
    attribute: "data-nav-active",
    summary: "How the current item of the menu is marked.",
    values: {
      tint: "The core's own: the accent colour over a light wash of it.",
      pill: "Filled with the accent colour, the text over it in contrast.",
      line: "A line of the accent colour at the edge of the item, no fill; a ring around a round item of the fan.",
    },
    default: "tint",
  },
  nav_labels: {
    attribute: "data-nav-labels",
    summary: "The labels of the menu's items (on a computer, of the bar on top).",
    values: {
      auto: "The core's own: under every icon while they fit, icons only when the items are many; the capsule shows icons only, the bar on top of a computer the names.",
      always:
        "Under every icon, also where the core leaves them out: the names grow smaller to fit, and on a phone with no room even then only the current item keeps its name.",
      active: "Only at the current item.",
      none: "Icons only; the label stays for screen readers.",
    },
    default: "auto",
  },
  nav_height: {
    attribute: "data-nav-height",
    summary: "The height of the menu on a phone.",
    values: {
      core: "The core's own: 64 px.",
      own: "The height the theme gives: --bottom-nav-height.",
    },
    default: "core",
  },
  nav_icon: {
    attribute: "data-nav-icon",
    summary: "The size of the menu's icons.",
    values: {
      core: "The core's own: 21 px.",
      own: "The size the theme gives: --nav-icon.",
    },
    default: "core",
  },
  nav_desktop: {
    attribute: "data-nav-desktop",
    summary: "The menu of the cabinet on a computer.",
    values: {
      column: "The core's own column at the left edge.",
      topbar: "A bar floating on top, in the middle, with the logo in it.",
      launcher:
        "No menu: the sections are tiles on the home screen, a button in the header goes back.",
    },
    default: "column",
  },
  // The windows and notices of the cabinet (`screens.cabinet.dialogs`); the
  // purchase windows follow their template.
  dialog_place: {
    attribute: "data-dialog-place",
    summary: "Where the windows of the cabinet open.",
    values: {
      center: "The core's own: a card in the middle of the screen.",
      sheet: "A sheet rising from the bottom edge.",
      page: "The whole screen.",
    },
    default: "center",
  },
  dialog_dim: {
    attribute: "data-dialog-dim",
    summary: "How dark the screen grows under a window of the cabinet.",
    values: {
      core: "The core's own: 56 %.",
      own: "The shade the theme gives: --theme-dialog-dim.",
    },
    default: "core",
  },
  dialog_blur: {
    attribute: "data-dialog-blur",
    summary: "How much the screen under a window of the cabinet is blurred.",
    values: {
      core: "The core's own: none.",
      own: "The blur the theme gives: --theme-dialog-blur.",
    },
    default: "core",
  },
  toast_place: {
    attribute: "data-toast-place",
    summary:
      "Where the short notices of the cabinet appear. On a phone they take its width: only the edge shows there.",
    values: {
      "bottom-right": "The core's own: at the bottom, on the right.",
      "bottom-center": "At the bottom, in the middle.",
      "bottom-left": "At the bottom, on the left.",
      "top-left": "On top, on the left.",
      "top-center": "On top, in the middle.",
      "top-right": "On top, on the right.",
    },
    default: "bottom-right",
  },
  bg_place: {
    attribute: "data-bg-place",
    summary: "Where the light of the accent comes from (background `light`).",
    values: {
      top: "The core's own: from the top.",
      center: "From the middle of the screen.",
      corners: "From two corners.",
    },
    default: "top",
  },
  bg_fit: {
    attribute: "data-bg-fit",
    summary: "How the picture of the background fills the screen (background `media`).",
    values: {
      cover: "The core's own: the whole screen, cut at the edges.",
      contain: "The whole picture, the colour of the page around it.",
      tile: "Tiles from the top left, --bg-tile wide.",
    },
    default: "cover",
  },
  bg_position: {
    attribute: "data-bg-position",
    summary: "Which part of the picture stays in sight (background `media`).",
    values: {
      center: "The core's own: the middle.",
      top: "The top.",
      bottom: "The bottom.",
    },
    default: "center",
  },
  bg_motion: {
    attribute: "data-bg-motion",
    summary:
      "How a light (`light`, `scene`, `tariff`) or the `shapes` move; the pace is --bg-speed. The shapes take `drift` and `breathe`.",
    values: {
      none: "The core's own: it stands still.",
      shimmer: "Two layers of the light shimmer into each other (lights only).",
      drift: "The light drifts slowly to and fro; the shapes float and turn a little.",
      spin: "The light turns slowly round (lights only).",
      breathe:
        "The light or the shapes breathe: the strength rises and falls, the size a little too.",
    },
    default: "none",
  },
  bg_design: {
    attribute: "data-bg-design",
    summary: "The drawing of a background (`light`, `tariff`, `shapes`; each has its own set).",
    values: {
      soft: "The core's own: an aura (`light`), a halo (`tariff`).",
      rays: "Rays from above (`light`).",
      horizon: "A rim of light at the top and a glow at the bottom (`light`).",
      duo: "The tariff's colour and the accent, from two sides (`tariff`).",
      spheres: "The core's own of `shapes`: two spheres.",
      rings: "Two linked rings (`shapes`).",
      ribbons: "Flowing ribbons across the screen (`shapes`).",
      figures: "Up to three glass figures of the media library (`shapes`).",
    },
    default: "soft",
  },
  bg_grain: {
    attribute: "data-bg-grain",
    summary: "The fine grain over the background `shapes`.",
    values: {
      fine: "The core's own: a fine grain.",
      medium: "A grain that shows.",
      strong: "A coarse film grain.",
      none: "A clean background.",
    },
    default: "fine",
  },
  bg_tint: {
    attribute: "data-bg-tint",
    summary: "The colour of the glass figures of the background (`shapes`, drawing `figures`).",
    values: {
      theme: "The core's own: the two colours of the shapes.",
      own: "The colours of the figures' own glass.",
    },
    default: "theme",
  },
  bg_pixels: {
    attribute: "data-bg-pixels",
    summary: "How a picture of the background is scaled (background `media`).",
    values: {
      smooth: "The core's own: smoothed.",
      crisp: "Pixel by pixel: the picture of a pixel drawing stays sharp.",
    },
    default: "smooth",
  },
  // The style given by parameters: material, borders, buttons, bars, icons, type.
  ...THEME_STYLE_SETTINGS,
} as const satisfies Record<string, ThemeSettingSpec>;

export type ThemeLookName = keyof typeof THEME_LOOKS;
export type ThemeShellSettingName = keyof typeof THEME_SHELL_SETTINGS;
export type ThemeLooks = {
  [K in ThemeLookName]?: keyof (typeof THEME_LOOKS)[K]["values"];
};
export type ThemeShellSettings = {
  [K in ThemeShellSettingName]?: keyof (typeof THEME_SHELL_SETTINGS)[K]["values"];
};
export type Density = keyof (typeof THEME_SHELL_SETTINGS)["density"]["values"];
export type Motion = keyof (typeof THEME_SHELL_SETTINGS)["motion"]["values"];
export type FontUi = keyof (typeof THEME_SHELL_SETTINGS)["font_ui"]["values"];
export type FontDisplay = keyof (typeof THEME_SHELL_SETTINGS)["font_display"]["values"];
export type NavPlace = keyof (typeof THEME_SHELL_SETTINGS)["nav_place"]["values"];
export type NavPosition = keyof (typeof THEME_SHELL_SETTINGS)["nav_pos"]["values"];
export type NavActive = keyof (typeof THEME_SHELL_SETTINGS)["nav_active"]["values"];
export type NavLabels = keyof (typeof THEME_SHELL_SETTINGS)["nav_labels"]["values"];
export type NavDesktop = keyof (typeof THEME_SHELL_SETTINGS)["nav_desktop"]["values"];
export type DialogPlace = keyof (typeof THEME_SHELL_SETTINGS)["dialog_place"]["values"];
export type ToastPlace = keyof (typeof THEME_SHELL_SETTINGS)["toast_place"]["values"];
export type HomeSubscriptionView = keyof (typeof THEME_SHELL_SETTINGS)["home_view"]["values"];
export type ThemeHaptics = keyof (typeof THEME_SHELL_SETTINGS)["haptics"]["values"];
export type ThemeAnimateValues = keyof (typeof THEME_SHELL_SETTINGS)["animate_values"]["values"];
export type LookBackground = keyof (typeof THEME_LOOKS)["background"]["values"];
export type BgGrain = keyof (typeof THEME_SHELL_SETTINGS)["bg_grain"]["values"];
export type BgTint = keyof (typeof THEME_SHELL_SETTINGS)["bg_tint"]["values"];
export type BgPlace = keyof (typeof THEME_SHELL_SETTINGS)["bg_place"]["values"];
export type BgFit = keyof (typeof THEME_SHELL_SETTINGS)["bg_fit"]["values"];
export type BgPosition = keyof (typeof THEME_SHELL_SETTINGS)["bg_position"]["values"];
export type BgMotion = keyof (typeof THEME_SHELL_SETTINGS)["bg_motion"]["values"];
export type BgDesign = keyof (typeof THEME_SHELL_SETTINGS)["bg_design"]["values"];
/** What a theme chose: looks and shell settings, as the theme entry carries them (`looks`). */
export type ThemeStyleChoice = ThemeLooks & ThemeShellSettings;

export const THEME_LOOK_NAMES = Object.keys(THEME_LOOKS) as ThemeLookName[];
export const THEME_SHELL_SETTING_NAMES = Object.keys(
  THEME_SHELL_SETTINGS
) as ThemeShellSettingName[];

const SETTINGS: Record<string, ThemeSettingSpec> = { ...THEME_LOOKS, ...THEME_SHELL_SETTINGS };

/**
 * Views of the home screen's subscription drawn by a style sheet of their own,
 * `home-<view>.css`: the build makes it from the view's styles and those of the parts of the
 * checkout window it draws with (`frontend/scripts/home-view-sheets.mjs`), and it is served
 * in `core.looks`.
 */
export const HOME_VIEW_STYLE_SHEETS = [
  "line",
  "ticket",
  "ring",
  "plate",
  "stage",
  "poster",
  "scale",
  "compact",
] as const;

/**
 * Looks drawn by a style sheet of their own (`style.css` of the built-in themes of the
 * same look, and the home views above): the large ones, which every other shop would
 * load for nothing. `backend/bot/app/web/webapp/assets_looks.py`
 * lists the same.
 */
export const THEME_LOOK_STYLE_SHEETS = [
  "win95",
  "ascii",
  "home-line",
  "home-ticket",
  "home-ring",
  "home-plate",
  "home-stage",
  "home-poster",
  "home-scale",
  "home-compact",
  "effect-fall",
] as const;
export type ThemeLookStyleSheet = (typeof THEME_LOOK_STYLE_SHEETS)[number];

/** Looks of former built-in themes, drawn in `core.base` (see the top of this file). */
export const THEME_INHERITED_LOOKS: readonly ThemeLookStyleSheet[] = ["win95", "ascii"];
/** The layer of the inherited looks; `css-layers.mjs` and `assets_looks.py` repeat it. */
export const THEME_INHERITED_LOOKS_LAYER = "core.base";

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

/**
 * The choice of a theme entry, keeping only known settings and values. Unknown
 * ones are dropped, so a newer server never breaks an older Mini App.
 */
export function themeStyleChoice(entry: unknown): ThemeStyleChoice {
  const source = isRecord(entry) && isRecord(entry.looks) ? entry.looks : {};
  const out: Record<string, string> = {};
  for (const [name, spec] of Object.entries(SETTINGS)) {
    const value = source[name];
    if (typeof value === "string" && Object.hasOwn(spec.values, value)) out[name] = value;
  }
  return out as ThemeStyleChoice;
}

/** The attributes of the shell for a theme entry: none for a theme without settings. */
export function themeShellAttributes(entry: unknown): Record<string, string> {
  const choice: Record<string, string> = themeStyleChoice(entry);
  const out: Record<string, string> = {};
  for (const [name, value] of Object.entries(choice)) out[SETTINGS[name].attribute] = value;
  return out;
}

/** Every attribute the shell may carry for a theme's choice. */
export const THEME_SHELL_ATTRIBUTES = Object.values(SETTINGS).map((spec) => spec.attribute);

/**
 * Set on the document element while a look sheet the shell needs is loading: the
 * shell stays hidden (styles/shell-settings.css), so the core's look does not
 * flash before the theme's. `LOOK_SHEET_WAIT_MS` bounds the wait.
 */
export const LOOK_PENDING_ATTRIBUTE = "data-look-pending";
export const LOOK_SHEET_WAIT_MS = 4000;

/** The theme lists the blocks of the home screen (`layout.home.order`). */
function arrangesHome(entry: unknown): boolean {
  const layout = isRecord(entry) && isRecord(entry.layout) ? entry.layout : {};
  const order = isRecord(layout.home) ? layout.home.order : undefined;
  return Array.isArray(order) && order.length > 0;
}

/** The looks of an entry that need their own style sheet, in a stable order. */
export function themeLookStyleSheets(entry: unknown): ThemeLookStyleSheet[] {
  const choice = themeStyleChoice(entry);
  const chosen = new Set<string>(
    // A home view's sheet is named by its view, not a class: no template of a class here.
    Object.entries(choice).map(([name, value]) => (name === "home_view" ? "home-" + value : value))
  );
  // «Compact» of a shop that does not arrange its blocks is the core's own summary.
  if (!arrangesHome(entry)) chosen.delete("home-compact");
  // The hero of the home screen draws with a view's parts: it needs that view's sheet.
  const hero = heroSheetView(entry);
  if (hero) chosen.add("home-" + hero);
  return THEME_LOOK_STYLE_SHEETS.filter((name) => chosen.has(name));
}

/**
 * The address of a look's style sheet (`/webapp-looks/<name>.css`), served in its
 * layer; `version` is what the Mini App's config gives (`lookStyleSheetsVersion`),
 * so a new build is a new address.
 */
export function lookStyleSheetHref(name: ThemeLookStyleSheet, version = ""): string {
  const query = version ? `?v=${encodeURIComponent(version)}` : "";
  return `/webapp-looks/${name}.css${query}`;
}
