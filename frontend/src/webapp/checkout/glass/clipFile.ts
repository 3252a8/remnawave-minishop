/**
 * Reading a clip of a glass object: an MP4 with one H.264 track, written by
 * `scripts/checkout-glass`. Only what a decoder asks for is read: its settings
 * and the frames, which lie one after another in the order they are shown.
 */

export type ClipFile = {
  /** As a decoder names it, e.g. `avc1.640028`. */
  codec: string;
  /** The decoder's own settings (the `avcC` box). */
  description: Uint8Array;
  width: number;
  height: number;
  frames: Uint8Array[];
};

type Box = { type: string; start: number; end: number };

const HEADER = 8;
/** The fields of a picture's description that stand before the boxes in it. */
const SAMPLE_FIELDS = 78;

function boxes(view: DataView, start: number, end: number): Box[] {
  const found: Box[] = [];
  for (let at = start; at + HEADER <= end;) {
    const size = view.getUint32(at);
    if (size < HEADER || at + size > end) break;
    const type = String.fromCharCode(...[4, 5, 6, 7].map((i) => view.getUint8(at + i)));
    found.push({ type, start: at + HEADER, end: at + size });
    at += size;
  }
  return found;
}

/** The content of a box by the way to it, or an error: the file is not a clip. */
function inside(view: DataView, path: readonly string[]): Box {
  let box: Box = { type: "", start: 0, end: view.byteLength };
  for (const type of path) {
    const next = boxes(view, box.start, box.end).find((item) => item.type === type);
    if (!next) throw new Error(`clip has no ${type}`);
    box = next;
  }
  return box;
}

const TABLE = ["moov", "trak", "mdia", "minf", "stbl"];

export function readClip(buffer: ArrayBuffer): ClipFile {
  const view = new DataView(buffer);
  const entry = inside(view, [...TABLE, "stsd"]);
  // After the version and the count of entries comes the only entry.
  const [picture] = boxes(view, entry.start + 8, entry.end);
  if (picture?.type !== "avc1") throw new Error("clip is not H.264");
  const settings = boxes(view, picture.start + SAMPLE_FIELDS, picture.end).find(
    (box) => box.type === "avcC"
  );
  if (!settings) throw new Error("clip has no decoder settings");
  const description = new Uint8Array(buffer, settings.start, settings.end - settings.start);
  const profile = [...description.subarray(1, 4)]
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");

  const sizes = inside(view, [...TABLE, "stsz"]);
  const count = view.getUint32(sizes.start + 8);
  let at = inside(view, ["mdat"]).start;
  const frames = Array.from({ length: count }, (_, index) => {
    const size = view.getUint32(sizes.start + 12 + index * 4);
    const frame = new Uint8Array(buffer, at, size);
    at += size;
    return frame;
  });
  return {
    codec: `avc1.${profile}`,
    description,
    width: view.getUint16(picture.start + 24),
    height: view.getUint16(picture.start + 26),
    frames,
  };
}

const files = new Map<string, Promise<ClipFile>>();
/** Clips of the tariffs around the one in front; more would only take memory. */
const KEPT = 6;

/** A clip by its address, kept while its neighbours are looked at. */
export function loadClip(url: string): Promise<ClipFile> {
  const known = files.get(url);
  files.delete(url);
  const file =
    known ??
    fetch(url).then(async (response) => {
      if (!response.ok) throw new Error(`clip: ${response.status}`);
      return readClip(await response.arrayBuffer());
    });
  files.set(url, file);
  if (!known) {
    file.catch(() => files.delete(url));
    if (files.size > KEPT) files.delete(files.keys().next().value as string);
  }
  return file;
}
