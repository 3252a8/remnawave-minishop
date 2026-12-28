/**
 * The glass objects of the built-in pictures: figures of tariffs and the objects
 * of whole screens. Each is a still file with a clear background, a large one for a place
 * the still is too small for, a small one for rows of figures and a clip of its motion (`public/checkout-art/glass`, drawn by
 * `scripts/checkout-glass`).
 */
import catalog from "./glass.generated.json";
import {
  CHECKOUT_FIGURES,
  CHECKOUT_OBJECTS,
  type CheckoutFigureName,
  type CheckoutObjectName,
} from "$lib/checkout/layout.js";

export type GlassName = CheckoutFigureName | CheckoutObjectName;
type Tone = "light" | "dark";

/**
 * `sway`: slowly to the sides; `spin`: once round its axis; `fill`: to the sides too,
 * and follows a share; `arrive`: comes once and stays.
 */
export type GlassMotion = "sway" | "spin" | "fill" | "arrive";

/** The camera of `scripts/checkout-glass` and the turn of the object before it, in radians. */
export type GlassCamera = {
  tilt: number;
  yaw: number;
  /** How far it turns from the first frame of the clip to the last. */
  turn: number;
  zoom: number;
};

type Entry = {
  motion: GlassMotion;
  /** Left, top and side of the square the object takes, in shares of its picture. */
  square: readonly number[];
  /** fill: the camera it was drawn with, to know where its filling lies. */
  camera?: GlassCamera;
  /** The light it is shown in, and a colour for words in a light window. */
  accent: Record<Tone, string>;
  version: string;
  /** The version of the large stills, drawn apart from the rest. */
  large: string;
};

const OBJECTS = catalog as unknown as Record<GlassName, Entry>;

const BASE = "/checkout-art/glass";
/** The places of a clip its still pictures are kept of, in hundredths; the first has no number. */
const STATES: Record<GlassMotion, readonly number[]> = {
  sway: [50],
  spin: [0],
  fill: [64, 0, 75, 87, 100],
  arrive: [100, 0],
};
/** Objects drawn for a language or a currency; the first file is for all the others. */
const VARIANTS: Partial<Record<GlassName, Record<string, string>>> = {
  phones: { "": "en", ru: "ru", be: "ru", kk: "ru", ky: "ru" },
  coin: { "": "other", rub: "rub", usd: "usd", eur: "eur" },
};

export type GlassLook = { tone: Tone; lang?: string; currency?: string };

export type GlassView = Omit<Entry, "large"> & {
  name: GlassName;
  /** The place of the clip that says the most when nothing moves. */
  rest: number;
  /** The still picture nearest to a place of the clip, 0 to 1. */
  still: (place: number) => string;
  /** The still to show when nothing moves, twice as wide. */
  large: string;
  clip: string;
  small: string;
};

const NAMES: ReadonlySet<string> = new Set([...CHECKOUT_FIGURES, ...CHECKOUT_OBJECTS]);

export function isGlassName(name: string): name is GlassName {
  return NAMES.has(name);
}

export function glassView(
  name: GlassName,
  { tone, lang = "", currency = "" }: GlassLook
): GlassView {
  const entry = OBJECTS[name];
  const variants = VARIANTS[name];
  const asked = name === "coin" ? currency : lang.split(/[-_]/)[0];
  const variant = variants && (variants[asked.toLowerCase()] ?? variants[""]);
  const base = variant ? `${name}-${variant}` : name;
  const states = STATES[entry.motion];
  const fileUrl = (file: string) => `${BASE}/${file}?v=${entry.version}`;
  return {
    ...entry,
    name,
    rest: states[0] / 100,
    still(place) {
      const nearest = states.reduce((best, state) =>
        Math.abs(state - place * 100) < Math.abs(best - place * 100) ? state : best
      );
      return fileUrl(`${base}-${tone}${nearest === states[0] ? "" : `-${nearest}`}.webp`);
    },
    large: `${BASE}/${base}-${tone}-large.webp?v=${entry.large}`,
    clip: fileUrl(`${base}-${tone}.mp4`),
    small: fileUrl(`${base}-small.webp`),
  };
}

/** The side of a still in points; an object drawn over more of them looks soft. */
const STILL_POINTS = 720;

/** The still for a place of so many points: the large one only where the usual is stretched. */
export function glassStill(view: GlassView, points = 0): string {
  return points > STILL_POINTS ? view.large : view.still(view.rest);
}

/** The colour an object is told by: its light, or the same deep enough for a light window. */
export function glassAccent(name: GlassName, tone: Tone): string {
  return OBJECTS[name].accent[tone];
}

/** Objects of a screen stand for what it sells: places for devices say nothing about gigabytes. */
export function glassAbout(name: GlassName, about: "devices" | "traffic" | ""): GlassName {
  return name === "phones" && about === "traffic" ? "arrows" : name;
}

type Hue = { angle: number; colour: number };

function hueOf(hex: string): Hue | null {
  const match = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex);
  if (!match) return null;
  const [r, g, b] = match.slice(1).map((part) => parseInt(part, 16) / 255);
  const most = Math.max(r, g, b);
  const range = most - Math.min(r, g, b);
  if (!range) return { angle: 0, colour: 0 };
  const sector =
    most === r ? (g - b) / range : most === g ? 2 + (b - r) / range : 4 + (r - g) / range;
  return { angle: sector * 60, colour: range / most };
}

/** Greys have no hue to turn to, and a small turn only dulls the glass. */
const LEAST = { colour: 0.2, angle: 12 };

/**
 * A style that brings an object to the colour of its tariff: the hues of its glass
 * turn together, so light and shadow stay as they were drawn. Empty when the object
 * is of that colour already.
 */
export function glassTint(name: GlassName, accent: string): string {
  const own = hueOf(OBJECTS[name].accent.dark);
  const asked = hueOf(accent);
  if (!own || !asked || asked.colour < LEAST.colour) return "";
  const turn = Math.round(((asked.angle - own.angle + 540) % 360) - 180);
  return Math.abs(turn) < LEAST.angle ? "" : `hue-rotate(${turn}deg)`;
}

/** The figures as an owner looks for them; every figure is in exactly one group. */
export const GLASS_GROUPS = {
  protection: [
    "shield",
    "lock",
    "key",
    "eye",
    "mask",
    "tunnel",
    "globe",
    "pin",
    "plane",
    "infinity",
    "power",
    "check",
  ],
  network: [
    "signal1",
    "signal2",
    "signal3",
    "signal",
    "bars1",
    "bars2",
    "bars3",
    "bars4",
    "bars",
    "cloud",
    "server",
    "nodes",
    "chip",
    "arrows",
    "router",
    "hex",
    "atom",
    "planet",
  ],
  plan: [
    "crystal",
    "bolt",
    "spark",
    "crown",
    "rocket",
    "star",
    "flame",
    "hourglass",
    "people",
    "gamepad",
    "play",
    "music",
    "heart",
    "home",
    "cup",
    "leaf",
    "cube",
    "prism",
  ],
} as const satisfies Record<string, readonly CheckoutFigureName[]>;
