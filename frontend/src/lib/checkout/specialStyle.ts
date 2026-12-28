/**
 * «Special style» of a checkout template (schema 2) and where the purchase window
 * takes its look from (the cases: `windowStyleCases.json`). The block and the fields of
 * schema 1 are kept in step as in `backend/bot/services/checkout_special_style.py`.
 *
 * A template of schema 1 held its look in its own fields (`surface.corners|edges|
 * palette|tiles`, `typography.title_font`, `density`); from schema 2 these are one block,
 * `special_style { enabled, … }`, and off the window looks like the shop's theme. The
 * server keeps both in step; a template of schema 1 gets the block from its fields.
 */
import type {
  CheckoutCorners,
  CheckoutDensity,
  CheckoutEdges,
  CheckoutHaptics,
  CheckoutMotion,
  CheckoutPalette,
  CheckoutTiles,
  CheckoutTitleFont,
} from "./layout.js";

export type CheckoutSpecialStyle = {
  enabled: boolean;
  surface?: CheckoutEdges;
  /** Only square corners differ from the theme for now. */
  radius?: 0;
  title_font?: Exclude<CheckoutTitleFont, "theme">;
  tiles?: CheckoutTiles;
  density?: CheckoutDensity;
  palette?: Exclude<CheckoutPalette, "theme">;
};

export const SPECIAL_STYLE_FIELDS = [
  "surface",
  "radius",
  "title_font",
  "tiles",
  "density",
  "palette",
] as const;

/** The window's look as its card carries it (`checkoutCard.ts`). */
export type CheckoutWindowStyle = {
  corners: CheckoutCorners;
  edges: CheckoutEdges;
  palette: CheckoutPalette;
  tiles: CheckoutTiles;
  title_font: CheckoutTitleFont;
  density: CheckoutDensity;
};

/** What the window has when nobody chose: as the core drew it before themes had a say. */
export const CORE_WINDOW_STYLE: CheckoutWindowStyle = {
  corners: "theme",
  edges: "cards",
  palette: "theme",
  tiles: "plain",
  title_font: "theme",
  density: "regular",
};

/** What a shop's theme says about the window (its looks and shell settings). */
export type CheckoutThemeStyle = {
  surface?: string;
  tiles?: string;
  density?: string;
  font_display?: string;
  motion?: string;
  haptics?: string;
  animate_values?: string;
};

/** A screen's own look, written in schema 1 and kept as it was. */
export type CheckoutScreenStyle = {
  surface?: Partial<Pick<CheckoutWindowStyle, "corners" | "edges" | "palette" | "tiles">>;
  title_font?: CheckoutTitleFont;
  density?: CheckoutDensity;
};

type SchemaOneLook = {
  surface?: Partial<Pick<CheckoutWindowStyle, "corners" | "edges" | "palette" | "tiles">>;
  typography?: { title_font?: CheckoutTitleFont };
  density?: CheckoutDensity;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  Boolean(value && typeof value === "object" && !Array.isArray(value));

/** The block a template of schema 1 has: on, with the fields that differ from the theme. */
export function specialStyleOf(layout: SchemaOneLook): CheckoutSpecialStyle {
  const look: CheckoutWindowStyle = {
    ...CORE_WINDOW_STYLE,
    ...layout.surface,
    ...(layout.typography?.title_font ? { title_font: layout.typography.title_font } : {}),
    ...(layout.density ? { density: layout.density } : {}),
  };
  const values: Omit<CheckoutSpecialStyle, "enabled"> = {};
  if (look.edges !== CORE_WINDOW_STYLE.edges) values.surface = look.edges;
  if (look.corners === "square") values.radius = 0;
  if (look.title_font !== "theme") values.title_font = look.title_font;
  if (look.tiles !== CORE_WINDOW_STYLE.tiles) values.tiles = look.tiles;
  if (look.density !== CORE_WINDOW_STYLE.density) values.density = look.density;
  if (look.palette !== "theme") values.palette = look.palette;
  return { enabled: Object.keys(values).length > 0, ...values };
}

const oneOf = <T extends string>(value: unknown, values: readonly T[]): T | undefined =>
  typeof value === "string" && (values as readonly string[]).includes(value)
    ? (value as T)
    : undefined;

/** `special_style` as a newer server may send it: unknown fields and values are left out. */
export function normalizeSpecialStyle(raw: unknown): CheckoutSpecialStyle | null {
  if (!isRecord(raw)) return null;
  const style: CheckoutSpecialStyle = { enabled: raw.enabled === true };
  const surface = oneOf(raw.surface, ["cards", "lines"] as const);
  if (surface) style.surface = surface;
  if (raw.radius === 0) style.radius = 0;
  const font = oneOf(raw.title_font, ["serif", "grotesque"] as const);
  if (font) style.title_font = font;
  const tiles = oneOf(raw.tiles, ["plain", "glass"] as const);
  if (tiles) style.tiles = tiles;
  const density = oneOf(raw.density, ["compact", "regular", "relaxed"] as const);
  if (density) style.density = density;
  const palette = oneOf(raw.palette, ["paper", "studio"] as const);
  if (palette) style.palette = palette;
  return style;
}

/** The window's look from what the theme says; `undefined` where it says nothing. */
function themeWindowStyle(theme: CheckoutThemeStyle | null): Partial<CheckoutWindowStyle> {
  if (!theme) return {};
  const out: Partial<CheckoutWindowStyle> = {};
  // Lines are lines in the window too; every other surface keeps the window's cards.
  if (theme.surface) out.edges = theme.surface === "lines" ? "lines" : "cards";
  const tiles = oneOf(theme.tiles, ["plain", "glass"] as const);
  if (tiles) out.tiles = tiles;
  const density = oneOf(theme.density, ["compact", "regular", "relaxed"] as const);
  if (density) out.density = density;
  const font = oneOf(theme.font_display, ["theme", "serif", "grotesque"] as const);
  if (font) out.title_font = font;
  return out;
}

/** The special style's own values, as the window's. */
function specialWindowStyle(special: CheckoutSpecialStyle | null): Partial<CheckoutWindowStyle> {
  if (!special?.enabled) return {};
  const out: Partial<CheckoutWindowStyle> = {};
  if (special.surface) out.edges = special.surface;
  if (special.radius === 0) out.corners = "square";
  if (special.title_font) out.title_font = special.title_font;
  if (special.tiles) out.tiles = special.tiles;
  if (special.density) out.density = special.density;
  if (special.palette) out.palette = special.palette;
  return out;
}

/**
 * Where the window takes its look from; the first that says wins: a screen's own look
 * of schema 1, the template's special style (when on), the theme, the core. The theme's
 * looks have no scheme of their own, so its light and dark say the same.
 */
export function resolveWindowStyle({
  special,
  screen = null,
  theme = null,
}: {
  special: CheckoutSpecialStyle | null;
  screen?: CheckoutScreenStyle | null;
  theme?: CheckoutThemeStyle | null;
}): CheckoutWindowStyle {
  const own: Partial<CheckoutWindowStyle> = {
    ...screen?.surface,
    ...(screen?.title_font ? { title_font: screen.title_font } : {}),
    ...(screen?.density ? { density: screen.density } : {}),
  };
  const defined = (style: Partial<CheckoutWindowStyle>) =>
    Object.fromEntries(Object.entries(style).filter(([, value]) => value !== undefined));
  return {
    ...CORE_WINDOW_STYLE,
    ...defined(themeWindowStyle(theme)),
    ...defined(specialWindowStyle(special)),
    ...defined(own),
  };
}

/**
 * How the window moves: smoothness is the theme's when it says so, otherwise the
 * template's as it was saved (the core's for it).
 */
export function resolveWindowMotion(
  template: CheckoutMotion,
  theme: CheckoutThemeStyle | null = null
): CheckoutMotion {
  return oneOf(theme?.motion, ["smooth", "subtle", "none"] as const) ?? template;
}

/** `layout` whose fields of schema 1 say what `special` does: off, nothing of its own. */
export function withSpecialStyle<
  T extends {
    surface: Pick<CheckoutWindowStyle, "corners" | "edges" | "palette" | "tiles">;
    typography: { title_font: CheckoutTitleFont };
    density: CheckoutDensity;
  },
>(layout: T, special: CheckoutSpecialStyle): T & { special_style: CheckoutSpecialStyle } {
  const on = special.enabled ? special : ({ enabled: false } as CheckoutSpecialStyle);
  return {
    ...layout,
    surface: {
      ...layout.surface,
      corners: on.radius === 0 ? "square" : CORE_WINDOW_STYLE.corners,
      edges: on.surface ?? CORE_WINDOW_STYLE.edges,
      palette: on.palette ?? CORE_WINDOW_STYLE.palette,
      tiles: on.tiles ?? CORE_WINDOW_STYLE.tiles,
    },
    typography: { ...layout.typography, title_font: on.title_font ?? CORE_WINDOW_STYLE.title_font },
    density: on.density ?? CORE_WINDOW_STYLE.density,
    special_style: special,
  };
}

/**
 * The look of a template merged from a draft over its base, as the server keeps it
 * (`_with_window_style` in checkout_layouts.py): the draft's `special_style` decides and
 * the fields of schema 1 follow it; a draft without it gets the block its fields say.
 */
export function withWindowStyle<
  T extends {
    surface: Pick<CheckoutWindowStyle, "corners" | "edges" | "palette" | "tiles">;
    typography: { title_font: CheckoutTitleFont };
    density: CheckoutDensity;
  },
>(
  merged: T,
  draft: { special_style?: CheckoutSpecialStyle }
): T & { special_style: CheckoutSpecialStyle } {
  if (draft.special_style) return withSpecialStyle(merged, draft.special_style);
  return { ...merged, special_style: specialStyleOf(merged) };
}

/** How a phone answers a touch: the theme's when it says so, otherwise the template's. */
export function resolveWindowHaptics(
  template: CheckoutHaptics,
  theme: CheckoutThemeStyle | null = null
): CheckoutHaptics {
  return oneOf(theme?.haptics, ["off", "light", "medium", "heavy"] as const) ?? template;
}

/** Whether numbers roll: the theme's when it says so, otherwise the template's. */
export function resolveWindowValueAnimation(
  template: boolean,
  theme: CheckoutThemeStyle | null = null
): boolean {
  const said = oneOf(theme?.animate_values, ["on", "off"] as const);
  return said ? said === "on" : template;
}
