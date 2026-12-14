/**
 * The glass objects of the checkout windows: what each is made of, how it is
 * turned to the customer and how it moves. Nothing here is drawn by hand:
 * `scene/` traces rays through these shapes.
 *
 * `solid` names a function of `scene/shapes.glsl`; every other figure is a flat
 * drawing on a 100 x 100 sheet that gets a thickness (`fill` and `line` are SVG
 * paths, `width` is the width of the line).
 */

const TURN = [0.25, -0.5, -0.2];
/** For glass of many thin edges, which fall apart in a clip of the usual quality. */
const FINE = { quality: 29 };

const GREEN = [0.2, 0.85, 0.6];
const GOLD = [1, 0.72, 0.2];
const CYAN = [0.2, 0.8, 0.95];
const VIOLET = [0.6, 0.35, 1];
const RED = [1, 0.3, 0.35];
const BLUE = [0.25, 0.6, 1];
const INDIGO = [0.45, 0.5, 1];
const PINK = [1, 0.4, 0.75];

const BARS = ["M4 66H23V96H4Z", "M29 46H48V96H29Z", "M54 26H73V96H54Z", "M79 4H98V96H79Z"];
const DOT = "M50 70A12 12 0 1 1 49.9 70Z";
const WAVES = ["M28 58A31 31 0 0 1 72 58", "M12 39A54 54 0 0 1 88 39"];

const bars = (level) => ({
  fill: BARS.join(""),
  filled: { fill: BARS.slice(0, level).join("") },
  tint: [0.16, 0.8, 0.95],
});
const signal = (level) => ({
  fill: DOT,
  line: WAVES.join(""),
  width: 16,
  filled: { fill: DOT, line: WAVES.slice(0, level - 1).join(""), width: 16 },
  tint: [0.2, 0.6, 1],
  bevel: 0.07,
  scale: 1.42,
});

/** The figures of tariffs, in the groups of the editor. */
export const FIGURES = {
  shield: {
    fill: "M50 3L90 18V48C90 73 71 90 50 98C29 90 10 73 10 48V18ZM24 50L34 40L45 51L67 29L77 39L45 71Z",
    tint: GREEN,
  },
  lock: {
    fill: "M20 46H80A6 6 0 0 1 86 52V90A6 6 0 0 1 80 96H20A6 6 0 0 1 14 90V52A6 6 0 0 1 20 46ZM50 58A9 9 0 0 0 44 74V84H56V74A9 9 0 0 0 50 58Z",
    line: "M30 46V29A20 20 0 0 1 70 29V46",
    width: 12,
    tint: GREEN,
  },
  key: {
    fill: "M28 26A24 24 0 1 0 51 57H58V68H69V57H77V70H89V57H97V43H51A24 24 0 0 0 28 26ZM26 41A9 9 0 1 1 25.9 41Z",
    tint: GOLD,
    scale: 1.6,
  },
  eye: {
    fill: "M2 50C20 22 36 14 50 14C64 14 80 22 98 50C80 78 64 86 50 86C36 86 20 78 2 50ZM50 26A24 24 0 1 0 50.1 26ZM50 38A12 12 0 1 0 50.1 38Z",
    tint: CYAN,
    scale: 1.5,
  },
  mask: {
    fill: "M4 30C24 22 38 26 50 34C62 26 76 22 96 30C100 58 84 78 68 76C58 75 54 66 50 66C46 66 42 75 32 76C16 78 0 58 4 30ZM17 47C24 38 39 40 43 51C34 59 22 57 17 47ZM83 47C76 38 61 40 57 51C66 59 78 57 83 47Z",
    tint: VIOLET,
    scale: 1.5,
  },
  tunnel: { solid: "tunnel", tint: VIOLET, zoom: 1.35, turn: [0.12, -0.5, 0], clip: FINE },
  globe: { solid: "globe", tint: BLUE, zoom: 1.35, turn: [0.35, -0.5, -0.2] },
  pin: {
    fill: "M50 2C28 2 12 18 12 39C12 64 50 98 50 98C50 98 88 64 88 39C88 18 72 2 50 2ZM50 23A16 16 0 1 0 50.1 23Z",
    tint: RED,
  },
  plane: { fill: "M2 46L98 4L72 96L46 64L40 92L32 58Z", tint: BLUE },
  infinity: {
    line: "M50 50C62 28 91 28 91 50C91 72 62 72 50 50C38 28 9 28 9 50C9 72 38 72 50 50Z",
    width: 15,
    tint: INDIGO,
    scale: 1.5,
    bevel: 0.1,
  },
  power: {
    line: "M30 24A37 37 0 1 0 70 24M50 8V46",
    width: 14,
    tint: GREEN,
    bevel: 0.08,
  },
  check: { line: "M13 54L39 79L88 24", width: 21, tint: GREEN, bevel: 0.08, scale: 1.3 },

  signal1: signal(1),
  signal2: signal(2),
  signal3: signal(3),
  signal: {
    fill: "M50 72A11 11 0 1 1 49.9 72Z",
    line: "M12 40A54 54 0 0 1 88 40M28 59A31 31 0 0 1 72 59",
    width: 15,
    tint: [0.2, 0.7, 1],
    bevel: 0.08,
  },
  bars1: bars(1),
  bars2: bars(2),
  bars3: bars(3),
  bars4: bars(4),
  bars: { fill: BARS.join(""), tint: CYAN },
  cloud: {
    fill: "M28 84A22 22 0 0 1 24 40.5A28 28 0 0 1 77 36A24 24 0 0 1 74 84Z",
    tint: BLUE,
    bevel: 0.12,
    depth: 0.3,
    scale: 1.45,
  },
  server: { solid: "server", tint: CYAN, zoom: 1.35, turn: [0.4, -0.6, 0] },
  nodes: { solid: "nodes", tint: GREEN, zoom: 1.5, turn: [0.2, -0.4, 0] },
  chip: {
    fill: "M24 18H76A6 6 0 0 1 82 24V76A6 6 0 0 1 76 82H24A6 6 0 0 1 18 76V24A6 6 0 0 1 24 18ZM36 36V64H64V36Z",
    line: "M35 4V18M50 4V18M65 4V18M35 82V96M50 82V96M65 82V96M4 35H18M4 50H18M4 65H18M82 35H96M82 50H96M82 65H96",
    width: 7,
    tint: INDIGO,
    bevel: 0.035,
    clip: FINE,
  },
  arrows: { fill: "M28 4L51 31H38V92H18V31H5ZM72 96L49 69H62V8H82V69H95Z", tint: BLUE, clip: FINE },
  router: {
    fill: "M8 56H92A6 6 0 0 1 98 62V84A6 6 0 0 1 92 90H8A6 6 0 0 1 2 84V62A6 6 0 0 1 8 56ZM16 67V79H28V67ZM36 67V79H48V67Z",
    line: "M20 56L12 18M80 56L88 18M36 38A20 20 0 0 1 64 38",
    width: 9,
    tint: VIOLET,
    bevel: 0.04,
    scale: 1.45,
  },
  hex: {
    fill: "M50 2L92 26V74L50 98L8 74V26ZM50 30A20 20 0 1 0 50.1 30Z",
    tint: [0.55, 0.35, 1],
    depth: 0.3,
  },
  atom: { solid: "atom", tint: INDIGO, zoom: 1.35, turn: [0.25, -0.35, 0.1] },
  planet: { solid: "planet", tint: [0.65, 0.4, 1], zoom: 1.3, turn: [0.42, 0.2, 0] },

  crystal: { solid: "crystal", tint: [0.3, 0.9, 0.75], zoom: 1.45, turn: [0.22, 0.5, 0.14] },
  bolt: { fill: "M60 2L16 56H43L34 98L84 40H56Z", tint: GOLD },
  spark: {
    fill: "M50 0C54 35 65 46 100 50C65 54 54 65 50 100C46 65 35 54 0 50C35 46 46 35 50 0Z",
    tint: PINK,
    scale: 1.5,
  },
  crown: { fill: "M8 84V26L31 48L50 12L69 48L92 26V84Z", tint: [1, 0.6, 0.2] },
  rocket: {
    fill: "M50 0C68 14 74 36 72 60L88 78V96L66 84H58L50 99L42 84H34L12 96V78L28 60C26 36 32 14 50 0ZM50 28A11 11 0 1 0 50.1 28Z",
    tint: RED,
  },
  star: {
    fill: "M50 3L62.9 35.2L97.6 37.5L70.9 59.8L79.4 93.5L50 75L20.6 93.5L29.1 59.8L2.4 37.5L37.1 35.2Z",
    tint: GOLD,
    bevel: 0.09,
    depth: 0.24,
  },
  flame: {
    fill: "M52 2C58 22 82 34 82 64C82 84 68 98 50 98C32 98 18 84 18 64C18 50 26 40 34 32C36 42 40 46 46 46C42 30 44 14 52 2ZM50 58C56 66 63 71 63 80A13 13 0 0 1 37 80C37 71 44 66 50 58Z",
    tint: GOLD,
  },
  hourglass: { solid: "hourglass", tint: GOLD, zoom: 1.35, turn: [0.3, 0.3, -0.22] },
  people: {
    fill: "M36 8A18 18 0 1 0 36.1 8ZM2 92C2 62 16 50 36 50C56 50 70 62 70 92ZM73 20A13 13 0 1 0 73.1 20ZM78 92H99C99 66 89 53 73 53C70 53 67 54 65 55C74 64 78 76 78 92Z",
    tint: PINK,
    scale: 1.45,
  },
  gamepad: {
    fill: "M28 24H72C90 24 98 50 98 70C98 85 84 89 76 77L68 67H32L24 77C16 89 2 85 2 70C2 50 10 24 28 24ZM27 35H36V42H43V51H36V58H27V51H20V42H27ZM65 36A7 7 0 1 0 65.1 36ZM78 47A7 7 0 1 0 78.1 47Z",
    tint: INDIGO,
    scale: 1.5,
  },
  play: {
    fill: "M24 14L86 50L24 86Z",
    line: "M24 14L86 50L24 86Z",
    width: 16,
    tint: PINK,
    depth: 0.3,
  },
  music: {
    fill: "M38 12L90 2V70A17 14 0 1 1 78 57V28L50 34V82A17 14 0 1 1 38 69Z",
    tint: [0.7, 0.4, 1],
  },
  heart: {
    fill: "M50 94C18 68 4 50 4 31C4 15 16 6 29 6C38 6 46 11 50 19C54 11 62 6 71 6C84 6 96 15 96 31C96 50 82 68 50 94Z",
    tint: [1, 0.28, 0.45],
    bevel: 0.12,
    depth: 0.3,
  },
  home: { fill: "M50 4L98 46H86V92H61V62H39V92H14V46H2Z", tint: BLUE },
  cup: {
    fill: "M24 4H76V12H96C96 36 88 48 72 52C68 60 62 65 56 67V80H72V94H28V80H44V67C38 65 32 60 28 52C12 48 4 36 4 12H24ZM14 22C15 32 18 38 25 41C24 35 24 28 24 22ZM86 22H76C76 28 76 35 75 41C82 38 85 32 86 22Z",
    tint: GOLD,
  },
  leaf: {
    fill: "M92 6C94 60 74 90 40 88C32 88 26 85 22 81L12 96L4 90L16 72C4 40 36 10 92 6ZM26 70C38 52 52 40 70 30C58 44 46 58 34 76Z",
    tint: [0.3, 0.9, 0.45],
  },
  cube: { solid: "cube", tint: [1, 0.3, 0.4], zoom: 1.35, turn: [0.5, 0.65, 0] },
  prism: { solid: "prism", tint: [0.6, 0.6, 1], zoom: 1.35, turn: [0.35, -0.75, 0] },
};

/** Warm colours are deeper in the light studio: pale ones are lost in the glass. */
function studioTint([r, g, b]) {
  if (r <= 0.9) return [r, g, b];
  if (g > 0.55) return [0.98, 0.5, 0.03];
  return b > 0.6 ? [0.95, 0.2, 0.6] : [0.95, 0.14, 0.18];
}

const eased = (t) => 1 - (1 - t) ** 3;

/**
 * How an object moves, as poses of its clip from 0 to 1. `states` are the places
 * of the clip a still picture is kept of; the first is the one to show when
 * nothing moves.
 */
export const MOTIONS = {
  /** Slowly to one side and to the other; the still is the middle of the way. */
  sway: { frames: 29, states: [0.5], pose: (t) => ({ yaw: 0.38 * (t - 0.5) }) },
  /** Once round its axis: it ends as it began. */
  spin: {
    frames: 45,
    states: [0],
    /** Too fast in the middle for the eye to look for details. */
    clip: { size: 640, quality: 37, ends: 6 },
    pose: (t) => ({ yaw: 2 * Math.PI * t * t * (3 - 2 * t) }),
  },
  /**
   * Follows a share of something: 0 is empty, 1 is full. Its clip is a slow turn of the
   * object without its filling and of the full one; the Mini App puts the two together
   * along the end of the filling, which so goes to any share without steps.
   */
  fill: {
    frames: 19,
    states: [0.64, 0, 0.75, 0.87, 1],
    clip: { quality: 29 },
    pose: (t) => ({ param: t }),
    turn: 0.26,
    layers: [{ param: -1 }, { param: 1 }],
  },
  /** Arrives once and stays. */
  arrive: {
    frames: 33,
    states: [1, 0],
    /** A phone is all thin edges and small print. */
    still: { size: 1080 },
    clip: { samples: 5000, quality: 24 },
    pose: (t) => ({ param: eased(t), yaw: -0.12 * (1 - eased(t)) }),
  },
};

/** The objects of whole screens. `variants` are files of their own, the first for everyone else. */
export const OBJECTS = {
  ring: {
    solid: "filledRing",
    motion: "fill",
    dispersion: 0.3,
    turn: [0.5, -0.45, 0],
    depth: 0.22,
    bevel: 0.14,
    zoom: 1.15,
    tint: [0.45, 0.6, 1],
    light: { tint: [0.9, 0.06, 0.12], density: 0.12 },
    accent: { dark: "#5b9dff", light: "#a50d27" },
  },
  phones: {
    solid: "phones",
    motion: "arrive",
    dispersion: 0,
    turn: [0.07, 0.6, -0.06],
    zoom: 1.2,
    tint: [0.14, 0.42, 1],
    light: { tint: [0.1, 0.35, 0.95] },
    accent: { dark: "#3d8bff", light: "#1f5fd0" },
    variants: { en: { words: "en" }, ru: { words: "ru" } },
  },
  coin: {
    solid: "coin",
    motion: "spin",
    dispersion: 0.25,
    turn: [0.3, -0.5, -0.2],
    depth: 0.15,
    zoom: 1.15,
    scale: 0.68,
    tint: [1, 0.7, 0.3],
    light: { tint: [0.93, 0.3, 0.02], density: 1.1 },
    accent: { dark: "#ffb44d", light: "#a04a05" },
    variants: {
      other: { fill: FIGURES.spark.fill, scale: 0.72 },
      rub: {
        fill: "M28 3H58A28 28 0 0 1 58 59H43V68H62V80H43V97H28V80H17V68H28V59H17V46H28ZM43 17V46H57A14.5 14.5 0 0 0 57 17Z",
        scale: 0.72,
      },
      usd: { letter: "$" },
      eur: { letter: "€" },
    },
  },
  gift: {
    solid: "giftBox",
    motion: "sway",
    dispersion: 0.22,
    turn: [0.45, -0.6, 0],
    zoom: 1.35,
    tint: [0.6, 0.35, 1],
    light: { tint: [0.85, 0.05, 0.11], density: 0.15 },
    accent: { dark: "#9b5bff", light: "#b0122c" },
  },
};

const PLAIN = { motion: "sway", dispersion: 0.3, zoom: 1.4, turn: TURN, scale: 1.35, depth: 0.28 };

/** Everything the scene needs for one object in one tone. */
function described(name, own, tone, variant) {
  const { light, variants, ...look } = own;
  const item = { ...PLAIN, bevel: 0.05, density: 0.25, ...look, ...variants?.[variant] };
  if (tone === "light")
    Object.assign(
      item,
      light ? { density: 1.2 } : { density: 1.9, tint: studioTint(look.tint) },
      light
    );
  return { ...item, name, tone, variant, file: [name, variant, tone].filter(Boolean).join("-") };
}

/** The whole set, every object in both tones. */
export function glassSet() {
  return Object.entries({ ...FIGURES, ...OBJECTS }).flatMap(([name, own]) =>
    (own.variants ? Object.keys(own.variants) : [""]).flatMap((variant) =>
      ["dark", "light"].map((tone) => described(name, own, tone, variant))
    )
  );
}
