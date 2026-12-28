/**
 * The hero of the home screen (`screens.cabinet.home.hero` of `builder.json`): the
 * glass figure of the customer's tariff, its picture, or an own picture of the media
 * library, with a frame for the customer's state. Mirrors
 * `backend/config/theme_packages/builder_hero.py`.
 */
import { isThemeBuiltin } from "$lib/appearance/art/themeArt";
import { isMediaUrl } from "./background";

/** A picture of the media library or a built-in one (`themeArt.ts`). */
const isThemePicture = (value: unknown): value is string =>
  isMediaUrl(value) || isThemeBuiltin(value);

export const HERO_VIEWS = ["glass", "picture", "own"] as const;
export const HERO_SIZES = ["s", "m", "l"] as const;
/** The states an own picture may have a frame for: of the subscription, then of the traffic. */
export const HERO_STATES = ["active", "expiring", "inactive", "trial", "none", "depleted"] as const;
export type HeroView = (typeof HERO_VIEWS)[number];
export type HeroSize = (typeof HERO_SIZES)[number];
export type HeroState = (typeof HERO_STATES)[number];

export type BuilderHeroFrames = Partial<Record<HeroState, string>>;
export type BuilderHero = {
  view?: HeroView;
  size?: HeroSize;
  /** The own picture (view «own»). */
  picture?: string;
  frames?: BuilderHeroFrames;
  /** The own pictures scaled pixel by pixel. */
  pixelated?: boolean;
};

/** The hero of a theme entry (`layout.home.hero`), read leniently; null without one. */
export type ThemeHero = {
  view: HeroView;
  size: HeroSize | "";
  picture: string;
  frames: BuilderHeroFrames;
  pixelated: boolean;
};

/** `layout.home.hero` the settings give, as `hero_layout()`. */
export function heroLayout(hero: BuilderHero | undefined): Record<string, unknown> | undefined {
  if (!hero?.view) return undefined;
  const out: Record<string, unknown> = { view: hero.view };
  if (hero.size) out.size = hero.size;
  if (hero.view === "own") {
    if (hero.picture) out.picture = hero.picture;
    const frames = Object.fromEntries(
      Object.entries(hero.frames || {}).filter(([, value]) => Boolean(value))
    );
    if (Object.keys(frames).length) out.frames = frames;
    if (hero.pixelated) out.pixelated = true;
  }
  return out;
}

export function themeHero(value: unknown): ThemeHero | null {
  if (!value || typeof value !== "object") return null;
  const raw = value as Record<string, unknown>;
  if (!(HERO_VIEWS as readonly unknown[]).includes(raw.view)) return null;
  const frames: BuilderHeroFrames = {};
  const rawFrames = raw.frames && typeof raw.frames === "object" ? raw.frames : {};
  for (const state of HERO_STATES) {
    const picture = (rawFrames as Record<string, unknown>)[state];
    if (isThemePicture(picture)) frames[state] = picture;
  }
  return {
    view: raw.view as HeroView,
    size: (HERO_SIZES as readonly unknown[]).includes(raw.size) ? (raw.size as HeroSize) : "",
    picture: isThemePicture(raw.picture) ? raw.picture : "",
    frames,
    pixelated: raw.pixelated === true,
  };
}

/**
 * The home view whose sheet draws a hero's parts: the glass figure stands on the
 * stage, the picture is the poster's. An own picture takes the poster's too: the
 * hero's own rules are in every view's sheet, none in the start bundle.
 */
export const HERO_VIEW_SHEETS = { glass: "stage", picture: "poster", own: "poster" } as const;

/** The home view a theme entry's hero needs the sheet of, or "" (`layout.home.hero`). */
export function heroSheetView(entry: unknown): "stage" | "poster" | "" {
  const layout = entry && typeof entry === "object" ? (entry as { layout?: unknown }).layout : null;
  const home = layout && typeof layout === "object" ? (layout as { home?: unknown }).home : null;
  const hero = themeHero(
    home && typeof home === "object" ? (home as { hero?: unknown }).hero : null
  );
  return hero ? HERO_VIEW_SHEETS[hero.view] : "";
}
