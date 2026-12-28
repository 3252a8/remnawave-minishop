/**
 * The background of a theme (`style.background` of `builder.json`): a
 * colour, a pattern, a light, the stage of the purchase windows, the light of the
 * customer's tariff, rendered shapes for glass to blur (the core's own or up to three glass
 * figures of the media library) or a picture of the shop's media library for each scheme and for
 * a phone. The kind and its places are shell attributes (`data-look-background`,
 * `data-bg-place|fit|position`, registry in `looks.ts`), the numbers tokens
 * (`--bg-size|step|alpha|dim`), the pictures `background_media` of the theme entry
 * (`--bg-media-dark|light|phone` on the shell). Mirrors
 * `backend/config/theme_packages/builder_background.py`.
 */
import { themeGlass } from "../appearance/art/themeArt";
import { builtinBackgroundMedia } from "../appearance/art/themeArtLazy";
import type {
  BgDesign,
  BgFit,
  BgGrain,
  BgMotion,
  BgPlace,
  BgPosition,
  BgTint,
  LookBackground,
} from "./looks";

/** Bounds of the numbers: from, to. */
export const BACKGROUND_SIZE = [1, 6] as const;
export const BACKGROUND_STEP = [8, 48] as const;
export const BACKGROUND_ALPHA = [5, 60] as const;
export const BACKGROUND_DIM = [0, 80] as const;
/** The pace of the motion of a light or of the shapes, slow to fast. */
export const BACKGROUND_SPEED = [1, 5] as const;
/** The drawings each light has; the first is the core's own (no attribute). */
export const BACKGROUND_DESIGNS: Partial<Record<LookBackground, readonly BgDesign[]>> = {
  light: ["soft", "rays", "horizon"],
  tariff: ["soft", "duo"],
  shapes: ["spheres", "rings", "ribbons", "figures"],
};
/** The width of a tile of a picture, px. */
export const BACKGROUND_TILE = [8, 512] as const;
/** The figures of the media library, % of the core's own size. */
export const BACKGROUND_SCALE = [60, 140] as const;
/** A colour of the gradient of the shapes: `#rrggbb`. */
export const BACKGROUND_COLOR = /^#[0-9a-f]{6}$/;
/** A picture of the media library. */
const MEDIA_URL = /^\/api\/checkout-layouts\/assets\/[0-9a-f]{64}\.(png|jpg|webp|svg)$/;

export type BuilderBackgroundParams = {
  size?: number;
  step?: number;
  alpha?: number;
  place?: BgPlace;
  dim?: number;
  fit?: BgFit;
  position?: BgPosition;
  /** The width of a tile (`fit: "tile"`, `--bg-tile`). */
  tile?: number;
  /** A picture scaled pixel by pixel (`data-bg-pixels`). */
  pixelated?: boolean;
  /** How a light or the shapes move (`data-bg-motion`) and how fast (`--bg-speed`). */
  motion?: BgMotion;
  speed?: number;
  /** The drawing of a light (`data-bg-design`, `BACKGROUND_DESIGNS`). */
  design?: BgDesign;
  /** The two colours of the shapes' gradient (`--bg-from`, `--bg-to`); unset, kin of the accent. */
  color_from?: string;
  color_to?: string;
  /** The grain over the shapes (`data-bg-grain`); a switch in older drafts, `false` for none. */
  grain?: BgGrain | boolean;
  /** The figures of the media library: in those colours or in their own (`data-bg-tint`). */
  tint?: BgTint;
  /** How large they are (`--bg-scale`). */
  scale?: number;
};

export type BuilderBackgroundMedia = {
  dark?: string;
  light?: string;
  phone?: string;
  /** The glass of the drawing `figures` of the shapes, the nearest first. */
  figures?: string[];
};

export type BuilderBackground = {
  kind?: LookBackground;
  params?: BuilderBackgroundParams;
  media?: BuilderBackgroundMedia;
};

export type BackgroundFields = {
  looks: Record<string, string>;
  tokens: Record<string, string>;
  background_media?: BuilderBackgroundMedia;
};

/**
 * The demo keeps its uploads in the browser: their addresses are the files themselves
 * (`lib/webapp/mockApi/checkoutLayouts.ts`). A shop's media library never gives one;
 * the server takes only its own addresses.
 */
const DEMO_UPLOAD = /^data:image\/(png|jpeg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+$/;

export function isMediaUrl(value: unknown): value is string {
  return typeof value === "string" && (MEDIA_URL.test(value) || DEMO_UPLOAD.test(value));
}

/**
 * What lies behind the screens of a theme that chooses none: glass needs something to blur,
 * so it brings the shapes. A chosen background, the plain one too, is never changed by it.
 */
export function ownBackground(material: string | undefined): LookBackground | undefined {
  return material === "glass" || material === "crystal" ? "shapes" : undefined;
}

/** The grain a draft names, or none: the core's own. */
export function grainOf(params: BuilderBackgroundParams): BgGrain | undefined {
  if (typeof params.grain === "string") return params.grain;
  return params.grain === false ? "none" : undefined;
}

/** Looks, tokens and pictures of the theme entry, as `background_fields()` gives them. */
export function backgroundFields(
  background: BuilderBackground | undefined,
  material?: string
): BackgroundFields {
  const params = background?.params || {};
  const looks: Record<string, string> = {};
  const kind = background?.kind ?? ownBackground(material);
  if (kind) looks.background = kind;
  for (const name of ["place", "fit", "position", "motion", "design", "tint"] as const)
    if (params[name]) looks[`bg_${name}`] = params[name];
  const grain = grainOf(params);
  if (grain) looks.bg_grain = grain;
  if (params.pixelated) looks.bg_pixels = "crisp";
  const tokens: Record<string, string> = {};
  for (const [name, color] of [
    ["from", params.color_from],
    ["to", params.color_to],
  ] as const)
    if (color && BACKGROUND_COLOR.test(color)) tokens[`--bg-${name}`] = color;
  for (const [name, unit] of [
    ["size", "px"],
    ["step", "px"],
    ["alpha", "%"],
    ["dim", "%"],
    ["tile", "px"],
    ["speed", ""],
    ["scale", ""],
  ] as const)
    if (typeof params[name] === "number") tokens[`--bg-${name}`] = `${params[name]}${unit}`;
  const out: BackgroundFields = { looks, tokens };
  const { figures, ...pictures } = background?.media || {};
  const media: BuilderBackgroundMedia = Object.fromEntries(
    Object.entries(pictures).filter(([, value]) => Boolean(value))
  );
  const glass = themeGlass(figures);
  if (glass.length) media.figures = glass;
  if (Object.keys(media).length) out.background_media = media;
  return out;
}

/** The glass figures behind the screens of a theme entry, the nearest first; [] for none. */
export function backgroundFigures(entry: unknown): string[] {
  const { looks, background_media } = (entry ?? {}) as {
    looks?: Record<string, unknown> | null;
    background_media?: Record<string, unknown> | null;
  };
  return looks?.background === "shapes" && looks.bg_design === "figures"
    ? themeGlass(background_media?.figures)
    : [];
}

/** The shell's variables of the pictures of a theme entry (`--bg-media-*`). */
export function backgroundMediaStyle(entry: unknown): string {
  const media =
    entry && typeof entry === "object"
      ? (entry as { background_media?: Record<string, unknown> }).background_media
      : undefined;
  if (!media || typeof media !== "object") return "";
  return (["dark", "light", "phone"] as const)
    .map((name) =>
      isMediaUrl(media[name])
        ? `--bg-media-${name}:url("${media[name] as string}")`
        : builtinBackgroundMedia(entry, media, name)
    )
    .filter(Boolean)
    .join(";");
}
