/**
 * Makes a picture from an administrator's computer fit for a template before it is
 * sent: the browser shrinks it and packs it into WebP. The server only checks what
 * comes, with the same limit.
 */
import { CHECKOUT_ASSET_MAX_BYTES } from "./checkoutLayoutsApi";
import { readPictureHead, type PictureHead } from "./checkoutPictureHead";

/** The longest side: the half of a full screen on a computer, a phone's width three times over. */
export const PICTURE_MAX_SIDE = 1600;
/** Below it a picture is worse than none. */
const LEAST_SIDE = 320;
/** More would hang the tab while the browser unpacks it. */
export const PICTURE_INPUT_MAX_BYTES = 40 * 1024 * 1024;
const INPUT_MAX_PIXELS = 100_000_000;
const QUALITIES = [0.88, 0.76, 0.62];

export type PictureFileProblem = "input" | "animated" | "svg" | "unreadable";

export class PictureFileError extends Error {
  constructor(readonly problem: PictureFileProblem) {
    super(problem);
  }
}

type Size = { width: number; height: number };
type Shown = { source: CanvasImageSource; size: Size; close: () => void };

const longest = ({ width, height }: Size) => Math.max(width, height);

function fitted({ width, height }: Size, side: number): Size {
  const scale = Math.min(1, side / Math.max(width, height));
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

/** Unpacked aside from the page and small at once, where the browser can do that. */
async function bitmapOf(file: Blob, size: Size): Promise<Shown | null> {
  if (typeof createImageBitmap !== "function") return null;
  try {
    const bitmap = await createImageBitmap(file, {
      imageOrientation: "from-image",
      resizeWidth: size.width,
      resizeHeight: size.height,
      resizeQuality: "high",
    });
    if (bitmap.width === size.width && bitmap.height === size.height) {
      return { source: bitmap, size, close: () => bitmap.close() };
    }
    bitmap.close();
  } catch {
    // Some browsers know no options of it: an image element does the same.
  }
  return null;
}

async function imageOf(file: Blob): Promise<Shown> {
  const url = URL.createObjectURL(file);
  const close = () => URL.revokeObjectURL(url);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const size = { width: image.naturalWidth, height: image.naturalHeight };
    if (!size.width || !size.height) throw new Error("no size");
    return { source: image, size, close };
  } catch {
    close();
    throw new PictureFileError("unreadable");
  }
}

function drawn({ source }: Shown, { width, height }: Size): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new PictureFileError("unreadable");
  context.imageSmoothingQuality = "high";
  context.drawImage(source, 0, 0, width, height);
  return canvas;
}

function isSeeThrough(canvas: HTMLCanvasElement): boolean {
  const { data } = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height);
  for (let at = 3; at < data.length; at += 4) if (data[at] < 255) return true;
  return false;
}

/** A browser that cannot write a type answers with a PNG. */
function packed(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob | null> {
  return new Promise((resolve) =>
    canvas.toBlob((blob) => resolve(blob?.type === type ? blob : null), type, quality)
  );
}

type Writer = { type: string; qualities: readonly (number | undefined)[] };

/** WebP; where it cannot be written, JPEG, or PNG for a picture one can see through. */
async function writerFor(canvas: HTMLCanvasElement, opaque: boolean): Promise<Writer> {
  const probe = document.createElement("canvas");
  probe.width = probe.height = 1;
  if (await packed(probe, "image/webp", 0.8)) return { type: "image/webp", qualities: QUALITIES };
  return opaque || !isSeeThrough(canvas)
    ? { type: "image/jpeg", qualities: QUALITIES }
    : { type: "image/png", qualities: [undefined] };
}

async function shrunk(file: File, head: PictureHead): Promise<Blob> {
  const stored = { width: head.width, height: head.height };
  const upright = head.turned ? { width: stored.height, height: stored.width } : stored;
  const shown = (await bitmapOf(file, fitted(upright, PICTURE_MAX_SIDE))) ?? (await imageOf(file));
  try {
    let size = fitted(shown.size, PICTURE_MAX_SIDE);
    let canvas = drawn(shown, size);
    const writer = await writerFor(canvas, head.kind === "jpg");
    for (;;) {
      let least = Infinity;
      for (const quality of writer.qualities) {
        const blob = await packed(canvas, writer.type, quality);
        if (!blob) throw new PictureFileError("unreadable");
        if (blob.size <= CHECKOUT_ASSET_MAX_BYTES) return blob;
        least = Math.min(least, blob.size);
      }
      // The size of a file goes with the number of pixels: the next try aims at the limit.
      const step = Math.sqrt(CHECKOUT_ASSET_MAX_BYTES / least) * 0.96;
      const side = Math.floor(longest(size) * Math.min(0.9, Math.max(0.4, step)));
      if (side < LEAST_SIDE) throw new PictureFileError("unreadable");
      size = fitted(size, side);
      canvas = drawn(shown, size);
    }
  } finally {
    shown.close();
  }
}

const EXTENSIONS: Record<string, string> = {
  "image/webp": "webp",
  "image/jpeg": "jpg",
  "image/png": "png",
};

const isSvg = (file: File) => file.type === "image/svg+xml" || /\.svg$/i.test(file.name);

/**
 * The file to send for a chosen one. What fits already goes as it is, so do drawings and
 * moving pictures: shrinking would stop them. Anything unknown is left to the server.
 */
export async function preparePicture(file: File): Promise<File> {
  const small = file.size <= CHECKOUT_ASSET_MAX_BYTES;
  if (isSvg(file)) {
    if (small) return file;
    throw new PictureFileError("svg");
  }
  if (file.size > PICTURE_INPUT_MAX_BYTES) throw new PictureFileError("input");
  const head = readPictureHead(await file.arrayBuffer());
  if (!head) {
    if (small) return file;
    throw new PictureFileError("unreadable");
  }
  if (head.animated) {
    if (small) return file;
    throw new PictureFileError("animated");
  }
  if (head.width * head.height > INPUT_MAX_PIXELS) throw new PictureFileError("input");
  if (small && longest(head) <= PICTURE_MAX_SIDE) return file;
  const blob = await shrunk(file, head);
  const name = file.name.replace(/\.[^.]*$/, "") || "picture";
  return new File([blob], `${name}.${EXTENSIONS[blob.type]}`, { type: blob.type });
}
