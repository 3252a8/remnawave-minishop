/**
 * Settings of the style given by parameters: the material of the
 * surfaces, the borders and shadows, the buttons, the bars of traffic, the icons, the
 * type of the buttons and the menu, and the thresholds of the shell's states.
 *
 * Each is a value of the contract, as the other shell settings of `looks.ts` (which
 * spreads these into `THEME_SHELL_SETTINGS`): a theme built from settings puts its
 * choice on the shell as an attribute, `styles/theme-style.css` draws it in
 * `core.looks`. Numbers (the corners, the shadow, heights and sizes) are tokens; their
 * attribute only says the theme has one of its own (`own`); see `style.ts`. A theme that chooses nothing gets no attribute and looks as it did.
 *
 * Where a base draws a whole look of its own (Win95, ASCII), the core's own value is
 * drawn too when a theme chooses it, so a parameter always shows over any base.
 *
 * `backend/config/webapp_themes_style.py` repeats the values for the server.
 */
import type { ThemeSettingSpec } from "./looks";

/** A scale of numbers as the values of a setting: from, to, step. */
export function scaleValues(
  [from, to, step]: readonly [number, number, number],
  unit = " px.",
  decimals = 0
): Record<string, string> {
  const out: Record<string, string> = {};
  // Counted in tenths, so 1.2 is not 1.2000000000000002. A scale with decimals writes
  // every value with them ("1.0"): JavaScript would put whole keys before the others.
  for (
    let tenth = Math.round(from * 10);
    tenth <= Math.round(to * 10);
    tenth += Math.round(step * 10)
  ) {
    const value = (tenth / 10).toFixed(decimals);
    out[value] = `${value}${unit}`;
  }
  return out;
}

export const MATERIAL_BLUR_RANGE = [0, 32, 4] as const;
/** Per cent of the surface's own colour in the glass: the rest is the page behind it. */
export const MATERIAL_FILL_RANGE = [10, 90, 5] as const;
export const BORDER_WIDTH_RANGE = [0, 4, 1] as const;
export const BUTTON_HEIGHT_RANGE = [34, 64, 2] as const;
export const PROGRESS_HEIGHT_RANGE = [4, 20, 1] as const;
export const ICON_STROKE_RANGE = [1, 3, 0.2] as const;
export const ICON_SIZE_RANGE = [14, 28, 1] as const;
export const TRAFFIC_LOW_RANGE = [50, 95, 5] as const;
/** Hours before the end of a subscription that count as «expiring». */
export const SUB_EXPIRING_HOURS = [6, 12, 24, 48, 72, 168] as const;

/**
 * Fonts a theme may choose for a role besides the core's own stacks: each with its
 * stack and the family the Mini App loads from Google Fonts, as it does for the
 * `font_sans` token.
 */
export const THEME_FONTS = {
  inter: { stack: '"Inter", system-ui, sans-serif', google: "Inter" },
  onest: { stack: '"Onest", system-ui, sans-serif', google: "Onest" },
  manrope: { stack: '"Manrope", system-ui, sans-serif', google: "Manrope" },
  nunito: { stack: '"Nunito", system-ui, sans-serif', google: "Nunito" },
  unbounded: { stack: '"Unbounded", system-ui, sans-serif', google: "Unbounded" },
  plex: { stack: '"IBM Plex Mono", ui-monospace, monospace', google: "IBM Plex Mono" },
} as const;
export type ThemeFontId = keyof typeof THEME_FONTS;

/** The fonts above as values of a role, with what each draws; `file` is the theme's own. */
export const THEME_FONT_VALUES = {
  inter: "Inter.",
  onest: "Onest.",
  manrope: "Manrope.",
  nunito: "Nunito, rounded.",
  unbounded: "Unbounded, wide.",
  plex: "IBM Plex Mono.",
  file: "The theme's own font, a file of the media library (font_files of the entry).",
} as const satisfies Record<ThemeFontId | "file", string>;

/** The family a font file of a role is declared under (`@font-face`, `themeFontFaces`). */
export const THEME_FONT_FILE_FAMILIES = {
  ui: "Minishop Theme UI",
  display: "Minishop Theme Display",
  buttons: "Minishop Theme Buttons",
  menu: "Minishop Theme Menu",
} as const;
export type ThemeFontRole = keyof typeof THEME_FONT_FILE_FAMILIES;
/** A font of the media library: `/api/checkout-layouts/assets/<sha256>.<ext>`. */
export const FONT_FILE_URL =
  /^\/api\/checkout-layouts\/assets\/[0-9a-f]{64}\.(woff2|woff|ttf|otf)$/;
/** The demo keeps an upload as a data address. */
export const DEMO_FONT_FILE = /^data:font\/(woff2|woff|ttf|otf);base64,[A-Za-z0-9+/=]+$/;
export function isFontFileUrl(value: unknown): value is string {
  return typeof value === "string" && (FONT_FILE_URL.test(value) || DEMO_FONT_FILE.test(value));
}

/** The items of the menu a theme may give an icon of its own (`style.icons.set`). */
export const ICON_SET_NAMES = [
  "home",
  "invite",
  "partner",
  "devices",
  "support",
  "settings",
] as const;
export type IconSetName = (typeof ICON_SET_NAMES)[number];

const ROLE_FONT_VALUES = {
  ui: "As the interface.",
  mono: "Monospaced type.",
  serif: "Type with serifs.",
  ...THEME_FONT_VALUES,
} as const;

export const THEME_STYLE_SETTINGS = {
  radius: {
    attribute: "data-radius",
    summary:
      "Corners by roles: cards, fields, tiles and pills take the tokens --radius-card, -control, -tile, -pill.",
    values: {
      core: "The core's own corners (the --radius token, if any).",
      roles: "The theme gives the corners of each role.",
    },
    default: "core",
  },
  material: {
    attribute: "data-material",
    summary: "The material of cards, windows and the menu.",
    values: {
      solid: "The core's own solid surfaces.",
      glass: "Frosted glass: a sheen and a thin bright rim over a strongly blurred page.",
      crystal: "Thick clear glass: a bevelled, iridescent edge over a lightly blurred page.",
      tint: "Surfaces tinted with the accent colour.",
      outline: "No fill: an outline of the accent colour.",
    },
    default: "solid",
  },
  border_width: {
    attribute: "data-border-width",
    summary: "The width of the borders of cards, fields and buttons.",
    values: {
      core: "The core's own: 1 px.",
      own: "The width the theme gives: --theme-border-width.",
    },
    default: "core",
  },
  border_color: {
    attribute: "data-border-color",
    summary: "The colour of those borders.",
    values: {
      border: "The core's own: the colour of borders.",
      text: "The colour of the text.",
      accent: "The accent colour.",
    },
    default: "border",
  },
  border_style: {
    attribute: "data-border-style",
    summary: "How the border of the cards is drawn, in the same width and colour.",
    values: {
      line: "The core's own: a line around.",
      corners: "Brackets at the four corners.",
    },
    default: "line",
  },
  shadow: {
    attribute: "data-shadow",
    summary: "The shadow of cards and tiles: the token --theme-shadow (style.ts).",
    values: {
      core: "The core's own shadows.",
      own: "The shadow the theme gives by offset, blur, density and colour.",
    },
    default: "core",
  },
  button_fill: {
    attribute: "data-button-fill",
    summary: "How the main buttons are filled.",
    values: {
      gradient: "The core's own: a gradient of the accent colour.",
      flat: "A flat fill of the accent colour.",
      soft: "A light tint of the accent colour, the text in the accent.",
      outline: "An outline of the accent colour, no fill.",
      raised: "A key: a flat fill over a darker lower edge, pressed in by a finger.",
    },
    default: "gradient",
  },
  button_shadow: {
    attribute: "data-button-shadow",
    summary:
      "The shadow of buttons: none by default; a button with one keeps it inside its container.",
    values: {
      none: "The core's own: no shadow.",
      card: "The shadow of the cards (--theme-shadow).",
      own: "A shadow of their own (--theme-button-shadow).",
    },
    default: "none",
  },
  button_height: {
    attribute: "data-button-height",
    summary: "The height of buttons.",
    values: {
      core: "The core's own: 46 px.",
      own: "The height the theme gives: --theme-button-height.",
    },
    default: "core",
  },
  button_caps: {
    attribute: "data-button-caps",
    summary: "The labels of buttons.",
    values: {
      written: "The core's own: as written.",
      caps: "In capitals, spaced out.",
    },
    default: "written",
  },
  button_shape: {
    attribute: "data-button-shape",
    summary: "The corners of buttons.",
    values: {
      rounded: "Rounded by the role --radius-button (style.shape.radius.button).",
    },
    default: "rounded",
  },
  progress: {
    attribute: "data-progress",
    summary: "The bars of traffic and devices.",
    values: {
      solid: "A flat bar of one colour, no glow.",
      glow: "The core's own: a gradient of the accent colour that glows.",
      segments: "Separate segments.",
      dashes: "A dashed bar.",
      blocks: "Square blocks, as a text terminal draws them.",
    },
    default: "glow",
  },
  progress_height: {
    attribute: "data-progress-height",
    summary: "The thickness of those bars.",
    values: {
      core: "The core's own: 8 px.",
      own: "The thickness the theme gives: --theme-progress-height.",
    },
    default: "core",
  },
  traffic_low: {
    attribute: "data-traffic-low",
    summary: "The share of the traffic used from which the shell's state is «low» (data-traffic).",
    values: scaleValues(TRAFFIC_LOW_RANGE, " %."),
    default: "80",
  },
  sub_expiring: {
    attribute: "data-sub-expiring",
    summary: "Hours before the end from which the subscription's state is «expiring» (data-sub).",
    values: Object.fromEntries(
      SUB_EXPIRING_HOURS.map((hours) => [String(hours), `${hours} h.`])
    ) as Record<string, string>,
    default: "24",
  },
  icon_stroke: {
    attribute: "data-icon-stroke",
    summary: "The width of the lines of the icons.",
    values: {
      core: "The core's own: 2.",
      own: "The width the theme gives: --theme-icon-stroke.",
    },
    default: "core",
  },
  icon_set: {
    attribute: "data-icon-set",
    summary:
      "Icons of the menu's items of the theme's own: pictures of the media library (--icon-<item>) and glass figures (--icon-<item>-art).",
    values: {
      core: "The core's own icons.",
      own: "The theme's pictures where it gives one, the core's elsewhere.",
    },
    default: "core",
  },
  icon_color: {
    attribute: "data-icon-color",
    summary:
      "The colour of the menu's own icons that are pictures of the media library; a glass figure is always in its own.",
    values: {
      item: "The item's: the picture is a mask its colour fills.",
      own: "The picture's own.",
    },
    default: "item",
  },
  icon_size: {
    attribute: "data-icon-size",
    summary: "The size of the icons of buttons, rows and cards (the menu's: nav_icon).",
    values: {
      core: "The core's own: 18 px.",
      own: "The size the theme gives: --theme-icon-size.",
    },
    default: "core",
  },
  heading_caps: {
    attribute: "data-heading-caps",
    summary: "Headings of screens and sections.",
    values: {
      written: "The core's own: as written.",
      caps: "In capitals, spaced out.",
    },
    default: "written",
  },
  font_button: {
    attribute: "data-font-button",
    summary: "The type of buttons.",
    values: ROLE_FONT_VALUES,
    default: "ui",
  },
  font_menu: {
    attribute: "data-font-menu",
    summary: "The type of the menu.",
    values: ROLE_FONT_VALUES,
    default: "ui",
  },
} as const satisfies Record<string, ThemeSettingSpec>;

export type ThemeStyleSettingName = keyof typeof THEME_STYLE_SETTINGS;
export type ValueOf<K extends ThemeStyleSettingName> =
  keyof (typeof THEME_STYLE_SETTINGS)[K]["values"];
