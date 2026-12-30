/**
 * The style of `builder.json` given by parameters: corners by
 * roles, the border and the shadow (`style.shape`), the material of the surfaces,
 * the buttons, the bars of traffic, the icons and the type of the buttons and the
 * menu. `builderCompile.ts` turns them into the theme entry with `styleLooks()`
 * (attributes of the shell, `styleSettings.ts`) and `styleTokens()` (the corners and
 * the shadow as custom properties).
 *
 * The server's schema is `backend/config/theme_packages/builder_style.py`; the two
 * are compared by `tests/contracts/test_theme_builder_schema.py`.
 */
import {
  ICON_SET_NAMES,
  THEME_FONT_FILE_FAMILIES,
  isFontFileUrl,
  type IconSetName,
  type ThemeFontRole,
  type ValueOf,
} from "./styleSettings";
import { isThemeGlass } from "../appearance/art/themeArt";
import { themeArtIcon } from "../appearance/art/themeArtLazy";

export const BUILDER_RADIUS_LIMIT = 32;
/** A pill's corners: up to the limit, or this for round ends. */
export const BUILDER_PILL_ROUND = 999;
export const SHADOW_X_RANGE = [-8, 8, 1] as const;
export const SHADOW_Y_RANGE = [0, 16, 1] as const;
export const SHADOW_BLUR_RANGE = [0, 40, 1] as const;
export const SHADOW_ALPHA_RANGE = [0, 100, 5] as const;
/** What a shadow is drawn with when the theme sets only some of its parts. */
export const SHADOW_DEFAULTS = { x: 0, y: 4, blur: 16, alpha: 25, color: "dark" } as const;

export const BUILDER_RADIUS_ROLES = ["card", "control", "button", "tile", "pill"] as const;
export type BuilderRadiusRole = (typeof BUILDER_RADIUS_ROLES)[number];
/** Pixels by role, 0…`BUILDER_RADIUS_LIMIT`; a pill also `BUILDER_PILL_ROUND`. */
export type BuilderRadius = {
  card?: number;
  control?: number;
  button?: number;
  tile?: number;
  pill?: number;
};

export type BuilderBorder = {
  /** Pixels: `BORDER_WIDTH_RANGE`. */
  width?: number;
  color?: ValueOf<"border_color">;
  /** A line around or brackets at the corners (`data-border-style`). */
  style?: ValueOf<"border_style">;
};

/** `text` and `accent` follow the scheme; a colour of its own is `#rrggbb`. */
/**
 * `dark` (black, the default), `accent`, `text` (light in the dark scheme) or `#rrggbb`.
 * The dark scheme draws every shadow lighter (`--theme-shadow-strength`, theme-style.css).
 */
export type ShadowColor = "dark" | "text" | "accent" | `#${string}`;
export type BuilderShadow = {
  x?: number;
  y?: number;
  blur?: number;
  /** Per cent of the colour. */
  alpha?: number;
  color?: ShadowColor;
};

export type BuilderShape = {
  /** Pixels for every role at once, or by roles. */
  radius?: number | BuilderRadius;
  border?: BuilderBorder;
  shadow?: BuilderShadow;
};

export type BuilderMaterial = {
  kind?: ValueOf<"material">;
  /** Pixels of blur under glass: `MATERIAL_BLUR_RANGE`. */
  blur?: number;
  /** Per cent of the surface's colour in the glass: `MATERIAL_FILL_RANGE`. */
  fill?: number;
};

export type BuilderButtons = {
  fill?: ValueOf<"button_fill">;
  /** Pixels: `BUTTON_HEIGHT_RANGE`. */
  height?: number;
  caps?: boolean;
  /** The buttons' shadow: «card» the cards' own, one of their own, or none (unset). */
  shadow?: "card" | BuilderShadow;
};

/** The shell's states: traffic «low» from `low` per cent, the subscription «expiring» `expiring` hours before its end. */
export type BuilderThresholds = {
  low?: number;
  expiring?: number;
};

export type BuilderProgress = {
  kind?: ValueOf<"progress">;
  /** Pixels: `PROGRESS_HEIGHT_RANGE`. */
  height?: number;
  thresholds?: BuilderThresholds;
};

/** A font of the theme's own for a role: a file of the media library. */
export type BuilderFontFile = {
  file: string;
};
/** A role's font: one of the contract's values, or a file of the theme's own. */
export type BuilderRoleFont<T extends string> = T | BuilderFontFile;

/** A picture of the media library: the own icons of the menu's items. A glass figure or an
 * object of the screens stands there too, `builtin:<name>` (`isThemeGlass`). */
export const ICON_FILE_URL = /^\/api\/checkout-layouts\/assets\/[0-9a-f]{64}\.(svg|png|webp)$/;
const DEMO_ICON_FILE = /^data:image\/(svg\+xml|png|webp);base64,[A-Za-z0-9+/=]+$/;
export function isIconFileUrl(value: unknown): value is string {
  return typeof value === "string" && (ICON_FILE_URL.test(value) || DEMO_ICON_FILE.test(value));
}

export type BuilderIcons = {
  /** The width of the lines: `ICON_STROKE_RANGE`. */
  stroke?: number;
  /** Pixels: `ICON_SIZE_RANGE` (the menu's icons are «Navigation»'s). */
  size?: number;
  /** Icons of the menu's items of the theme's own, by item: pictures of the media library
   * or glass figures and objects of the screens (`builtin:<name>`). */
  set?: Partial<Record<IconSetName, string>>;
  /** The colour of the library's pictures: the item's (unset) or their own; the glass is
   * always in its own. */
  color?: ValueOf<"icon_color">;
};

export type BuilderStyleParts = {
  material?: BuilderMaterial;
  buttons?: BuilderButtons;
  progress?: BuilderProgress;
  icons?: BuilderIcons;
};

type StyleIn = BuilderStyleParts & {
  shape?: BuilderShape;
  type?: {
    ui?: string | BuilderFontFile;
    display?: string | BuilderFontFile;
    buttons?: string | BuilderFontFile;
    menu?: string | BuilderFontFile;
    caps?: boolean;
  };
};

/** The value of a scale as it is written (`1.4`, not `1.4000000000000001`). */
function scaleText(value: number): string {
  return String(Math.round(value * 10) / 10);
}

/** The attributes of the shell the parameters give (names of `looks`). */
export function styleLooks(style: StyleIn | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  if (!style) return out;
  const { shape, material, buttons, progress, icons, type } = style;
  if (shape?.radius && typeof shape.radius === "object" && Object.keys(shape.radius).length)
    out.radius = "roles";
  if (material?.kind) out.material = material.kind;
  if (typeof shape?.border?.width === "number") out.border_width = "own";
  if (shape?.border?.color) out.border_color = shape.border.color;
  if (shape?.border?.style) out.border_style = shape.border.style;
  if (shape?.shadow && Object.keys(shape.shadow).length) out.shadow = "own";
  if (buttons?.fill) out.button_fill = buttons.fill;
  if (buttons?.shadow === "card") out.button_shadow = "card";
  else if (typeof buttons?.shadow === "object" && Object.keys(buttons.shadow).length)
    out.button_shadow = "own";
  if (typeof buttons?.height === "number") out.button_height = "own";
  if (typeof buttons?.caps === "boolean") out.button_caps = buttons.caps ? "caps" : "written";
  if (radiusOf(shape, "button") !== undefined) out.button_shape = "rounded";
  if (progress?.kind) out.progress = progress.kind;
  if (typeof progress?.height === "number") out.progress_height = "own";
  if (typeof progress?.thresholds?.low === "number")
    out.traffic_low = scaleText(progress.thresholds.low);
  if (typeof progress?.thresholds?.expiring === "number")
    out.sub_expiring = scaleText(progress.thresholds.expiring);
  if (typeof icons?.stroke === "number") out.icon_stroke = "own";
  if (typeof icons?.size === "number") out.icon_size = "own";
  if (typeof type?.caps === "boolean") out.heading_caps = type.caps ? "caps" : "written";
  for (const [role, look] of FONT_LOOKS) {
    const font = type?.[role];
    if (font) out[look] = typeof font === "string" ? font : "file";
  }
  if (icons?.set && Object.keys(icons.set).length) out.icon_set = "own";
  if (icons?.color) out.icon_color = icons.color;
  return out;
}

/** Each role of type and the setting of the shell it is (`looks`). */
const FONT_LOOKS: readonly [ThemeFontRole, string][] = [
  ["ui", "font_ui"],
  ["display", "font_display"],
  ["buttons", "font_button"],
  ["menu", "font_menu"],
];

/**
 * The files of the theme's own the parameters name, as fields of the entry: the fonts
 * by role (`font_files`) and the icons of the menu's items (`icon_files`).
 */
export function styleFiles(style: StyleIn | undefined): {
  font_files?: Record<string, string>;
  icon_files?: Record<string, string>;
} {
  const out: { font_files?: Record<string, string>; icon_files?: Record<string, string> } = {};
  const fonts: Record<string, string> = {};
  for (const [role] of FONT_LOOKS) {
    const font = style?.type?.[role];
    if (font && typeof font === "object") fonts[role] = font.file;
  }
  if (Object.keys(fonts).length) out.font_files = fonts;
  const icons = Object.fromEntries(
    Object.entries(style?.icons?.set || {}).filter(([, url]) => typeof url === "string")
  ) as Record<string, string>;
  if (Object.keys(icons).length) out.icon_files = icons;
  return out;
}

function radiusOf(shape: BuilderShape | undefined, role: BuilderRadiusRole): number | undefined {
  const radius = shape?.radius;
  // Format 1 (one number) is the --radius token, which every role follows already.
  if (typeof radius === "number") return undefined;
  return radius?.[role];
}

/** The custom property of each role of corners (`styles/base.css` declares the core's). */
const RADIUS_PROPERTIES: Record<BuilderRadiusRole, readonly string[]> = {
  card: ["--radius-card", "--radius-dialog", "--theme-radius-card"],
  control: ["--radius-control"],
  button: ["--radius-button"],
  tile: ["--radius-tile", "--theme-radius-tile"],
  pill: ["--radius-pill"],
};

/** The shadow the parameters give, as a value of `box-shadow`. */
export function shadowValue(shadow: BuilderShadow): string {
  const x = shadow.x ?? SHADOW_DEFAULTS.x;
  const y = shadow.y ?? SHADOW_DEFAULTS.y;
  const blur = shadow.blur ?? SHADOW_DEFAULTS.blur;
  const alpha = shadow.alpha ?? SHADOW_DEFAULTS.alpha;
  const color = shadow.color ?? SHADOW_DEFAULTS.color;
  const base =
    color === "dark"
      ? "#000000"
      : color === "text"
        ? "var(--text)"
        : color === "accent"
          ? "var(--accent)"
          : color;
  const share = `calc(${alpha}% * var(--theme-shadow-strength, 1))`;
  return `${x}px ${y}px ${blur}px color-mix(in srgb, ${base} ${share}, transparent)`;
}

/** The tokens the parameters give: the corners by roles, the shadows and the numbers. */
export function styleTokens(style: StyleIn | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  const shape = style?.shape;
  if (typeof shape?.radius === "number") out.radius = `${shape.radius}px`;
  else if (shape?.radius)
    for (const role of BUILDER_RADIUS_ROLES) {
      const value = shape.radius[role];
      if (typeof value === "number")
        for (const property of RADIUS_PROPERTIES[role]) out[property] = `${value}px`;
    }
  if (shape?.shadow && Object.keys(shape.shadow).length) {
    out["--theme-shadow"] = shadowValue(shape.shadow);
    Object.assign(out, shadowOffsets(shape.shadow, "--theme-shadow"));
  }
  for (const [property, value, unit] of [
    ["--theme-border-width", shape?.border?.width, "px"],
    ["--material-blur", style?.material?.blur, "px"],
    ["--material-fill", style?.material?.fill, "%"],
    ["--theme-button-height", style?.buttons?.height, "px"],
    ["--theme-progress-height", style?.progress?.height, "px"],
    ["--theme-icon-stroke", style?.icons?.stroke, ""],
    ["--theme-icon-size", style?.icons?.size, "px"],
  ] as const)
    if (typeof value === "number") out[property] = `${scaleText(value)}${unit}`;
  const own = style?.buttons?.shadow;
  if (typeof own === "object" && Object.keys(own).length) {
    out["--theme-button-shadow"] = shadowValue(own);
    Object.assign(out, shadowOffsets(own, "--theme-button-shadow"));
  }
  return out;
}

/** How far a shadow reaches past its element: a button with one keeps the room. */
function shadowOffsets(shadow: BuilderShadow, prefix: string): Record<string, string> {
  return {
    [`${prefix}-x`]: `${shadow.x ?? SHADOW_DEFAULTS.x}px`,
    [`${prefix}-y`]: `${shadow.y ?? SHADOW_DEFAULTS.y}px`,
  };
}

const FONT_FORMATS: Record<string, string> = {
  woff2: "woff2",
  woff: "woff",
  ttf: "truetype",
  otf: "opentype",
};

function fileFields(entry: unknown, field: "font_files" | "icon_files"): Record<string, unknown> {
  const value =
    entry && typeof entry === "object" ? (entry as Record<string, unknown>)[field] : undefined;
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

/** `@font-face` of the theme's fonts by role, as the server writes it for the first frame. */
export function themeFontFaces(entry: unknown): string {
  return Object.entries(fileFields(entry, "font_files"))
    .filter(([role, url]) => Object.hasOwn(THEME_FONT_FILE_FAMILIES, role) && isFontFileUrl(url))
    .map(([role, url]) => {
      const address = url as string;
      const ext = address.startsWith("data:")
        ? address.slice("data:font/".length, address.indexOf(";"))
        : address.slice(address.lastIndexOf(".") + 1);
      const family = THEME_FONT_FILE_FAMILIES[role as ThemeFontRole];
      return `@font-face{font-family:"${family}";src:url("${address}") format("${FONT_FORMATS[ext]}");font-display:swap}`;
    })
    .join("");
}

/**
 * The menu's own icons: a picture of the library (`--icon-<item>`, `--icon-<item>-on`) or a
 * glass figure (`--icon-<item>-art`). The core's icon is gone from the start where a figure
 * stands (`--icon-<item>-glyph`): the figure's file is known a moment later. A name this
 * version does not know leaves the core's icon.
 */
export function themeIconStyle(entry: unknown): string {
  return Object.entries(fileFields(entry, "icon_files"))
    .filter(([name]) => (ICON_SET_NAMES as readonly string[]).includes(name))
    .map(([name, source]) => {
      if (isIconFileUrl(source)) return `--icon-${name}:url("${source}");--icon-${name}-on:1`;
      if (!isThemeGlass(source)) return "";
      const file = themeArtIcon(source);
      if (file === "") return "";
      return `${file ? `--icon-${name}-art:url("${file}");` : ""}--icon-${name}-glyph:0`;
    })
    .filter(Boolean)
    .join(";");
}
