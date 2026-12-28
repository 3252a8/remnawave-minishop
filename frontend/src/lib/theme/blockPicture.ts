/**
 * The picture of a block of a screen (`picture` of a block in `builder.json`, `picture` of
 * `layout.<screen>` in the theme entry): a glass figure or a picture of the media library
 * on the block's card, under its content. Off without the field; the
 * unset values are those of its kind: a figure stands whole, a flat picture is a band that
 * fades towards the words. `webapp/blockPictureView.ts` finds the place and draws it, a
 * chunk of its own that only a theme with a picture loads (`ScreenComposition.svelte`).
 * Mirrors `backend/config/theme_packages/builder_composition.py` (`BlockPicture`).
 */
import { isThemeBuiltin, isThemeFigure } from "../appearance/art/themeArt";
import { isMediaUrl } from "./background";

export const PICTURE_SIDES = ["right", "left"] as const;
export type PictureSide = (typeof PICTURE_SIDES)[number];
export type BlockPicture = {
  source: string;
  side?: PictureSide;
  size?: number;
  strength?: number;
};

/** Pixels: the side of a figure's square, the width of a flat picture's band. */
export const PICTURE_SIZE = { min: 48, max: 320, step: 16 } as const;
/** Per cent. */
export const PICTURE_STRENGTH = { min: 10, max: 100, step: 10 } as const;

const DEFAULTS = {
  figure: { side: "right", size: 128, strength: 100 },
  flat: { side: "right", size: 272, strength: 70 },
} as const;
export type PictureKind = keyof typeof DEFAULTS;

export const pictureKind = (source: string): PictureKind =>
  isThemeFigure(source) ? "figure" : "flat";

/** A picture with every value: its own over those of its kind. */
export function drawnPicture(picture: BlockPicture): Required<BlockPicture> & {
  kind: PictureKind;
} {
  const kind = pictureKind(picture.source);
  const core = DEFAULTS[kind];
  return {
    source: picture.source,
    side: picture.side ?? core.side,
    size: picture.size ?? core.size,
    strength: picture.strength ?? core.strength,
    kind,
  };
}

const within = (value: unknown, bounds: { min: number; max: number }) =>
  typeof value === "number" &&
  Number.isInteger(value) &&
  value >= bounds.min &&
  value <= bounds.max;

/** A picture read leniently: without a source it may name there is none. */
export function readPicture(value: unknown): BlockPicture | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const raw = value as Record<string, unknown>;
  if (!isThemeBuiltin(raw.source) && !isMediaUrl(raw.source)) return null;
  const out: BlockPicture = { source: raw.source };
  if ((PICTURE_SIDES as readonly unknown[]).includes(raw.side)) out.side = raw.side as PictureSide;
  if (within(raw.size, PICTURE_SIZE)) out.size = raw.size as number;
  if (within(raw.strength, PICTURE_STRENGTH)) out.strength = raw.strength as number;
  return out;
}
