/**
 * What the server's schema does with a checkout template before its own rules
 * (`backend/bot/services/checkout_layout_schema.py`): the same fields in the same
 * order, the same limits, the same path of the first wrong one. A value it accepts
 * comes back the way the server keeps it: without empty fields, trimmed, with real
 * booleans.
 */
import {
  CHECKOUT_ALIGNS,
  CHECKOUT_BACKDROPS,
  CHECKOUT_BLOCK_VIEWS,
  CHECKOUT_CORNERS,
  CHECKOUT_CURRENT_TARIFFS,
  CHECKOUT_DENSITIES,
  CHECKOUT_DESKTOP_WINDOWS,
  CHECKOUT_EDGES,
  CHECKOUT_FLOWS,
  CHECKOUT_HAPTICS,
  CHECKOUT_LEADS,
  CHECKOUT_LAYOUT_SCHEMA_VERSION,
  CHECKOUT_MOTIONS,
  CHECKOUT_PALETTES,
  CHECKOUT_PRESELECTS,
  CHECKOUT_SCENARIOS,
  CHECKOUT_TEXT_SIZES,
  CHECKOUT_OBJECT_MOTIONS,
  CHECKOUT_SWITCHERS,
  CHECKOUT_TILES,
  CHECKOUT_TITLE_FONTS,
  CHECKOUT_WINDOWS,
  TARIFF_CARD_FACTS,
  type CheckoutBlock,
  type CheckoutBlockType,
  type CheckoutLayout,
  type CheckoutSurface,
  type CheckoutTypography,
} from "$lib/checkout/layout";
import { isBuiltinPicture } from "$lib/appearance/art/pictures";
import { withWindowStyle } from "$lib/checkout/specialStyle";

/** A template as written: what it leaves out comes from its base. */
export type CheckoutLayoutDraft = Partial<
  Omit<CheckoutLayout, "window" | "surface" | "typography">
> & {
  window?: Partial<CheckoutLayout["window"]>;
  surface?: Partial<CheckoutSurface>;
  typography?: Partial<CheckoutTypography>;
};

type Place = readonly string[];
type Read = (value: unknown, place: Place) => unknown;
type Fields = Record<string, Read>;

/** A value the schema refuses, with its place in the request body. */
export class DraftError extends Error {
  constructor(
    readonly place: Place,
    message: string
  ) {
    super(message);
  }
}

// The server cuts a path at the first part that is not a plain name, and at its
// validator's own tags.
const PATH_PART = /^[A-Za-z0-9_-]+$/;
const TAGS = new Set(["int", "str", "bool", "float", "dict", "list", "none"]);

export function draftErrorPath(error: DraftError): string {
  const end = error.place.findIndex((part) => !PATH_PART.test(part) || TAGS.has(part));
  return (end < 0 ? error.place : error.place.slice(0, end)).join(".");
}

function isObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

const oneOf =
  (allowed: readonly unknown[]): Read =>
  (value, place) => {
    if (!allowed.includes(value)) throw new DraftError(place, "unknown value");
    return value;
  };

// The server reads booleans leniently; an editor never writes anything but real ones.
const TRUE = new Set<unknown>([true, 1, "1", "on", "t", "true", "y", "yes"]);
const FALSE = new Set<unknown>([false, 0, "0", "off", "f", "false", "n", "no"]);
const flag: Read = (value, place) => {
  const word = typeof value === "string" ? value.toLowerCase() : value;
  if (!TRUE.has(word) && !FALSE.has(word)) throw new DraftError(place, "not a boolean");
  return TRUE.has(word);
};

type TextRules = { min?: number; max?: number; pattern?: RegExp; lower?: boolean; keep?: boolean };
const text =
  ({ min = 0, max = Infinity, pattern, lower = false, keep = false }: TextRules = {}): Read =>
  (value, place) => {
    if (typeof value !== "string") throw new DraftError(place, "not a string");
    const trimmed = keep ? value : value.trim();
    const clean = lower ? trimmed.toLowerCase() : trimmed;
    const length = Array.from(clean).length;
    if (length < min || length > max) throw new DraftError(place, "wrong length");
    if (pattern && !pattern.test(clean)) throw new DraftError(place, "wrong format");
    return clean;
  };

const list =
  (item: Read, { min = 0, max }: { min?: number; max: number }): Read =>
  (value, place) => {
    if (!Array.isArray(value)) throw new DraftError(place, "not a list");
    if (value.length > max) throw new DraftError(place, "too many items");
    const out = value.map((entry, index) => item(entry, [...place, String(index)]));
    if (out.length < min) throw new DraftError(place, "too few items");
    return out;
  };

const dictionary =
  (key: Read, item: Read, max = Infinity): Read =>
  (value, place) => {
    if (!isObject(value)) throw new DraftError(place, "not an object");
    const entries = Object.entries(value).map(([name, entry]) => {
      key(name, [...place, name]);
      return [name, item(entry, [...place, name])];
    });
    if (entries.length > max) throw new DraftError(place, "too many items");
    return Object.fromEntries(entries);
  };

/** Known fields in the server's order, then the ones it does not know; null is "not set". */
const record =
  (fields: Fields, required: readonly string[] = []): Read =>
  (value, place) => {
    if (!isObject(value)) throw new DraftError(place, "not an object");
    const out: Record<string, unknown> = {};
    for (const [name, read] of Object.entries(fields)) {
      const entry = value[name];
      if (entry === undefined || (entry === null && !required.includes(name))) {
        if (required.includes(name)) throw new DraftError([...place, name], "field is required");
        continue;
      }
      const kept = read(entry, [...place, name]);
      if (kept !== undefined) out[name] = kept;
    }
    const unknown = Object.keys(value).find((name) => !Object.hasOwn(fields, name));
    if (unknown !== undefined) throw new DraftError([...place, unknown], "unknown field");
    return out;
  };

const LAYOUT_KEY = text({ pattern: /^[a-z0-9][a-z0-9_-]{0,39}$/, keep: true });
const LANGUAGE = text({ pattern: /^[a-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})?$/, keep: true });
const TARIFF_KEY = text({ pattern: /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/, keep: true });
const MAX_BLOCKS = 30;
const localized = (max: number) => dictionary(LANGUAGE, text({ max }), 24);

const badge: Read = (value, place) => {
  const months = Number.isInteger(value) && Number(value) >= 1 && Number(value) <= 120;
  if (value !== "auto" && value !== "none" && !months) throw new DraftError(place, "unknown badge");
  return value;
};

const BLOCK_FIELDS: Fields = {
  type: oneOf(Object.keys(CHECKOUT_BLOCK_VIEWS)),
  view: text({ keep: true }),
  text: localized(500),
  label: localized(40),
  badge,
  per_month: flag,
  show: list(oneOf(TARIFF_CARD_FACTS), { max: TARIFF_CARD_FACTS.length }),
  image_overflow: flag,
  figures: flag,
  current: oneOf(CHECKOUT_CURRENT_TARIFFS),
  ribbon: flag,
  switcher: oneOf(CHECKOUT_SWITCHERS),
  scale: flag,
  expanded: flag,
  result: flag,
};

const readBlock = record(BLOCK_FIELDS, ["type"]);
const block: Read = (value, place) => {
  const read = readBlock(value, place) as CheckoutBlock;
  // The server checks these two about the block as a whole: the path stops at its index.
  const views: readonly string[] = CHECKOUT_BLOCK_VIEWS[read.type as CheckoutBlockType];
  if (read.view !== undefined && !views.includes(read.view))
    throw new DraftError(place, `unknown view ${read.view} for block ${read.type}`);
  if (read.show && new Set(read.show).size !== read.show.length)
    throw new DraftError(place, "tariff card facts must be unique");
  return read;
};
const blocks = list(block, { min: 1, max: MAX_BLOCKS });

// The demo has no picture storage: an upload is kept in the template itself.
const PICTURE =
  /^(?:\/api\/checkout-layouts\/assets\/[0-9a-f]{64}\.(?:png|jpg|webp|svg)|data:image\/.+)$/;
/** An address or a picture of the set; a name this version does not know is no picture. */
const picture =
  (...words: string[]): Read =>
  (value, place) => {
    if (typeof value === "string" && value.startsWith("builtin:")) {
      return isBuiltinPicture(value) ? value : undefined;
    }
    return words.includes(String(value))
      ? value
      : text({ pattern: PICTURE, keep: true })(value, place);
  };

const WINDOW_FIELDS: Fields = {
  phone: oneOf(CHECKOUT_WINDOWS),
  desktop: oneOf(CHECKOUT_DESKTOP_WINDOWS),
};
const TYPOGRAPHY_FIELDS: Fields = {
  title: oneOf(CHECKOUT_TEXT_SIZES),
  price: oneOf(CHECKOUT_TEXT_SIZES),
  card_align: oneOf(CHECKOUT_ALIGNS),
  title_font: oneOf(CHECKOUT_TITLE_FONTS),
};
const SURFACE_FIELDS: Fields = {
  corners: oneOf(CHECKOUT_CORNERS),
  edges: oneOf(CHECKOUT_EDGES),
  palette: oneOf(CHECKOUT_PALETTES),
  lead: oneOf(CHECKOUT_LEADS),
  tiles: oneOf(CHECKOUT_TILES),
  // A motion of a later version is none, as a picture is.
  object_motion: (value) =>
    CHECKOUT_OBJECT_MOTIONS.find((motion) => motion === value) ?? CHECKOUT_OBJECT_MOTIONS[0],
};
/** The settings of the template that one screen can have of its own, in the server's order. */
const LOOK_FIELDS: Fields = {
  window: record(WINDOW_FIELDS),
  backdrop: oneOf(CHECKOUT_BACKDROPS),
  picture: picture("tariff"),
  surface: record(SURFACE_FIELDS),
  flow: oneOf(CHECKOUT_FLOWS),
  skip_single_choice: flag,
  preselect: oneOf(CHECKOUT_PRESELECTS),
  motion: oneOf(CHECKOUT_MOTIONS),
  animate_values: flag,
  density: oneOf(CHECKOUT_DENSITIES),
  haptics: oneOf(CHECKOUT_HAPTICS),
  typography: record(TYPOGRAPHY_FIELDS),
};
const SCREEN_FIELDS: Fields = {
  blocks,
  hide: list(BLOCK_FIELDS.type, { max: Object.keys(CHECKOUT_BLOCK_VIEWS).length }),
  ...LOOK_FIELDS,
};
const TARIFF_FIELDS: Fields = {
  image: picture(),
  accent: text({ pattern: /^#[0-9a-f]{6}$/, lower: true, keep: true }),
  label: localized(40),
  corner: text({ min: 1, max: 2 }),
};
/** The window's own look over the theme's (`checkout_special_style.py`). */
const SPECIAL_STYLE_FIELDS: Fields = {
  enabled: flag,
  surface: oneOf(["cards", "lines"]),
  radius: oneOf([0]),
  title_font: oneOf(["serif", "grotesque"]),
  tiles: oneOf(CHECKOUT_TILES),
  density: oneOf(CHECKOUT_DENSITIES),
  palette: oneOf(["paper", "studio"]),
};
const DRAFT_FIELDS: Fields = {
  schema_version: oneOf([1, CHECKOUT_LAYOUT_SCHEMA_VERSION]),
  key: LAYOUT_KEY,
  name: localized(60),
  based_on: LAYOUT_KEY,
  ...LOOK_FIELDS,
  tariffs: dictionary(TARIFF_KEY, record(TARIFF_FIELDS), 60),
  blocks,
  scenarios: dictionary(oneOf(CHECKOUT_SCENARIOS), record(SCREEN_FIELDS)),
  special_style: record(SPECIAL_STYLE_FIELDS),
};

/** The field names by the server's model, for the test that compares them with its contract. */
export const DRAFT_MODELS: Record<string, readonly string[]> = {
  CheckoutBlock: Object.keys(BLOCK_FIELDS),
  CheckoutWindowOverride: Object.keys(WINDOW_FIELDS),
  CheckoutSurfaceOverride: Object.keys(SURFACE_FIELDS),
  CheckoutTypographyOverride: Object.keys(TYPOGRAPHY_FIELDS),
  CheckoutScenarioOverride: Object.keys(SCREEN_FIELDS),
  CheckoutTariffAppearance: Object.keys(TARIFF_FIELDS),
  CheckoutLayoutDraft: Object.keys(DRAFT_FIELDS),
  CheckoutSpecialStyle: Object.keys(SPECIAL_STYLE_FIELDS),
};

/** Reads the `layout` of a request body; throws `DraftError` at the first field refused. */
export function readCheckoutDraft(body: Record<string, unknown>): CheckoutLayoutDraft {
  return (
    record({ layout: record(DRAFT_FIELDS) }, ["layout"])({ layout: body.layout }, []) as {
      layout: CheckoutLayoutDraft;
    }
  ).layout;
}

/** Fields a full template writes down. One without `backdrop` was saved before it existed. */
export const WHOLE_LAYOUT_FIELDS = [
  "window",
  "flow",
  "skip_single_choice",
  "preselect",
  "motion",
  "density",
  "typography",
  "tariffs",
  "blocks",
  "scenarios",
] as const;

/**
 * A draft over its base: objects merge by field, lists and screens replace. A whole
 * template without a backdrop had no light, whatever its base has now.
 */
export function mergeCheckoutDraft(
  base: CheckoutLayout,
  draft: CheckoutLayoutDraft
): CheckoutLayout {
  const whole = WHOLE_LAYOUT_FIELDS.every((field) => draft[field] !== undefined);
  const merged = {
    ...base,
    ...draft,
    backdrop: draft.backdrop ?? (whole ? "none" : base.backdrop || "none"),
    window: { ...base.window, ...draft.window },
    surface: { ...base.surface, ...draft.surface },
    typography: { ...base.typography, ...draft.typography },
    schema_version: CHECKOUT_LAYOUT_SCHEMA_VERSION,
  };
  return withWindowStyle(merged, draft);
}
