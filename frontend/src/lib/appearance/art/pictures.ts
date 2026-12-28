/**
 * The built-in checkout pictures. They are files of the Mini App
 * (`public/checkout-art`, drawn by `scripts/checkout-art`), and a template keeps
 * one by name, `builtin:wave`: the same template works in any shop, and a name
 * this version does not know is simply no picture.
 */
import catalog from "./pictures.generated.json";
import { glassAccent, glassView, isGlassName, type GlassName } from "./glass.js";
import {
  CHECKOUT_FIGURES,
  CHECKOUT_PICTURES,
  type CheckoutPictureName,
} from "$lib/checkout/layout.js";

const PREFIX = "builtin:";

export type CheckoutTone = "light" | "dark";

export type CheckoutPictureLine = { d: string; alpha?: number };

export type CheckoutPictureView = {
  name: CheckoutPictureName;
  url: string;
  /** A copy a few pixels wide: it shows the colours while the picture loads. */
  tiny: string;
  /** Thin lines over the picture, in the units of its size. */
  lines: CheckoutPictureLine[];
  /** A colour readable as text on the paper of its tone. */
  accent: string;
  /** The light at the top edge of a dark picture; empty when there is none. */
  edge: string;
};

type CatalogTone = { accent: string; version: string; tiny: string; edge?: string };
type CatalogEntry = { dot: string; lines: CheckoutPictureLine[] } & Record<
  CheckoutTone,
  CatalogTone
>;

const ENTRIES = catalog.pictures as Record<CheckoutPictureName, CatalogEntry>;

export const CHECKOUT_PICTURE_SIZE = { width: catalog.width, height: catalog.height };
export const CHECKOUT_GRAIN_URL = `/checkout-art/grain.webp?v=${catalog.grain}`;

const nameIn = (value: string | null | undefined) =>
  value?.startsWith(PREFIX) ? value.slice(PREFIX.length) : "";

/** The flat picture in `builtin:<name>`, or null for anything else. */
export function builtinPictureName(value: string | null | undefined): CheckoutPictureName | null {
  const name = nameIn(value) as CheckoutPictureName;
  return CHECKOUT_PICTURES.includes(name) ? name : null;
}

/** The glass object in `builtin:<name>`, or null for anything else. */
export function builtinGlassName(value: string | null | undefined): GlassName | null {
  const name = nameIn(value);
  return isGlassName(name) ? name : null;
}

export function isBuiltinPicture(value: string | null | undefined): boolean {
  return Boolean(builtinPictureName(value) || builtinGlassName(value));
}

export function builtinPicture(name: CheckoutPictureName | GlassName): string {
  return `${PREFIX}${name}`;
}

/** A set with these first: from a quiet picture for the first tariff to a rich one. */
function startingWith<T extends string>(all: readonly T[], first: readonly T[]): readonly T[] {
  return [...first, ...all.filter((name) => !first.includes(name))];
}
const AUTOMATIC = {
  flat: startingWith(CHECKOUT_PICTURES, ["horizon", "sphere", "wave", "ribbon"]),
  glass: startingWith(CHECKOUT_FIGURES, ["spark", "signal1", "crystal", "cube"]),
};

/**
 * The picture of a tariff without its own, by its place in the catalog: one of the
 * flat ones, or a glass figure where the window is a stage. The demo has no others,
 * so a template looks there as it will in a shop that set nothing.
 */
export function automaticPicture(index: number, stage = false): string {
  const names = stage ? AUTOMATIC.glass : AUTOMATIC.flat;
  return builtinPicture(names[((index % names.length) + names.length) % names.length]);
}

export function pictureView(
  value: string | null | undefined,
  tone: CheckoutTone
): CheckoutPictureView | null {
  const name = builtinPictureName(value);
  if (!name) return null;
  const entry = ENTRIES[name];
  const { accent, version, tiny, edge = "" } = entry[tone];
  return {
    name,
    url: `/checkout-art/${name}-${tone}.webp?v=${version}`,
    tiny,
    lines: entry.lines,
    accent,
    edge,
  };
}

/** A colour of the picture readable as text in a window of its tone; empty for an uploaded one. */
export function pictureAccent(value: string | null | undefined, tone: CheckoutTone): string {
  const glass = builtinGlassName(value);
  return glass ? glassAccent(glass, tone) : pictureView(value, tone)?.accent || "";
}

/** The colour a picture is told by in a row of dots. */
export function pictureDot(value: string | null | undefined): string {
  const glass = builtinGlassName(value);
  if (glass) return glassAccent(glass, "dark");
  const name = builtinPictureName(value);
  return name ? ENTRIES[name].dot : "";
}

/** What an `<img>` or a preload can ask for: a picture of the set becomes its file. */
export function pictureUrl(value: string, tone: CheckoutTone): string {
  const glass = builtinGlassName(value);
  if (glass) {
    const view = glassView(glass, { tone });
    return view.still(view.rest);
  }
  return pictureView(value, tone)?.url || value;
}
