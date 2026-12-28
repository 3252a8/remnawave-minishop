/**
 * The picture of a card (`webapp/blockPictureView.ts`): where it stands, and how it goes quiet
 * under the words. Pure geometry and colour, in the card's own pixels. The side and the size
 * are the owner's and are always kept: a figure too large for the card goes behind its edges,
 * and what is written over the picture is read all the same, as the picture there turns into
 * the ground of the card as far as the words need.
 */
export type Box = { left: number; top: number; right: number; bottom: number };
export type Rgb = readonly [number, number, number];
export type PlaceOptions = {
  side: "left" | "right";
  /** The larger side of a figure or the width of a flat picture's band, in pixels. */
  size: number;
  /** The width of a figure to its height, of what is drawn in its file. */
  shape?: number;
  kind: "figure" | "flat";
};

/** The air round a figure that stands in the card whole. */
const AIR = 12;
/** The share of a large figure behind the edge of its side, and behind the top or the bottom. */
const CUT = 0.14;
/** A figure this many times higher than the card shows its middle, not its top. */
const TALL = 1.6;

const clamp = (value: number) => Math.min(1, Math.max(0, value));
const eased = (value: number) => value * value * (3 - 2 * value);
const overlap = (a: Box, b: Box) =>
  Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
  Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));

/**
 * The box of the picture in a card of this size, of which it may stand out. A flat one is a
 * band from its side; a figure rests on the bottom, stands under the top or in the middle,
 * where fewer words are over it.
 */
export function picturePlace(
  width: number,
  height: number,
  { side, size, kind, shape = 1 }: PlaceOptions,
  words: readonly Box[]
): Box {
  const right = side === "right";
  if (kind === "flat")
    return { left: right ? width - size : 0, right: right ? width : size, top: 0, bottom: height };
  const w = shape >= 1 ? size : size * shape;
  const h = shape >= 1 ? size / shape : size;
  // Whole with air round it while it is small; the larger it is, the further behind the edge.
  const large = eased(clamp((h / height - 0.5) / 1.2));
  const behind = (length: number) => length * CUT * large - AIR * (1 - large);
  const left = right ? width - w + behind(w) : -behind(w);
  const at = (top: number): Box => ({ left, top, right: left + w, bottom: top + h });
  const middle = at((height - h) / 2);
  if (h > height * TALL) return middle;
  const places = [at(height - h + behind(h)), at(-behind(h)), middle];
  const covered = places.map((place) => words.reduce((sum, box) => sum + overlap(place, box), 0));
  // A little fewer words are no reason to leave the bottom.
  const least = Math.min(...covered) + w * h * 0.06;
  return places[covered.findIndex((area) => area <= least)];
}

/** How much of a band is drawn at a point of its width: it comes from its side and melts. */
export function bandShare(x: number, band: Box, side: "left" | "right"): number {
  const from = side === "right" ? x - band.left : band.right - x;
  return eased(clamp(from / ((band.right - band.left) * 0.62)));
}

/** A field of values over a card, one for each cell of so many pixels. */
export type Field = { cell: number; columns: number; rows: number; values: Float32Array };

/** How far from the words the picture comes back to itself. */
const SOFT = 34;

/**
 * How quiet the picture is over a card: in full under every box, less and less round it. The
 * boxes are grown by a cell, so their edges are covered in full between the cells too.
 */
export function quietField(
  width: number,
  height: number,
  boxes: readonly (Box & { amount: number })[],
  cell = 4
): Field {
  const columns = Math.max(1, Math.ceil(width / cell));
  const rows = Math.max(1, Math.ceil(height / cell));
  const values = new Float32Array(columns * rows);
  const reach = SOFT + cell;
  for (const box of boxes) {
    if (box.amount <= 0) continue;
    const first = Math.max(0, Math.floor((box.top - reach) / cell));
    const last = Math.min(rows, Math.ceil((box.bottom + reach) / cell));
    const from = Math.max(0, Math.floor((box.left - reach) / cell));
    const till = Math.min(columns, Math.ceil((box.right + reach) / cell));
    for (let row = first; row < last; row++) {
      const y = (row + 0.5) * cell;
      const dy = Math.max(0, box.top - cell - y, y - box.bottom - cell);
      for (let column = from; column < till; column++) {
        const x = (column + 0.5) * cell;
        const dx = Math.max(0, box.left - cell - x, x - box.right - cell);
        const near = 1 - Math.hypot(dx, dy) / SOFT;
        if (near <= 0) continue;
        const index = row * columns + column;
        values[index] = Math.max(values[index], box.amount * eased(near));
      }
    }
  }
  return { cell, columns, rows, values };
}

/** The light of a colour, as WCAG reckons it. */
export function lightOf([r, g, b]: Rgb): number {
  const [red, green, blue] = [r, g, b].map((value) => {
    const share = value / 255;
    return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}
export function contrastOf(one: Rgb, other: Rgb): number {
  const [a, b] = [lightOf(one), lightOf(other)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
const mixed = (from: Rgb, to: Rgb, share: number): Rgb => [
  from[0] + (to[0] - from[0]) * share,
  from[1] + (to[1] - from[1]) * share,
  from[2] + (to[2] - from[2]) * share,
];

/**
 * The share of the ground a picture takes under words of this ink, so they keep the contrast
 * they need with the worst of its colours there. Words that need more than the ground itself
 * gives keep nearly all of what they have.
 */
export function groundShare(ink: Rgb, picture: Rgb, ground: Rgb, need: number): number {
  const wanted = Math.min(need, contrastOf(ink, ground) * 0.95);
  if (
    contrastOf(ink, picture) >= wanted &&
    lightOf(ink) > lightOf(picture) === lightOf(ink) > lightOf(ground)
  )
    return 0;
  let [low, high] = [0, 1];
  for (let step = 0; step < 8; step++) {
    const share = (low + high) / 2;
    const under = mixed(picture, ground, share);
    const sameSide = lightOf(ink) > lightOf(under) === lightOf(ink) > lightOf(ground);
    if (sameSide && contrastOf(ink, under) >= wanted) high = share;
    else low = share;
  }
  return high;
}
