/**
 * The names of the built-in pictures and glass figures, apart from the rest of the
 * templates' vocabulary (`layout.ts` gives them on): a theme may name one too, and
 * the start of the Mini App checks the name without loading the templates.
 */

/**
 * The pictures every template can use, drawn by `scripts/checkout-art`. A template
 * keeps one as `builtin:<name>`. A tariff without a picture takes them in this
 * order, so that neighbours differ.
 */
export const CHECKOUT_PICTURES = [
  "sphere",
  "wave",
  "ribbon",
  "horizon",
  "eclipse",
  "sun",
  "swirl",
  "petals",
  "smoke",
  "fold",
  "orbits",
  "blocks",
] as const;
/**
 * The glass figures every template can use, drawn by `scripts/checkout-glass` and
 * kept as `builtin:<name>` too. On a stage a tariff without a picture takes them in
 * this order, so that neighbours differ in shape and colour.
 */
export const CHECKOUT_FIGURES = [
  "crystal",
  "spark",
  "globe",
  "cube",
  "crown",
  "shield",
  "planet",
  "rocket",
  "cloud",
  "heart",
  "star",
  "atom",
  "leaf",
  "prism",
  "bolt",
  "infinity",
  "lock",
  "flame",
  "gamepad",
  "cup",
  "server",
  "play",
  "key",
  "tunnel",
  "check",
  "people",
  "home",
  "hourglass",
  "nodes",
  "pin",
  "plane",
  "mask",
  "power",
  "music",
  "eye",
  "hex",
  "arrows",
  "router",
  "chip",
  "signal1",
  "signal2",
  "signal3",
  "signal",
  "bars1",
  "bars2",
  "bars3",
  "bars4",
  "bars",
] as const;
/** The glass objects of whole screens; no tariff takes one by itself. */
export const CHECKOUT_OBJECTS = ["ring", "phones", "coin", "gift"] as const;
