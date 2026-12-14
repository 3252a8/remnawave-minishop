/**
 * What is seen of an uploaded picture: an owner's file may have a wide clear margin,
 * and on a stage it stands by its shape, not by its file. Shares of the picture.
 */
export type VisibleBox = {
  left: number;
  top: number;
  width: number;
  height: number;
  /** Width by height of the whole file. */
  ratio: number;
  /** A photo or a square logo: no clear corner, so it is a card and not a thing. */
  solid: boolean;
};

const SIDE = 64;
/** A fainter pixel is a glow or a trace of a clear background. */
const SEEN = 26;

export function visibleBox(image: HTMLImageElement): VisibleBox {
  // A drawing without a size of its own is as wide as it is high.
  const ratio = image.naturalWidth / image.naturalHeight || 1;
  const whole = { left: 0, top: 0, width: 1, height: 1, ratio, solid: false };
  try {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = SIDE;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) return whole;
    context.drawImage(image, 0, 0, SIDE, SIDE);
    return { ...boxOf(context.getImageData(0, 0, SIDE, SIDE).data, SIDE), ratio };
  } catch {
    // A file of another address may be shown, but not read.
    return whole;
  }
}

export function boxOf(pixels: ArrayLike<number>, side: number): Omit<VisibleBox, "ratio"> {
  const seen = (x: number, y: number) => pixels[(y * side + x) * 4 + 3] > SEEN;
  let [left, top, right, bottom] = [side, side, 0, 0];
  for (let y = 0; y < side; y += 1) {
    for (let x = 0; x < side; x += 1) {
      if (!seen(x, y)) continue;
      [left, right] = [Math.min(left, x), Math.max(right, x + 1)];
      [top, bottom] = [Math.min(top, y), Math.max(bottom, y + 1)];
    }
  }
  if (right <= left) return { left: 0, top: 0, width: 1, height: 1, solid: false };
  const corners = [
    [left, top],
    [right - 1, top],
    [left, bottom - 1],
    [right - 1, bottom - 1],
  ];
  return {
    left: left / side,
    top: top / side,
    width: (right - left) / side,
    height: (bottom - top) / side,
    solid: corners.every(([x, y]) => seen(x, y)),
  };
}

/**
 * The place of the file, in percents of a square whose middle and longer side the
 * visible part takes.
 */
export function standingPlace({ left, top, width, height, ratio }: VisibleBox): {
  left: number;
  top: number;
  width: number;
  height: number;
} {
  const longer = Math.max(width * ratio, height);
  const full = { width: (100 * ratio) / longer, height: 100 / longer };
  return {
    ...full,
    left: 50 - full.width * (left + width / 2),
    top: 50 - full.height * (top + height / 2),
  };
}
