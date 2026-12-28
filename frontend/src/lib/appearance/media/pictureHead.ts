/**
 * What the first bytes of a picture say: its kind, size, turn and whether it moves. A
 * file is judged by them before the browser unpacks it: a small file may hold a
 * picture of a hundred million pixels, and a canvas keeps only the first frame.
 */
export type PictureHead = {
  kind: "png" | "jpg" | "webp";
  /** As stored: a picture turned by its EXIF data has them swapped. */
  width: number;
  height: number;
  /** Several frames. */
  animated: boolean;
  /** EXIF turns it by a quarter: its sides change places when it is shown. */
  turned: boolean;
};

const text = (view: DataView, at: number, length: number) =>
  String.fromCharCode(...Array.from({ length }, (_, index) => view.getUint8(at + index)));

function readPng(view: DataView): PictureHead {
  const head: PictureHead = {
    kind: "png",
    width: view.getUint32(16),
    height: view.getUint32(20),
    animated: false,
    turned: false,
  };
  // `acTL` names the frames and stands before the first piece of the picture.
  for (let at = 8; at + 12 <= view.byteLength; at += 12 + view.getUint32(at)) {
    const type = text(view, at + 4, 4);
    if (type === "IDAT") break;
    if (type === "acTL") head.animated = true;
  }
  return head;
}

function readWebp(view: DataView): PictureHead | null {
  const head = { kind: "webp", animated: false, turned: false } as const;
  const type = text(view, 12, 4);
  const uint24 = (at: number) => view.getUint16(at, true) + (view.getUint8(at + 2) << 16);
  if (type === "VP8X") {
    const animated = Boolean(view.getUint8(20) & 0x02);
    return { ...head, animated, width: uint24(24) + 1, height: uint24(27) + 1 };
  }
  if (type === "VP8L") {
    const bits = view.getUint32(21, true);
    return { ...head, width: (bits & 0x3fff) + 1, height: ((bits >> 14) & 0x3fff) + 1 };
  }
  if (type !== "VP8 ") return null;
  const side = (at: number) => view.getUint16(at, true) & 0x3fff;
  return { ...head, width: side(26), height: side(28) };
}

/** Whether the EXIF data at `at` turns the picture by a quarter (orientations 5 to 8). */
function quarterTurn(view: DataView, at: number): boolean {
  if (text(view, at, 4) !== "Exif") return false;
  const tiff = at + 6;
  const little = view.getUint16(tiff) === 0x4949;
  const list = tiff + view.getUint32(tiff + 4, little);
  const count = view.getUint16(list, little);
  for (let index = 0; index < count; index += 1) {
    const entry = list + 2 + index * 12;
    if (view.getUint16(entry, little) === 0x0112) return view.getUint16(entry + 8, little) >= 5;
  }
  return false;
}

function readJpeg(view: DataView): PictureHead | null {
  let turned = false;
  for (let at = 2; at + 9 < view.byteLength;) {
    if (view.getUint8(at) !== 0xff) return null;
    const marker = view.getUint8(at + 1);
    // Filling bytes may stand before a marker.
    if (marker === 0xff) {
      at += 1;
      continue;
    }
    // Frames of every coding but the three tables among the same numbers.
    if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
      const [height, width] = [view.getUint16(at + 5), view.getUint16(at + 7)];
      return { kind: "jpg", width, height, animated: false, turned };
    }
    if (marker === 0xe1) turned ||= quarterTurn(view, at + 4);
    at += 2 + view.getUint16(at + 2);
  }
  return null;
}

/** Null for anything that is not a whole head of a PNG, JPEG or WebP. */
export function readPictureHead(bytes: ArrayBuffer): PictureHead | null {
  const view = new DataView(bytes);
  try {
    let head: PictureHead | null = null;
    if (view.getUint32(0) === 0x89504e47) head = readPng(view);
    else if (view.getUint16(0) === 0xffd8) head = readJpeg(view);
    else if (text(view, 0, 4) === "RIFF" && text(view, 8, 4) === "WEBP") head = readWebp(view);
    return head && head.width > 0 && head.height > 0 ? head : null;
  } catch {
    // The file ends in the middle of its own head.
    return null;
  }
}
